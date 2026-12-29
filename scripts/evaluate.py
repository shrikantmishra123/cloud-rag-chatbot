"""Summarize manually reviewed RAG evaluation records in JSON Lines format."""

import argparse
import json
import statistics
from pathlib import Path


def evaluate(records: list[dict]) -> dict:
    if not records:
        raise ValueError("Evaluation file is empty")
    recalls = []
    citation_precisions = []
    correctness = []
    faithfulness = []
    latencies = []
    for record in records:
        expected = set(record["expected_sources"])
        retrieved = set(record["retrieved_sources"])
        cited = set(record["cited_sources"])
        relevant_citations = set(record["reviewed_correct_citations"])
        if expected:
            recalls.append(len(expected & retrieved) / len(expected))
        if cited:
            citation_precisions.append(len(cited & relevant_citations) / len(cited))
        correctness.append(float(record["answer_correct"]))
        faithfulness.append(float(record["faithful"]))
        latencies.append(float(record["latency_ms"]))
    return {
        "cases": len(records),
        "mean_retrieval_recall": statistics.mean(recalls) if recalls else None,
        "mean_citation_precision": statistics.mean(citation_precisions) if citation_precisions else None,
        "answer_correctness": statistics.mean(correctness),
        "faithfulness": statistics.mean(faithfulness),
        "median_latency_ms": statistics.median(latencies),
        "max_latency_ms": max(latencies),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, help="Reviewed JSON Lines evaluation file")
    arguments = parser.parse_args()
    with arguments.records.open(encoding="utf-8") as source:
        records = [json.loads(line) for line in source if line.strip()]
    print(json.dumps(evaluate(records), indent=2))


if __name__ == "__main__":
    main()