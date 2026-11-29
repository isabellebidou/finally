import pytest


@pytest.fixture(autouse=True)
def clean_llm_env(monkeypatch):
    """Isolate LLM tests from provider keys in the host environment."""
    for name in ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "LLM_MODEL", "LLM_MOCK"):
        monkeypatch.delenv(name, raising=False)
