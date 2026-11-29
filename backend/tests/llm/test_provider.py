from types import SimpleNamespace

from app.llm import client
from app.llm.client import provider_kwargs


def test_no_keys():
    assert provider_kwargs() is None


def test_openrouter_only(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-x")
    assert provider_kwargs() == {"model": client.MODEL, "extra_body": client.EXTRA_BODY}


def test_openai_wins_over_openrouter(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-x")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-x")
    assert provider_kwargs() == {"model": client.OPENAI_MODEL}


def test_llm_model_override(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-x")
    monkeypatch.setenv("LLM_MODEL", "gpt-5.4-nano")
    assert provider_kwargs() == {"model": "gpt-5.4-nano"}


def test_openai_placeholder_falls_back_to_openrouter(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "your-openai-api-key-here")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-x")
    assert provider_kwargs()["model"] == client.MODEL


def test_call_sync_passes_provider_kwargs(monkeypatch):
    seen = {}

    def fake_completion(**kwargs):
        seen.update(kwargs)
        msg = SimpleNamespace(content='{"message": "ok"}')
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    monkeypatch.setattr(client, "completion", fake_completion)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-x")
    assert client._call_sync([{"role": "user", "content": "hi"}]) == '{"message": "ok"}'
    assert seen["model"] == client.OPENAI_MODEL and "extra_body" not in seen
    assert seen["response_format"] is client.LLMResponse and seen["timeout"] == 30
