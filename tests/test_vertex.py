from google.genai.errors import ClientError, ServerError

from rag.vertex import retryable


def test_retry_transient_vertex_errors_only():
    assert retryable(ClientError(429, {}))
    assert retryable(ServerError(503, {}))
    assert not retryable(ClientError(403, {}))


def test_generation_uses_safety_filters(monkeypatch):
    from types import SimpleNamespace
    from rag import vertex

    captured = {}

    def fake_generate(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(text='{}', usage_metadata=SimpleNamespace(total_token_count=12))

    monkeypatch.setattr(vertex, "client", lambda: SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate)))
    result, tokens, _ = vertex.generate("question", "system")
    assert result == "{}"
    assert tokens == 12
    assert len(captured["config"].safety_settings) == 4
    assert all(item.threshold.value == "BLOCK_MEDIUM_AND_ABOVE" for item in captured["config"].safety_settings)