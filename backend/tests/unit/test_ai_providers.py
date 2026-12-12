import httpx
import pytest
import respx
from httpx import AsyncClient

from app.modules.ai_providers.adapters import build_provider_adapter, trim_messages_to_context
from app.modules.ai_providers.base import ToolDefinitionSpec


@pytest.mark.asyncio
async def test_openai_anthropic_gemini_and_local_adapters_with_respx() -> None:
    tools = [
        ToolDefinitionSpec(
            name="get_disk_usage",
            description="Inspect disk usage",
            parameters={"type": "object", "properties": {}, "required": []},
        )
    ]

    with respx.mock(assert_all_called=True) as router:
        # 1. OpenAI with 429 retry then success + tool call
        openai_route = router.post("https://api.openai.com/v1/chat/completions").mock(
            side_effect=[
                httpx.Response(429, json={"error": "rate_limit"}),
                httpx.Response(
                    200,
                    json={
                        "model": "gpt-4o",
                        "choices": [
                            {
                                "message": {
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {
                                                "name": "get_disk_usage",
                                                "arguments": "{}",
                                            },
                                        }
                                    ],
                                }
                            }
                        ],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                    },
                ),
            ]
        )

        # 2. Anthropic Messages API
        router.post("https://api.anthropic.com/v1/messages").mock(
            return_value=httpx.Response(
                200,
                json={
                    "model": "claude-3-7-sonnet-latest",
                    "content": [
                        {"type": "text", "text": "Checking disk."},
                        {"type": "tool_use", "id": "tu_1", "name": "get_disk_usage", "input": {}},
                    ],
                    "usage": {"input_tokens": 12, "output_tokens": 8},
                },
            )
        )

        # 3. Gemini REST API
        router.post(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [{"functionCall": {"name": "get_disk_usage", "args": {}}}]
                            }
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 9,
                        "candidatesTokenCount": 4,
                        "totalTokenCount": 13,
                    },
                },
            )
        )

        # 4. Local LLM without native tools using JSON envelope fallback
        router.post("http://localhost:11434/v1/chat/completions").mock(
            return_value=httpx.Response(
                200,
                json={
                    "model": "qwen2.5:14b",
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '```json\n{"tool_calls": [{"name": "get_disk_usage", '
                                    '"arguments": {}}]}\n```'
                                )
                            }
                        }
                    ],
                },
            )
        )

        async with httpx.AsyncClient() as http:
            oa = build_provider_adapter("openai", None, "sk-test-123", max_retries=1, client=http)
            res_oa = await oa.complete([{"role": "user", "content": "check disk"}], "gpt-4o", tools)
            assert openai_route.call_count == 2
            assert res_oa.tool_calls[0].name == "get_disk_usage"
            assert res_oa.usage.total_tokens == 15

            ant = build_provider_adapter("anthropic", None, "sk-ant-123", client=http)
            res_ant = await ant.complete(
                [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}],
                "claude-3-7-sonnet-latest",
                tools,
            )
            assert res_ant.tool_calls[0].name == "get_disk_usage"

            gem = build_provider_adapter("gemini", None, "AIza-test", client=http)
            res_gem = await gem.complete(
                [{"role": "user", "content": "hi"}], "gemini-2.5-flash", tools
            )
            assert res_gem.tool_calls[0].name == "get_disk_usage"

            loc = build_provider_adapter(
                "local", "http://localhost:11434/v1", None, supports_tools=False, client=http
            )
            assert loc.capabilities().native_tools is False
            res_loc = await loc.complete([{"role": "user", "content": "hi"}], "qwen2.5:14b", tools)
            assert res_loc.tool_calls[0].name == "get_disk_usage"


def test_context_trimming_preserves_system_and_latest_turns() -> None:
    msgs = [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "A" * 50},
        {"role": "assistant", "content": "B" * 50},
        {"role": "user", "content": "LATEST"},
    ]
    trimmed = trim_messages_to_context(msgs, max_chars=20)
    assert trimmed[0]["content"] == "SYS"
    assert trimmed[-1]["content"] == "LATEST"
    assert len(trimmed) == 2


@pytest.mark.asyncio
async def test_provider_api_crud_and_secret_protection(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ai-ops@example.com",
            "full_name": "AI Ops",
            "password": "StrongPassword!123",
        },
    )
    token = reg.json()["access_token"]

    create_res = await client.post(
        "/api/v1/providers",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Primary OpenAI",
            "provider_type": "openai",
            "api_key": "sk-super-secret-value",
            "is_default": True,
        },
    )
    assert create_res.status_code == 201
    data = create_res.json()
    assert data["has_api_key"] is True
    assert "sk-super-secret-value" not in str(data)
    assert len(data["models"]) >= 1
