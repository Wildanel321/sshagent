from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ProviderCapabilities:
    native_tools: bool = True
    streaming: bool = True
    json_mode: bool = True


@dataclass(frozen=True)
class ToolDefinitionSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class AIToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class AICompletionResult:
    content: str
    tool_calls: list[AIToolCall] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=TokenUsage)
    raw_model: str = ""
    provider_type: str = ""


class AIProviderAdapter(Protocol):
    """Unified interface across OpenAI, Anthropic, DeepSeek, Gemini, and local endpoints."""

    provider_type: str

    def capabilities(self) -> ProviderCapabilities: ...

    async def complete(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[ToolDefinitionSpec] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> AICompletionResult: ...

    async def health_check(self, model: str | None = None) -> tuple[bool, str]: ...
