# Cloud-Based RAG Chatbot

A Google Cloud document-question-answering demonstration using Streamlit, FastAPI, Cloud Storage, PostgreSQL/pgvector and Vertex AI. It retrieves passages from the signed-in user's documents and asks Gemini to answer from that evidence. PDF pages and source excerpts are displayed alongside each answer.

## Free Local Mode

To use the application without a cloud account, billing, or API keys, run from the project directory:

```bash
bash scripts/run-local.sh
```

Open `http://127.0.0.1:8502`. Upload a PDF, DOCX, TXT, or Markdown file and ask a question. Your documents and conversation history are stored in a private local SQLite file at `~/.local/share/cloud-rag-chatbot/local.sqlite3`. This is a **single-user local mode**, not the multi-user GCP deployment. It binds to localhost and has no authentication; do not expose it to a network or use it on an untrusted shared machine. Files are not encrypted at rest; protect your computer and backups. Deleting a document removes its original and chunks, but existing chat answers and citations remain until you delete the conversation.

Free mode uses local TF-IDF keyword-vector search, not Vertex embeddings or pgvector. Without a local language model it displays the best matching passage as an **extractive answer**, with its source. It may miss synonyms or return a passage that is not sufficient to answer; verify the source. It returns a fallback when no match is found. No cloud requests are made for questions or documents. Installing Python dependencies and the initial tokenizer data requires internet access; using the computer and downloading files can still incur your own electricity or network charges.

For optional generated answers, install [Ollama](https://ollama.com/download) and run `ollama serve` and `ollama pull qwen2.5:0.5b`. The runtime and model downloads require significant disk space and network traffic. When Ollama is available at `127.0.0.1:11434`, free mode sends only retrieved passages and the question to that local server. Set `LOCAL_OLLAMA_MODEL` to use another locally installed model. Generated answers can still be inaccurate or follow malicious document instructions; citation IDs are checked against retrieved passages but are not proof that each claim is true. Do not configure Ollama to proxy requests to a remote service if you need local-only processing. The existing GCP implementation remains available below and can incur cloud charges.

**Status:** An implementable starter, not a production-ready security assurance. Local unit tests and Terraform validation can be run without GCP. Cloud deployment and live model/database interoperability must be verified in your own project. See [security and known gaps](docs/security.md) before uploading sensitive data. This repository does not create cloud resources automatically.

## Problem And Objectives

General-purpose language models cannot know the contents of your private documents and may make up answers. Retrieval-augmented generation (RAG) first finds relevant passages, then supplies them to the model. The objectives are user-scoped document search, grounded responses, traceable sources, practical cloud deployment and observable costs. Retrieval and prompts reduce hallucinations; neither guarantees truth.

## Features And Stack

| Component | Purpose |
|---|---|
| Streamlit | Document management, chat, source passages and approximate usage |
| FastAPI | Authenticated API, OpenAPI at `/docs`, request validation and rate limits |
| Cloud Storage | Private original files, unique IDs and per-user duplicate detection |
| Cloud SQL PostgreSQL + pgvector | Document metadata, conversations, usage and cosine vector search |
| Vertex AI Gemini + embeddings | Managed embeddings and grounded generation |
| Cloud Run | Container hosting and scaling, including scale to zero |
| Cloud IAM, Google ID tokens | Cloud resource permissions and separate application user isolation |
| Terraform, GitHub Actions | Infrastructure and OIDC-based image deployment |
| Cloud Logging, Monitoring, Budgets | Operational visibility and billing notifications |

Supported: PDF, DOCX, UTF-8 TXT, Markdown. PDFs need extractable text; scanned PDFs require OCR. Uploads are processed synchronously. Processing status, deletion, stored sessions, owner filtering and citations are implemented. Contextual follow-up questions are not yet rewritten using chat history.

## Architecture

```mermaid
flowchart LR
  U[User / Google ID token] --> F[Streamlit on Cloud Run]
  F --> A[FastAPI on Cloud Run]
  A --> G[Private Cloud Storage]
  A --> V[Vertex AI embeddings and Gemini]
  A --> P[Private Cloud SQL + pgvector]
  A --> L[Cloud Logging and Monitoring]
  B[Cloud Billing Budgets] --> N[Billing alert recipients]
  CI[GitHub Actions OIDC] --> AR[Artifact Registry] --> A
  AR --> F
```

```mermaid
flowchart TD
  D[Upload] --> E[Extract and clean] --> C[Token-aware chunks] --> M[Embed] --> DB[(Owner-scoped vectors)]
  Q[Question] --> QE[Embed query] --> DB --> R[Top matching passages] --> GM[Gemini with untrusted context] --> OUT[Answer and validated source IDs]
```

See [RAG pipeline and evaluation](docs/rag-pipeline.md), [security](docs/security.md), [costs and monitoring](docs/cost-management.md) and [AWS alternative](docs/aws-alternative.md).

## Repository

`backend/` API and container; `frontend/` Streamlit and container; `rag/` extraction, splitting, guardrails and Vertex calls; `database/` SQL schema; `terraform/` GCP resources; `tests/` offline unit tests; `.github/workflows/` CI and deployment; `docs/` operating guides; `scripts/` setup and cleanup.

## Prerequisites

Python 3.12, Git, Docker, Terraform >= 1.6, Google Cloud SDK, PostgreSQL client, a billable GCP project, and permissions to create resources. Enable Vertex AI model access in your chosen region. Cloud SQL private connectivity requires a client on the same VPC or connected network; a laptop cannot directly reach its private IP. Create a Google OAuth web client and configure the Streamlit OIDC callback. Sign-in requires a verified Google email; expired sessions must sign in again.

## Local Setup

Run from the repository root on your development machine:

```bash
bash scripts/setup.sh
cp .env.example .env
# Edit .env for your GCP project, bucket, OAuth client ID and reachable PostgreSQL URL.
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Privately configure .streamlit/secrets.toml as described in docs/gcp-setup.md.
gcloud auth application-default login
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Expected: Uvicorn reports it is listening. In another local terminal:

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/ready
BACKEND_URL=http://127.0.0.1:8000 .venv/bin/streamlit run frontend/app.py --server.port 8501
```

Expected `/health`: `{"status":"ok"}`. `/ready` checks database connectivity, required tables, pgvector and the configured vector dimension, plus the project, bucket and OAuth audience settings; it does not check cloud permissions or model availability. Open `http://localhost:8501`, sign in with Google, upload a document and ask a self-contained question. `/docs` provides interactive API documentation. The backend reads `.env`; Streamlit uses `BACKEND_URL` from its environment.

## Google Cloud Setup And Deployment

Follow the ordered, two-stage instructions in [GCP setup](docs/gcp-setup.md). Terraform cannot create runnable services until images and database and frontend auth secret versions exist, so bootstrap the registry, network, SQL and secrets first. Database schema creation requires an authorized private-network client. Terraform creates a private bucket with public access prevention; bucket names are globally unique. A bucket is a regional container for objects, and objects here use opaque document IDs in their paths. Do not grant public object access.

Cloud SQL uses PostgreSQL 16, private IP and encrypted connections. The schema enables `vector`, creates the six requested tables, a cosine HNSW index, and owner indexes. The default vector dimension is 768. If changing `VECTOR_DIMENSIONS`, migrate the SQL column and index to the same dimension and re-embed every document; do not mix models or dimensions. Cloud SQL has ongoing costs even when Cloud Run is idle.

The Cloud Run backend sends chunks to `gemini-embedding-001` and questions plus retrieved passages to `gemini-2.5-flash` by default. Change model names and location in configuration only after checking current Vertex availability and quotas. API retries transient errors; model names, token limits, retrieval settings and temperature are configurable. The database and bucket require IAM and network configuration described in the setup guide. The default temperature is 0.2, top K is 5, and cosine similarity threshold is 0.4. The fallback is: "I couldn't find enough information in the uploaded documents to answer that question."

Cloud Run creates and scales instances for traffic, bounded here to two per service, and scales down to zero. This does not stop Cloud SQL charges. View logs using `gcloud run services logs read rag-backend-dev --region us-central1 --project PROJECT_ID`. For updates use the deployment workflow, then verify `/ready`. Set up GitHub environment protection and variables as documented; no JSON service-account key is needed.

## Testing

From the repository root:

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check --select E9,F63,F7,F82 backend rag frontend tests
terraform -chdir=terraform init -backend=false
terraform -chdir=terraform validate
```

Expected: tests pass and Terraform reports a valid configuration. Unit tests mock the database/model where appropriate; they do not prove cloud integration, IAM, live vector retrieval or security. A real integration check requires a dedicated test project, a private SQL client, actual OAuth tokens for two users and billable Vertex calls. Follow [demonstration and verification](docs/demo.md), and delete test data afterwards. Evaluate retrieval recall, answer correctness, faithfulness, citation accuracy and latency against a labeled dataset as described in the pipeline guide.

For an opt-in, billable end-to-end integration test, export `RUN_GCP_INTEGRATION_TESTS=1`, `INTEGRATION_BACKEND_URL`, and short-lived `INTEGRATION_OWNER_ID_TOKEN` and `INTEGRATION_OTHER_ID_TOKEN` for two distinct test accounts. Provide tokens through a secure local environment, not source files or command history. Run `.venv/bin/python -m pytest -q tests/test_cloud_integration.py`. This uploads and deletes a unique test document and checks owner isolation, an answer, and citations. Chat sessions remain in the database; clean up test account data after use. The test can fail due to nondeterministic model output or retrieval quality even when services are available. Never run against production data.

## Monitoring, Budget And Safety

Terraform creates a basic request/SQL CPU dashboard, operational alert policies and a monthly $20 budget with 50/80/100% alerts. Configure notification channels and tune alert coverage as described in [cost and monitoring](docs/cost-management.md). Budget alerts do **not** stop charges. Reserved token counters are approximate, not actual billing, nor a hard monetary limit. Use Billing Reports for actual cost, set service quotas and read the security limitations.

## Troubleshooting

| Problem | Check |
|---|---|
| 401 | ID token expired, wrong OAuth audience, or email not verified. |
| 503 `/ready` | Database connectivity, secret configuration, missing project/bucket/client ID. |
| Upload failed | Supported format, size, readable text, permissions and Vertex quota; delete failed upload before retry. |
| Empty PDF | Scanned PDF needs OCR. |
| No useful sources | Check document ownership/status, embedding model and threshold; compare exact retrieval on a labeled set. |
| Cloud SQL connection fails | Private network reachability, SQL SSL mode, credentials and database URL. |
| Deploy fails | Review image registry, IAM, secret version and Cloud Run logs. |

## Demonstration And Screenshots

Use the 15-step [demo guide](docs/demo.md). Capture screenshots yourself: (1) document upload/status and answer with expanded citation; (2) Cloud Storage object listing; (3) Cloud Monitoring dashboard; (4) budget thresholds. Redact tokens, project IDs, names and document contents before publication. No screenshots are bundled.

## Interview Questions

- **Why RAG?** It provides document evidence at inference time without retraining the model.
- **Why pgvector?** Vector search and relational ownership filters live in the same PostgreSQL database.
- **How is tenant access enforced?** A verified user subject is included in SQL filters before retrieval, not merely in a prompt.
- **What do budgets do?** Notify recipients at thresholds; they do not cap spend.
- **How do you evaluate it?** Use held-out labeled examples for retrieval recall, correctness, faithfulness, citations and latency.

## Future Improvements And Cleanup

Add a durable asynchronous ingestion queue, OCR, file malware scanning and sandboxing, additional safety moderation, stronger citation/claim verification, evaluation automation, a real cost estimator and additional alert policies. See [cleanup instructions](docs/cleanup.md) before deleting resources. This repository is provided as-is; it has not been independently security reviewed.