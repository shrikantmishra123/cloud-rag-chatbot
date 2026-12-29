from pathlib import Path
from unittest.mock import patch

import requests
from streamlit.testing.v1 import AppTest

from local_rag import store


def test_local_workspace_renders_without_sign_in(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_RAG_DB", str(tmp_path / "local.db"))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "local_app.py").run(timeout=15)
    assert not app.exception
    assert any(title.value == "Document Intelligence" for title in app.title)
    assert not any(button.label == "Sign in with Google" for button in app.button)


def test_local_workspace_answers_from_uploaded_document(tmp_path, monkeypatch):
    database = tmp_path / "local.db"
    monkeypatch.setenv("LOCAL_RAG_DB", str(database))
    store.initialize(database)
    store.add_document(database, "notes.txt", b"Docker packages applications in containers.")
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "local_app.py").run(timeout=15)
    with patch("local_rag.answer.requests.Session.post", side_effect=requests.ConnectionError):
        app.chat_input[0].set_value("What does Docker package?").run(timeout=15)
    assert not app.exception
    assert len(app.chat_message) == 2
    assert any("Docker packages applications" in text.value for text in app.text)
    assert any("notes.txt" in expander.label for expander in app.expander)