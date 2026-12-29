import json

import pytest

from local_rag import store


def test_upload_duplicate_delete_and_history(tmp_path):
    path = tmp_path / "private" / "local.db"
    store.initialize(path)
    document = store.add_document(path, "../notes.txt", b"Docker packages applications in containers.")
    assert document["filename"] == "notes.txt"
    assert store.documents(path)[0]["document_id"] == document["document_id"]
    assert store.all_chunks(path)[0]["text"] == "Docker packages applications in containers."
    with pytest.raises(ValueError, match="already uploaded"):
        store.add_document(path, "copy.txt", b"Docker packages applications in containers.")
    store.save_exchange(path, "session", "Question", "Answer", json.dumps([]))
    assert [message["role"] for message in store.history(path, "session")] == ["user", "assistant"]
    store.delete_document(path, document["document_id"])
    assert store.documents(path) == []
    assert store.all_chunks(path) == []
    store.delete_session(path, "session")
    assert store.history(path, "session") == []
    assert path.stat().st_mode & 0o077 == 0


def test_rejects_bad_file_type_and_empty_upload(tmp_path):
    path = tmp_path / "local.db"
    store.initialize(path)
    with pytest.raises(ValueError):
        store.add_document(path, "notes.exe", b"data")
    with pytest.raises(ValueError):
        store.add_document(path, "notes.txt", b"")