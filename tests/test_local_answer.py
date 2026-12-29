import json
from unittest.mock import patch

import requests

from local_rag.answer import answer_question
from rag.guardrails import FALLBACK


CHUNKS = [{"text": "Docker packages applications in containers.", "filename": "docker.txt", "page_number": None, "document_id": "doc"}]


def test_offline_extractive_answer_and_fallback():
    with patch("local_rag.answer.requests.Session.post", side_effect=requests.ConnectionError):
        result = answer_question("What does Docker package?", CHUNKS)
    assert result["mode"] == "extractive"
    assert result["citations"][0]["filename"] == "docker.txt"
    assert answer_question("What is photosynthesis?", CHUNKS)["answer"] == FALLBACK


def test_model_citations_are_validated():
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"response": json.dumps({"answer": "invented", "source_ids": ["999"]})}

    with patch("local_rag.answer.requests.Session.post", return_value=Response()):
        result = answer_question("What does Docker package?", CHUNKS)
    assert result["mode"] == "extractive"
    assert result["answer"] != "invented"


def test_local_model_answer_preserves_validated_source():
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"response": json.dumps({"answer": "Applications", "source_ids": ["1"]})}

    with patch("local_rag.answer.requests.Session.post", return_value=Response()):
        result = answer_question("What does Docker package?", CHUNKS)
    assert result["mode"] == "local model"
    assert result["answer"] == "Applications"
    assert result["citations"][0]["document_id"] == "doc"