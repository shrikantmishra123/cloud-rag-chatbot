# RAG pipeline

1. Authenticate a Google identity and validate the uploaded size and extension. Files are private Cloud Storage objects; PostgreSQL tracks their owner and status.
2. `pypdf` extracts text page by page. DOCX, Markdown and text yield a document-level passage with no page number. Image-only PDFs need OCR before upload. Invalid and encrypted files fail with an explanation.
3. Clean whitespace and split the extracted text with a token-aware tokenizer into 800-token chunks with 100-token overlap by default. This is an approximation of Vertex model tokens, not the model's exact tokenizer.
4. Vertex AI embeds each chunk. An embedding is a list of numbers representing semantic meaning. The default 768-dimensional vectors are stored with text, document ID, page and chunk index in pgvector.
5. On a question, embed the question; PostgreSQL searches with cosine distance `<=>`, filtering by the authenticated owner and optional document IDs, ready status, and a similarity threshold. pgvector adds vector types and similarity operators to PostgreSQL, alongside regular relational authorization and metadata filters. Cosine similarity measures the direction of vectors; higher is more similar, not proof of relevance.
6. Only retrieved passages are sent to Gemini as untrusted context. A low-temperature prompt asks for JSON and source IDs. The server validates returned IDs against the retrieved set and otherwise returns a fallback. Sources contain exact retrieved text and PDF page numbers.

Tune `TOP_K`, `MIN_SIMILARITY`, chunk size and overlap on representative questions. HNSW approximate indexes can lose recall, especially with restrictive owner filters: compare to exact scans and adjust indexing or partitioning at scale. Create a held-out labeled set with document IDs and expected pages; measure recall@k, answer correctness, faithfulness against passages, citation precision and p50/p95 latency. Review answers manually; similarity scores and model-generated citations alone are not quality evaluation. Conversation history is stored and displayed, but the current retrieval query uses only the latest question, so users should make questions self-contained.

For a lightweight offline summary, create one JSON object per line with human-reviewed fields, for example:

```json
{"expected_sources":["guide.pdf:4"],"retrieved_sources":["guide.pdf:4"],"cited_sources":["guide.pdf:4"],"reviewed_correct_citations":["guide.pdf:4"],"answer_correct":true,"faithful":true,"latency_ms":1200}
```

Run `.venv/bin/python scripts/evaluate.py reviewed.jsonl` from the repository root. It calculates mean retrieval recall, mean citation precision, reviewed answer correctness and faithfulness, and median/maximum latency. Cases without expected sources or citations are omitted from the respective mean. These metrics depend on accurate human labels and do not automatically assess model output; measure p95 separately for sufficiently large datasets.