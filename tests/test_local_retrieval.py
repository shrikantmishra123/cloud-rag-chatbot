from local_rag.retrieval import retrieve


def test_retrieves_relevant_passage_with_original_source():
    chunks = [
        {"text": "Docker packages applications in containers", "filename": "docker.pdf", "page_number": 4},
        {"text": "Kubernetes orchestrates container workloads", "filename": "kubernetes.pdf", "page_number": 7},
    ]
    results = retrieve("How does Kubernetes orchestrate container workloads?", chunks)
    assert results[0]["filename"] == "kubernetes.pdf"
    assert results[0]["page_number"] == 7
    assert results[0]["text"] == chunks[1]["text"]


def test_no_matching_words_returns_no_source():
    assert retrieve("What is photosynthesis?", [{"text": "Docker packages containers"}]) == []