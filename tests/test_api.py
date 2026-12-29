from contextlib import contextmanager
import sqlite3
from unittest.mock import patch
import uuid

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import main


def test_health_and_request_validation():
    main.app.dependency_overrides[main.authorize] = lambda: "alice"
    try:
        client = TestClient(main.app)
        assert client.get("/health").json() == {"status": "ok"}
        assert client.post("/chat", json={"question": ""}).status_code == 422
        assert client.post("/documents/upload", files={"file": ("bad.exe", b"abc")}).status_code == 400
    finally:
        main.app.dependency_overrides.clear()


def test_daily_quota_rejects_reservation():
    class Cursor:
        def fetchone(self):
            return {"total": main.settings.daily_token_limit}

    class FakeConnection:
        def execute(self, query, params=()):
            return Cursor()

    @contextmanager
    def fake_connection():
        yield FakeConnection()

    with patch.object(main, "connection", fake_connection):
        with pytest.raises(HTTPException) as error:
            main.reserve("alice", 1, "chat_reserved")
    assert error.value.status_code == 429


def test_rate_limit_rejects_excess_requests():
    class Cursor:
        def fetchone(self):
            return {"count": main.settings.requests_per_minute}

    class FakeConnection:
        def execute(self, query, params=()):
            return Cursor()

    @contextmanager
    def fake_connection():
        yield FakeConnection()

    with patch.object(main, "connection", fake_connection):
        with pytest.raises(HTTPException) as error:
            main.authorize("alice")
    assert error.value.status_code == 429


def test_history_orders_question_before_answer_with_same_timestamp():
    database = sqlite3.connect(":memory:")
    database.row_factory = sqlite3.Row
    database.executescript("""
        CREATE TABLE chat_sessions (session_id text, user_id text);
        CREATE TABLE chat_messages (message_id text, session_id text, role text, content text, citations text, created_at text);
        INSERT INTO chat_sessions VALUES ('00000000-0000-0000-0000-000000000001', 'alice');
        INSERT INTO chat_messages VALUES ('00000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000001', 'assistant', 'answer', '[]', '2026-01-01');
        INSERT INTO chat_messages VALUES ('00000000-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000001', 'user', 'question', '[]', '2026-01-01');
    """)

    class Connection:
        def execute(self, query, parameters):
            return database.execute(query.replace("%s", "?"), tuple(str(value) for value in parameters))

    @contextmanager
    def fake_connection():
        yield Connection()

    try:
        with patch.object(main, "connection", fake_connection):
            messages = main.history(uuid.UUID("00000000-0000-0000-0000-000000000001"), "alice")
        assert [message["role"] for message in messages] == ["user", "assistant"]
    finally:
        database.close()


@pytest.mark.parametrize("database_state, expected", [
    ({"table_count": 6, "vector_enabled": True, "dimensions": 768}, 200),
    ({"table_count": 5, "vector_enabled": True, "dimensions": 768}, 503),
    ({"table_count": 6, "vector_enabled": False, "dimensions": 768}, 503),
    ({"table_count": 6, "vector_enabled": True, "dimensions": 1536}, 503),
])
def test_readiness_checks_schema(monkeypatch, database_state, expected):
    class Cursor:
        def fetchone(self):
            return database_state

    class Connection:
        def execute(self, query):
            return Cursor()

    @contextmanager
    def fake_connection():
        yield Connection()

    monkeypatch.setattr(main.settings, "bucket_name", "test-bucket")
    monkeypatch.setattr(main.settings, "google_cloud_project", "test-project")
    monkeypatch.setattr(main.settings, "google_client_id", "test-client")
    monkeypatch.setattr(main.settings, "vector_dimensions", 768)
    with patch.object(main, "connection", fake_connection):
        assert TestClient(main.app).get("/ready").status_code == expected