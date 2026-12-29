import os
import uuid

import pytest
import requests


pytestmark = pytest.mark.skipif(os.getenv("RUN_GCP_INTEGRATION_TESTS") != "1", reason="Set RUN_GCP_INTEGRATION_TESTS=1 for billable live integration tests")


def test_live_upload_retrieve_isolate_and_delete():
    endpoint = os.environ["INTEGRATION_BACKEND_URL"].rstrip("/")
    owner_token = os.environ["INTEGRATION_OWNER_ID_TOKEN"]
    other_token = os.environ["INTEGRATION_OTHER_ID_TOKEN"]
    assert owner_token != other_token
    owner = {"Authorization": f"Bearer {owner_token}"}
    other = {"Authorization": f"Bearer {other_token}"}
    marker = f"project-{uuid.uuid4().hex}"
    payload = f"The unique project identifier is {marker}. The project owner is Example Team."
    response = requests.post(f"{endpoint}/documents/upload", headers=owner, files={"file": (f"{marker}.txt", payload.encode(), "text/plain")}, timeout=180)
    assert response.status_code == 201, f"Upload failed with HTTP {response.status_code}"
    document_id = response.json()["document_id"]
    try:
        assert requests.get(f"{endpoint}/documents/{document_id}", headers=other, timeout=30).status_code == 404
        response = requests.post(f"{endpoint}/chat", headers=owner, json={"question": f"What is the project identifier for {marker}?", "document_ids": [document_id]}, timeout=180)
        assert response.status_code == 200, f"Chat failed with HTTP {response.status_code}"
        result = response.json()
        assert marker in result["answer"]
        assert result["citations"]
        assert all(item["document_id"] == document_id and marker in item["passage"] for item in result["citations"])
        response = requests.get(f"{endpoint}/chat/history", headers=other, params={"session_id": result["session_id"]}, timeout=30)
        assert response.status_code == 404
    finally:
        response = requests.delete(f"{endpoint}/documents/{document_id}", headers=owner, timeout=60)
        assert response.status_code == 200, f"Cleanup failed with HTTP {response.status_code}; delete test document {document_id} manually"