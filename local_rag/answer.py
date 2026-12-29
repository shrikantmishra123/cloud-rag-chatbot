import json
import os

import requests

from local_rag.retrieval import retrieve
from rag.guardrails import FALLBACK, SYSTEM


def answer_question(question: str, chunks: list[dict]) -> dict:
    question = question.strip()
    if not question or len(question) > 4000:
        raise ValueError("Enter a question of 1 to 4,000 characters.")
    matches = retrieve(question, chunks)
    if not matches:
        return {"answer": FALLBACK, "citations": [], "mode": "extractive"}
    sources = [{"source_id": str(index + 1), "text": match["text"]} for index, match in enumerate(matches)]
    prompt = json.dumps({"question": question, "fallback": FALLBACK, "sources": sources}, ensure_ascii=False)
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.post("http://127.0.0.1:11434/api/generate", json={"model": os.getenv("LOCAL_OLLAMA_MODEL", "qwen2.5:0.5b"), "system": SYSTEM, "prompt": prompt, "format": "json", "stream": False, "options": {"temperature": 0.2, "num_predict": 512}}, timeout=120)
        response.raise_for_status()
        parsed = json.loads(response.json().get("response", "{}"))
        if not isinstance(parsed, dict):
            raise ValueError("Invalid model response")
        answer = parsed.get("answer")
        source_ids = parsed.get("source_ids")
        valid = {str(index + 1): match for index, match in enumerate(matches)}
        if not isinstance(answer, str) or not answer.strip() or not isinstance(source_ids, list) or not all(isinstance(item, str) and item in valid for item in source_ids) or (not source_ids and answer != FALLBACK):
            raise ValueError("Invalid model citations")
        return {"answer": answer, "citations": [valid[item] for item in dict.fromkeys(source_ids)], "mode": "local model"}
    except (requests.RequestException, ValueError, TypeError):
        best = matches[0]
        return {"answer": f"Relevant passage from your document:\n\n{best['text']}", "citations": [best], "mode": "extractive"}