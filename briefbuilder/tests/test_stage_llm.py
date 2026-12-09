import pytest

from app.config import Config
from app.services.brief_v2 import stage_llm


def test_models_are_distinct_true_when_models_differ(monkeypatch):
    monkeypatch.setattr(Config, "ASSEMBLER_MODEL", "model-a")
    monkeypatch.setattr(Config, "ASSEMBLER_BASE_URL", "https://a")
    monkeypatch.setattr(Config, "SCRUBBER_MODEL", "model-b")
    monkeypatch.setattr(Config, "SCRUBBER_BASE_URL", "https://a")
    assert stage_llm.models_are_distinct() is True


def test_models_are_distinct_false_when_identical(monkeypatch):
    monkeypatch.setattr(Config, "ASSEMBLER_MODEL", "same")
    monkeypatch.setattr(Config, "ASSEMBLER_BASE_URL", "https://x")
    monkeypatch.setattr(Config, "SCRUBBER_MODEL", "same")
    monkeypatch.setattr(Config, "SCRUBBER_BASE_URL", "https://x")
    assert stage_llm.models_are_distinct() is False


def test_warn_if_same_model_logs_when_identical(monkeypatch, caplog):
    import logging
    # Temporarily enable propagation for all loggers (scoped to this test only)
    loggers = {}
    for name in logging.Logger.manager.loggerDict:
        logger = logging.getLogger(name)
        if isinstance(logger, logging.Logger):
            loggers[name] = logger.propagate
            logger.propagate = True

    try:
        monkeypatch.setattr(Config, "ASSEMBLER_MODEL", "same")
        monkeypatch.setattr(Config, "ASSEMBLER_BASE_URL", "https://x")
        monkeypatch.setattr(Config, "SCRUBBER_MODEL", "same")
        monkeypatch.setattr(Config, "SCRUBBER_BASE_URL", "https://x")
        with caplog.at_level(logging.WARNING):
            stage_llm.warn_if_same_model()
        assert any("same model" in r.message.lower() or "grade" in r.message.lower()
                   for r in caplog.records)
    finally:
        # Restore original propagate settings
        for name, propagate in loggers.items():
            logging.getLogger(name).propagate = propagate


def test_factories_build_clients_with_stage_config(monkeypatch):
    monkeypatch.setattr(Config, "ASSEMBLER_API_KEY", "key-a")
    monkeypatch.setattr(Config, "ASSEMBLER_BASE_URL", "https://a/v1")
    monkeypatch.setattr(Config, "ASSEMBLER_MODEL", "model-a")
    monkeypatch.setattr(Config, "SCRUBBER_API_KEY", "key-b")
    monkeypatch.setattr(Config, "SCRUBBER_BASE_URL", "https://b/v1")
    monkeypatch.setattr(Config, "SCRUBBER_MODEL", "model-b")
    a = stage_llm.assembler_llm()
    s = stage_llm.scrubber_llm()
    assert a.model == "model-a" and a.base_url == "https://a/v1"
    assert s.model == "model-b" and s.base_url == "https://b/v1"


def test_a_json_answer_that_ran_into_the_token_limit_is_reported_as_cut_off():
    import pytest
    from types import SimpleNamespace
    from app.utils.llm_client import CutOff, LLMClient

    def answer(finish):
        choice = SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content='{"a": 1'if finish == 'length' else '{"a": 1}'))
        return SimpleNamespace(choices=[choice])

    c = LLMClient.__new__(LLMClient)
    c.claude_code, c.model = False, "m"
    c.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: answer("stop"))))
    assert c.chat_json([{"role": "user", "content": "x"}]) == {"a": 1}
    c.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: answer("length"))))
    with pytest.raises(CutOff):
        c.chat_json([{"role": "user", "content": "x"}], max_tokens=100)
