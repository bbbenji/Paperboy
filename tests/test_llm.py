import httpx
import pytest

from paperboy.llm import GITHUB_MODELS_BASE_URL, default_base_url_for, generate_text, resolve_provider, strip_json_fence


def test_resolve_provider_autodetects_from_keys():
    assert resolve_provider(env={"GEMINI_API_KEY": "g"}) == ("gemini", "g")
    assert resolve_provider(env={"OPENAI_API_KEY": "o"}) == ("openai", "o")
    assert resolve_provider(env={"ANTHROPIC_API_KEY": "a"}) == ("anthropic", "a")
    assert resolve_provider(explicit_provider="claude", env={"LLM_API_KEY": "x"}) == ("anthropic", "x")
    assert resolve_provider(explicit_provider="openrouter", env={"LLM_API_KEY": "r"}) == ("openai", "r")
    assert resolve_provider(explicit_provider="github", env={"GITHUB_TOKEN": "gh-tok"}) == ("openai", "gh-tok")
    assert default_base_url_for("github") == GITHUB_MODELS_BASE_URL
    assert default_base_url_for("github-models") == GITHUB_MODELS_BASE_URL
    assert default_base_url_for("openai") is None


def test_resolve_provider_rejects_unknown_provider():
    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        resolve_provider(explicit_provider="mystery", env={})


def test_strip_json_fence():
    assert strip_json_fence('```json\n{"items": []}\n```') == '{"items": []}'
    assert strip_json_fence('{"items": []}') == '{"items": []}'


def test_generate_text_openai_compatible():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"items": []}'}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        out = generate_text(
            provider="openai",
            api_key="sk-test",
            model="gpt-4o-mini",
            prompt="hello",
            json_schema={"type": "object"},
            base_url="https://openrouter.ai/api/v1",
            http_client=http,
        )
    assert out == '{"items": []}'
    assert seen["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen["auth"] == "Bearer sk-test"


def test_generate_text_anthropic():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-api-key")
        seen["ver"] = request.headers.get("anthropic-version")
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": "# Updated Taste"}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        out = generate_text(
            provider="anthropic",
            api_key="sk-ant-test",
            model="claude-3-5-haiku-latest",
            prompt="update",
            http_client=http,
        )
    assert out == "# Updated Taste"
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["key"] == "sk-ant-test"
    assert seen["ver"] == "2023-06-01"
