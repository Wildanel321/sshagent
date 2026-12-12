import asyncio
import json
import re
from typing import Any
from uuid import uuid4

import httpx

from app.core.exceptions import ProviderError
from app.modules.ai_providers.base import (
    AICompletionResult,
    AIProviderAdapter,
    AIToolCall,
    ProviderCapabilities,
    TokenUsage,
    ToolDefinitionSpec,
)

DEFAULT_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "local": "http://localhost:11434/v1",
}

DEFAULT_MODELS: dict[str, list[tuple[str, str, int, bool]]] = {
    "openai": [
        ("gpt-4o", "GPT-4o", 128000, True),
        ("gpt-4o-mini", "GPT-4o mini", 128000, True),
    ],
    "anthropic": [
        ("claude-3-7-sonnet-latest", "Claude 3.7 Sonnet", 200000, True),
        ("claude-3-5-haiku-latest", "Claude 3.5 Haiku", 200000, True),
    ],
    "deepseek": [
        ("deepseek-chat", "DeepSeek Chat", 64000, True),
        ("deepseek-reasoner", "DeepSeek Reasoner", 64000, False),
    ],
    "gemini": [
        ("gemini-2.5-flash", "Gemini 2.5 Flash", 1048576, True),
        ("gemini-2.5-pro", "Gemini 2.5 Pro", 1048576, True),
    ],
    "openai_compatible": [
        ("default-model", "Custom OpenAI-Compatible Model", 32768, True),
    ],
    "local": [
        ("qwen2.5:14b", "Local Qwen 2.5 14B", 32768, False),
    ],
}


def trim_messages_to_context(
    messages: list[dict[str, Any]], max_chars: int = 120_000
) -> list[dict[str, Any]]:
    """Preserve system prompt and most recent conversation turns within context limits."""
    if not messages:
        return []
    system_msgs = [m for m in messages if m.get("role") == "system"]
    other_msgs = [m for m in messages if m.get("role") != "system"]
    total = sum(len(str(m.get("content", ""))) for m in system_msgs)
    kept: list[dict[str, Any]] = []
    for msg in reversed(other_msgs):
        size = len(str(msg.get("content", "")))
        if total + size > max_chars and kept:
            break
        kept.append(msg)
        total += size
    kept.reverse()
    return [*system_msgs, *kept]


def _extract_json_tool_calls(text: str) -> tuple[str, list[AIToolCall]]:
    """Fallback parser for providers/models that emit JSON tool calls in text."""
    pattern = re.compile(r"```json\s*(\{[\s\S]*?\})\s*```", re.MULTILINE)
    matches = list(pattern.finditer(text))
    if not matches:
        stripped = text.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                obj = json.loads(stripped)
                if isinstance(obj, dict) and "tool_calls" in obj:
                    parsed = _parse_call_list(obj.get("tool_calls"))
                    return str(obj.get("thought", "")), parsed
            except json.JSONDecodeError:
                return text, []
        return text, []

    calls: list[AIToolCall] = []
    for m in matches:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict) and "tool_calls" in obj:
                calls.extend(_parse_call_list(obj.get("tool_calls")))
            elif isinstance(obj, dict) and "name" in obj:
                calls.append(
                    AIToolCall(
                        id=str(uuid4()),
                        name=str(obj["name"]),
                        arguments=dict(obj.get("arguments", {})),
                    )
                )
        except json.JSONDecodeError:
            continue
    return text, calls


def _parse_call_list(raw_calls: Any) -> list[AIToolCall]:
    calls: list[AIToolCall] = []
    if not isinstance(raw_calls, list):
        return calls
    for item in raw_calls:
        if isinstance(item, dict) and item.get("name"):
            args = item.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append(
                AIToolCall(
                    id=str(item.get("id") or uuid4()),
                    name=str(item["name"]),
                    arguments=dict(args) if isinstance(args, dict) else {},
                )
            )
    return calls


async def _request_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    json_body: dict[str, Any] | None = None,
    max_retries: int = 2,
) -> httpx.Response:
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = await client.request(method, url, headers=headers, json=json_body)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                await asyncio.sleep(min(2.0**attempt * 0.25, 4.0))
                continue
            if resp.status_code >= 400:
                raise ProviderError(f"Provider returned HTTP {resp.status_code}: {resp.text[:300]}")
            return resp
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt < max_retries:
                await asyncio.sleep(min(2.0**attempt * 0.25, 4.0))
                continue
            raise ProviderError(f"HTTP error calling AI provider: {exc}") from exc
    raise ProviderError(f"AI provider request failed: {last_exc}")


class OpenAICompatibleAdapter:
    """Adapter for OpenAI, DeepSeek, generic OpenAI-compatible, and local vLLM/Ollama."""

    def __init__(
        self,
        provider_type: str,
        base_url: str,
        api_key: str | None,
        timeout_seconds: int = 60,
        max_retries: int = 2,
        supports_tools: bool = True,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.provider_type = provider_type
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._supports_tools = supports_tools
        self._client = client

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            native_tools=self._supports_tools,
            streaming=True,
            json_mode=True,
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def complete(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinitionSpec] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> AICompletionResult:
        prepared = trim_messages_to_context(messages)
        body: dict[str, Any] = {
            "model": model,
            "messages": prepared,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools and self._supports_tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        elif tools and not self._supports_tools:
            tool_doc = json.dumps(
                [
                    {"name": t.name, "description": t.description, "parameters": t.parameters}
                    for t in tools
                ]
            )
            prepared = [
                {
                    "role": "system",
                    "content": (
                        "Native tool-calling is disabled on this model. When calling tools, "
                        'respond ONLY with a ```json {"tool_calls": '
                        '[{"name": ..., "arguments": {...}}]} ``` block.\n'
                        f"Available tools: {tool_doc}"
                    ),
                },
                *prepared,
            ]
            body["messages"] = prepared

        async def _call(client: httpx.AsyncClient) -> AICompletionResult:
            resp = await _request_with_retry(
                client,
                "POST",
                f"{self._base_url}/chat/completions",
                headers=self._headers(),
                json_body=body,
                max_retries=self._max_retries,
            )
            data = resp.json()
            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            content = msg.get("content") or ""
            raw_calls = msg.get("tool_calls") or []
            parsed_calls: list[AIToolCall] = []
            for tc in raw_calls:
                fn = tc.get("function") or {}
                raw_args = fn.get("arguments", "{}")
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError:
                    args = {}
                parsed_calls.append(
                    AIToolCall(
                        id=str(tc.get("id") or uuid4()),
                        name=str(fn.get("name", "")),
                        arguments=args if isinstance(args, dict) else {},
                    )
                )
            if not parsed_calls and tools and not self._supports_tools and content:
                content, parsed_calls = _extract_json_tool_calls(content)

            usage_raw = data.get("usage") or {}
            usage = TokenUsage(
                prompt_tokens=int(usage_raw.get("prompt_tokens", 0)),
                completion_tokens=int(usage_raw.get("completion_tokens", 0)),
                total_tokens=int(usage_raw.get("total_tokens", 0)),
            )
            return AICompletionResult(
                content=content,
                tool_calls=parsed_calls,
                usage=usage,
                raw_model=str(data.get("model") or model),
                provider_type=self.provider_type,
            )

        if self._client is not None:
            return await _call(self._client)
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            return await _call(client)

    async def health_check(self, model: str | None = None) -> tuple[bool, str]:
        async def _check(client: httpx.AsyncClient) -> tuple[bool, str]:
            try:
                resp = await _request_with_retry(
                    client,
                    "GET",
                    f"{self._base_url}/models",
                    headers=self._headers(),
                    max_retries=1,
                )
                payload = resp.json()
                count = len(payload.get("data", [])) if isinstance(payload, dict) else 0
                return True, f"Reachable ({count} models listed)."
            except ProviderError as exc:
                return False, exc.message

        if self._client is not None:
            return await _check(self._client)
        async with httpx.AsyncClient(timeout=min(self._timeout, 15)) as client:
            return await _check(client)


class AnthropicAdapter:
    """Adapter for Anthropic Messages API."""

    provider_type = "anthropic"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_seconds: int = 60,
        max_retries: int = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._client = client

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(native_tools=True, streaming=True, json_mode=False)

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
        }

    async def complete(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinitionSpec] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> AICompletionResult:
        prepared = trim_messages_to_context(messages)
        system_parts = [str(m.get("content", "")) for m in prepared if m.get("role") == "system"]
        chat_msgs = [
            {
                "role": "assistant" if m.get("role") == "assistant" else "user",
                "content": str(m.get("content", "")),
            }
            for m in prepared
            if m.get("role") != "system"
        ]
        body: dict[str, Any] = {
            "model": model,
            "messages": chat_msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        if tools:
            body["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.parameters,
                }
                for t in tools
            ]

        async def _call(client: httpx.AsyncClient) -> AICompletionResult:
            resp = await _request_with_retry(
                client,
                "POST",
                f"{self._base_url}/messages",
                headers=self._headers(),
                json_body=body,
                max_retries=self._max_retries,
            )
            data = resp.json()
            text_chunks: list[str] = []
            calls: list[AIToolCall] = []
            for block in data.get("content", []):
                if block.get("type") == "text":
                    text_chunks.append(str(block.get("text", "")))
                elif block.get("type") == "tool_use":
                    calls.append(
                        AIToolCall(
                            id=str(block.get("id") or uuid4()),
                            name=str(block.get("name", "")),
                            arguments=dict(block.get("input") or {}),
                        )
                    )
            usage_raw = data.get("usage") or {}
            in_tok = int(usage_raw.get("input_tokens", 0))
            out_tok = int(usage_raw.get("output_tokens", 0))
            return AICompletionResult(
                content="\n".join(text_chunks),
                tool_calls=calls,
                usage=TokenUsage(
                    prompt_tokens=in_tok,
                    completion_tokens=out_tok,
                    total_tokens=in_tok + out_tok,
                ),
                raw_model=str(data.get("model") or model),
                provider_type=self.provider_type,
            )

        if self._client is not None:
            return await _call(self._client)
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            return await _call(client)

    async def health_check(self, model: str | None = None) -> tuple[bool, str]:
        target_model = model or "claude-3-5-haiku-latest"
        try:
            await self.complete(
                messages=[{"role": "user", "content": "ping"}],
                model=target_model,
                max_tokens=16,
            )
            return True, f"Anthropic verified ({target_model})."
        except ProviderError as exc:
            return False, exc.message


class GeminiAdapter:
    """Adapter for Google Gemini REST API."""

    provider_type = "gemini"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout_seconds: int = 60,
        max_retries: int = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._client = client

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(native_tools=True, streaming=True, json_mode=True)

    async def complete(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinitionSpec] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> AICompletionResult:
        prepared = trim_messages_to_context(messages)
        system_parts = [str(m.get("content", "")) for m in prepared if m.get("role") == "system"]
        contents = [
            {
                "role": "model" if m.get("role") == "assistant" else "user",
                "parts": [{"text": str(m.get("content", ""))}],
            }
            for m in prepared
            if m.get("role") != "system"
        ]
        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "parameters": t.parameters,
                        }
                        for t in tools
                    ]
                }
            ]

        url = f"{self._base_url}/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._api_key}

        async def _call(client: httpx.AsyncClient) -> AICompletionResult:
            resp = await _request_with_retry(
                client,
                "POST",
                url,
                headers=headers,
                json_body=body,
                max_retries=self._max_retries,
            )
            data = resp.json()
            cand = (data.get("candidates") or [{}])[0]
            parts = (cand.get("content") or {}).get("parts") or []
            text_chunks: list[str] = []
            calls: list[AIToolCall] = []
            for p in parts:
                if "text" in p:
                    text_chunks.append(str(p["text"]))
                elif "functionCall" in p:
                    fc = p["functionCall"]
                    calls.append(
                        AIToolCall(
                            id=str(uuid4()),
                            name=str(fc.get("name", "")),
                            arguments=dict(fc.get("args") or {}),
                        )
                    )
            meta = data.get("usageMetadata") or {}
            return AICompletionResult(
                content="\n".join(text_chunks),
                tool_calls=calls,
                usage=TokenUsage(
                    prompt_tokens=int(meta.get("promptTokenCount", 0)),
                    completion_tokens=int(meta.get("candidatesTokenCount", 0)),
                    total_tokens=int(meta.get("totalTokenCount", 0)),
                ),
                raw_model=model,
                provider_type=self.provider_type,
            )

        if self._client is not None:
            return await _call(self._client)
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            return await _call(client)

    async def health_check(self, model: str | None = None) -> tuple[bool, str]:
        headers = {"x-goog-api-key": self._api_key}

        async def _check(client: httpx.AsyncClient) -> tuple[bool, str]:
            try:
                resp = await _request_with_retry(
                    client,
                    "GET",
                    f"{self._base_url}/models",
                    headers=headers,
                    max_retries=1,
                )
                count = len(resp.json().get("models", []))
                return True, f"Gemini reachable ({count} models)."
            except ProviderError as exc:
                return False, exc.message

        if self._client is not None:
            return await _check(self._client)
        async with httpx.AsyncClient(timeout=min(self._timeout, 15)) as client:
            return await _check(client)


def build_provider_adapter(
    provider_type: str,
    base_url: str | None,
    api_key: str | None,
    timeout_seconds: int = 60,
    max_retries: int = 2,
    supports_tools: bool = True,
    client: httpx.AsyncClient | None = None,
) -> AIProviderAdapter:
    resolved_url = (base_url or DEFAULT_BASE_URLS.get(provider_type) or "").strip()
    if not resolved_url:
        raise ProviderError(f"Base URL is required for provider type '{provider_type}'.")

    if provider_type == "anthropic":
        if not api_key:
            raise ProviderError("API key is required for Anthropic.")
        return AnthropicAdapter(
            base_url=resolved_url,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            client=client,
        )
    if provider_type == "gemini":
        if not api_key:
            raise ProviderError("API key is required for Gemini.")
        return GeminiAdapter(
            base_url=resolved_url,
            api_key=api_key,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            client=client,
        )
    return OpenAICompatibleAdapter(
        provider_type=provider_type,
        base_url=resolved_url,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        supports_tools=supports_tools,
        client=client,
    )
