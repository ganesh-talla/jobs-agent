"""Tests for app.services.llm — all LLM calls are mocked."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.llm import (
    LLMConfig,
    ScoreResult,
    _extract_tokens,
    _hash_text,
    _validate_config,
    content_hash,
    get_llm_config,
    llm_config_from_settings,
    score_match,
    tailor_resume_markdown,
)

# ── Config helpers ────────────────────────────────────────────────────────────


def test_llm_config_from_settings_openai():
    settings = MagicMock()
    settings.openai_base_url = None
    settings.openai_api_key = "sk-abc"
    settings.openai_model = "gpt-4o-mini"

    cfg = llm_config_from_settings(settings)
    assert cfg.provider == "openai"
    assert cfg.api_key == "sk-abc"
    assert cfg.base_url is None
    assert cfg.model == "gpt-4o-mini"


def test_llm_config_from_settings_ollama():
    settings = MagicMock()
    settings.openai_base_url = "http://127.0.0.1:11434/v1"
    settings.openai_api_key = None
    settings.openai_model = "gemma4:e2b"

    cfg = llm_config_from_settings(settings)
    assert cfg.provider == "ollama"
    assert cfg.api_key == "not-needed"
    assert cfg.base_url == "http://127.0.0.1:11434/v1"


def test_get_llm_config_from_db():
    from app.models import ModelConfig

    db = MagicMock()
    row = ModelConfig(
        id=1,
        provider="anthropic",
        api_key="sk-ant",
        base_url=None,
        model_name="claude-3-5-haiku-20241022",
    )
    db.scalars.return_value.first.return_value = row

    settings = MagicMock()
    cfg = get_llm_config(settings, db)
    assert cfg.provider == "anthropic"
    assert cfg.api_key == "sk-ant"
    assert cfg.model == "claude-3-5-haiku-20241022"


def test_get_llm_config_falls_back_to_settings():
    db = MagicMock()
    db.scalars.return_value.first.return_value = None

    settings = MagicMock()
    settings.openai_base_url = None
    settings.openai_api_key = "sk-fallback"
    settings.openai_model = "gpt-4o-mini"

    cfg = get_llm_config(settings, db)
    assert cfg.provider == "openai"
    assert cfg.api_key == "sk-fallback"


# ── Validation ────────────────────────────────────────────────────────────────


def test_validate_config_raises_without_api_key():
    cfg = LLMConfig(provider="openai", api_key="", base_url=None, model="gpt-4o-mini")
    with pytest.raises(ValueError, match="API key is not set"):
        _validate_config(cfg)


def test_validate_config_ollama_no_key_ok():
    cfg = LLMConfig(
        provider="ollama", api_key="", base_url="http://localhost:11434/v1", model="gemma4"
    )
    _validate_config(cfg)  # should not raise


def test_validate_config_openai_with_key_ok():
    cfg = LLMConfig(provider="openai", api_key="sk-valid", base_url=None, model="gpt-4o-mini")
    _validate_config(cfg)  # should not raise


# ── Token extraction ──────────────────────────────────────────────────────────


def test_extract_tokens_openai():
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=50)
    resp = SimpleNamespace(usage=usage)
    tokens = _extract_tokens(resp, "openai")
    assert tokens == {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}


def test_extract_tokens_anthropic():
    usage = SimpleNamespace(input_tokens=80, output_tokens=40)
    resp = SimpleNamespace(usage=usage)
    tokens = _extract_tokens(resp, "anthropic")
    assert tokens == {"prompt_tokens": 80, "completion_tokens": 40, "total_tokens": 120}


def test_extract_tokens_no_usage():
    resp = SimpleNamespace(usage=None)
    tokens = _extract_tokens(resp, "openai")
    assert tokens == {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None}


# ── Hashing ───────────────────────────────────────────────────────────────────


def test_hash_text_deterministic():
    h1 = _hash_text("hello", "world")
    h2 = _hash_text("hello", "world")
    assert h1 == h2


def test_hash_text_different_inputs_differ():
    assert _hash_text("a", "b") != _hash_text("a", "c")


def test_content_hash():
    h = content_hash("# John Doe\n")
    assert len(h) == 64  # SHA-256 hex digest


# ── score_match ───────────────────────────────────────────────────────────────


def _openai_cfg():
    return LLMConfig(provider="openai", api_key="sk-test", base_url=None, model="gpt-4o-mini")


def _ollama_cfg():
    return LLMConfig(
        provider="ollama",
        api_key="not-needed",
        base_url="http://localhost:11434/v1",
        model="gemma4",
    )


def _anthropic_cfg():
    return LLMConfig(
        provider="anthropic",
        api_key="sk-ant-test",
        base_url=None,
        model="claude-3-5-haiku-20241022",
    )


def _make_score_result():
    return ScoreResult(
        tier=2,
        rationale="Good match",
        gaps=["Kubernetes"],
        signals=["Python", "FastAPI"],
    )


def test_score_match_openai():
    mock_resp = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50),
        model="gpt-4o-mini",
    )
    mock_client = MagicMock()
    mock_client.chat.completions.create_with_completion.return_value = (
        _make_score_result(),
        mock_resp,
    )

    with patch("app.services.llm.instructor.from_openai", return_value=mock_client):
        score_json, model_id, prompt_hash, tokens = score_match(
            _openai_cfg(),
            base_resume_markdown="# Resume",
            job_description="We need Python.",
            job_title="SWE",
            company="Acme",
        )

    assert score_json["tier"] == 2
    assert score_json["rationale"] == "Good match"
    assert "Python" in score_json["signals"]
    assert model_id == "gpt-4o-mini"
    assert tokens["total_tokens"] == 150


def test_score_match_ollama_uses_json_mode():
    """Ollama must use Mode.JSON, not Mode.TOOLS."""
    import instructor

    mock_resp = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=50, completion_tokens=20), model="gemma4"
    )
    mock_client = MagicMock()
    mock_client.chat.completions.create_with_completion.return_value = (
        _make_score_result(),
        mock_resp,
    )

    captured_mode = {}

    def fake_from_openai(raw_client, mode=None):
        captured_mode["mode"] = mode
        return mock_client

    with patch("app.services.llm.instructor.from_openai", side_effect=fake_from_openai):
        score_match(
            _ollama_cfg(),
            base_resume_markdown="# Resume",
            job_description="Need Python.",
            job_title="SWE",
            company="Acme",
        )

    assert captured_mode["mode"] == instructor.Mode.JSON


def test_score_match_anthropic():
    mock_resp = SimpleNamespace(usage=SimpleNamespace(input_tokens=80, output_tokens=40))
    mock_client = MagicMock()
    mock_client.messages.create_with_completion.return_value = (_make_score_result(), mock_resp)

    with (
        patch("app.services.llm.instructor.from_anthropic", return_value=mock_client),
        patch("app.services.llm.anthropic_sdk" if False else "builtins.__import__"),
    ):
        # Patch the anthropic import inside the function
        mock_anthropic_mod = MagicMock()
        mock_anthropic_mod.Anthropic.return_value = MagicMock()

        import sys

        with patch.dict(sys.modules, {"anthropic": mock_anthropic_mod}):
            with patch("app.services.llm.instructor.from_anthropic", return_value=mock_client):
                score_json, model_id, prompt_hash, tokens = score_match(
                    _anthropic_cfg(),
                    base_resume_markdown="# Resume",
                    job_description="Need Python.",
                    job_title="SWE",
                    company="Acme",
                )

    assert score_json["tier"] == 2
    assert tokens["prompt_tokens"] == 80


def test_score_match_includes_note():
    mock_resp = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50), model="gpt-4o-mini"
    )
    mock_client = MagicMock()
    mock_client.chat.completions.create_with_completion.return_value = (
        _make_score_result(),
        mock_resp,
    )

    with patch("app.services.llm.instructor.from_openai", return_value=mock_client):
        score_match(
            _openai_cfg(),
            base_resume_markdown="# Resume",
            job_description="Need Python.",
            job_title="SWE",
            company="Acme",
            note="Focus on leadership",
        )

    call_kwargs = mock_client.chat.completions.create_with_completion.call_args
    messages = call_kwargs[1]["messages"]
    user_content = messages[1]["content"]
    assert "Focus on leadership" in user_content


# ── tailor_resume_markdown ────────────────────────────────────────────────────


def test_tailor_resume_openai():
    mock_choice = SimpleNamespace(
        message=SimpleNamespace(content="# John Doe\n\n## Summary\n\nEngineer.")
    )
    mock_resp = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=200, completion_tokens=300),
        model="gpt-4o-mini",
        choices=[mock_choice],
    )
    mock_raw = MagicMock()
    mock_raw.chat.completions.create.return_value = mock_resp

    with patch("app.services.llm._openai_raw", return_value=mock_raw):
        text, model_id, prompt_hash, tokens = tailor_resume_markdown(
            _openai_cfg(),
            base_resume_markdown="# Resume",
            job_description="Need Python.",
            job_title="SWE",
            company="Acme",
            tier=2,
            tier_rationale="Good match",
        )

    assert "John Doe" in text
    assert model_id == "gpt-4o-mini"
    assert tokens["total_tokens"] == 500


def test_tailor_resume_strips_code_fence():
    """Markdown code fences around the output must be removed."""
    raw_output = "```markdown\n# John Doe\n\n## Summary\n\nEngineer.\n```"
    mock_choice = SimpleNamespace(message=SimpleNamespace(content=raw_output))
    mock_resp = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=20),
        model="gpt-4o-mini",
        choices=[mock_choice],
    )
    mock_raw = MagicMock()
    mock_raw.chat.completions.create.return_value = mock_resp

    with patch("app.services.llm._openai_raw", return_value=mock_raw):
        text, *_ = tailor_resume_markdown(
            _openai_cfg(),
            base_resume_markdown="# Resume",
            job_description="Need Python.",
            job_title="SWE",
            company="Acme",
            tier=1,
            tier_rationale="Strong match",
        )

    assert not text.startswith("```")
    assert not text.endswith("```")
    assert "# John Doe" in text
