from scripts.evaluate import evaluate


def test_reviewed_evaluation_metrics():
    result = evaluate([{"expected_sources": ["doc:1", "doc:2"], "retrieved_sources": ["doc:1"], "cited_sources": ["doc:1", "doc:3"], "reviewed_correct_citations": ["doc:1"], "answer_correct": True, "faithful": False, "latency_ms": 120}])
    assert result["mean_retrieval_recall"] == 0.5
    assert result["mean_citation_precision"] == 0.5
    assert result["answer_correctness"] == 1
    assert result["faithfulness"] == 0