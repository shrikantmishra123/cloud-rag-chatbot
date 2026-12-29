import hashlib
import json
import logging
import re
import time
import uuid
from pathlib import PurePath

import tiktoken
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from google.cloud import storage
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from backend.app.auth import current_user
from backend.app.config import get_settings
from backend.app.db import connection
from rag.chunking import split_text
from rag.document_loader import extract_pages
from rag.guardrails import FALLBACK, SYSTEM, suspicious
from rag.vertex import embed, generate

settings = get_settings()
app = FastAPI(title="Document Intelligence API")
app.add_middleware(CORSMiddleware, allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()], allow_credentials=False, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type"])
logger = logging.getLogger("rag")
logging.basicConfig(level=logging.INFO, format="%(message)s")


def event(name: str, **fields):
    logger.info(json.dumps({"event": name, **fields}))


def authorize(user: str = Depends(current_user)) -> str:
    with connection() as conn:
        conn.execute("INSERT INTO users(user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user,))
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (user,))
        count = conn.execute("SELECT count(*) AS count FROM usage_events WHERE user_id=%s AND event_type='request' AND created_at > now() - interval '1 minute'", (user,)).fetchone()["count"]
        if count >= settings.requests_per_minute:
            raise HTTPException(429, "Request rate limit reached. Try again shortly.")
        conn.execute("INSERT INTO usage_events(user_id,event_type) VALUES (%s,'request')", (user,))
    return user


def reserve(user: str, tokens: int, kind: str):
    with connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (user,))
        used = conn.execute("SELECT COALESCE(sum(tokens),0) AS total FROM usage_events WHERE user_id=%s AND event_type IN ('embedding_reserved','chat_reserved') AND created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'", (user,)).fetchone()["total"]
        if used + tokens > settings.daily_token_limit:
            raise HTTPException(429, "Daily AI token budget reached.")
        conn.execute("INSERT INTO usage_events(user_id,event_type,tokens) VALUES (%s,%s,%s)", (user, kind, tokens))


def bucket():
    return storage.Client(project=settings.google_cloud_project).bucket(settings.bucket_name)


def token_count(text: str) -> int:
    return len(tiktoken.get_encoding("cl100k_base").encode(text, disallowed_special=()))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        with connection() as conn:
            state = conn.execute("SELECT (SELECT count(*) FROM (VALUES ('users'),('documents'),('document_chunks'),('chat_sessions'),('chat_messages'),('usage_events')) AS required(name) WHERE to_regclass('public.' || name) IS NOT NULL) AS table_count, EXISTS (SELECT 1 FROM pg_extension WHERE extname='vector') AS vector_enabled, (SELECT atttypmod FROM pg_attribute WHERE attrelid=to_regclass('public.document_chunks') AND attname='embedding' AND NOT attisdropped) AS dimensions").fetchone()
            if state["table_count"] != 6 or not state["vector_enabled"] or state["dimensions"] != settings.vector_dimensions:
                raise ValueError("Database schema is not ready")
        if not all((settings.bucket_name, settings.google_cloud_project, settings.google_client_id)):
            raise ValueError("Missing configuration")
        return {"status": "ready"}
    except Exception:
        raise HTTPException(503, "Service is not ready") from None


@app.post("/documents/upload", status_code=201)
def upload(file: UploadFile = File(...), user: str = Depends(authorize)):
    filename = PurePath((file.filename or "").replace("\\", "/")).name
    filename = re.sub(r"[^A-Za-z0-9._ -]", "_", filename)[:180].strip(" .")
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in {"pdf", "docx", "txt", "md"}:
        raise HTTPException(400, "Use PDF, DOCX, TXT, or Markdown files.")
    data = file.file.read(settings.max_upload_bytes + 1)
    if not data or len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "File is empty or exceeds the upload limit.")
    if (suffix == "pdf" and not data.startswith(b"%PDF-")) or (suffix == "docx" and not data.startswith(b"PK\x03\x04")):
        raise HTTPException(400, "File contents do not match the extension.")
    try:
        pages = extract_pages(filename, data, settings.max_document_expanded_bytes, settings.max_pdf_pages)
    except Exception as exc:
        message = str(exc) if isinstance(exc, (ValueError, UnicodeDecodeError)) else "Invalid or damaged document."
        raise HTTPException(400, message) from None
    document_tokens = sum(token_count(text) for _, text in pages)
    if document_tokens > settings.max_document_tokens:
        raise HTTPException(413, "Document contains too much text.")
    chunks = [(page, chunk) for page, text in pages for chunk in split_text(text, settings.chunk_size, settings.chunk_overlap)]
    document_id = uuid.uuid4()
    object_name = f"documents/{user}/{document_id}/{filename}"
    digest = hashlib.sha256(data).hexdigest()
    try:
        with connection() as conn:
            conn.execute("INSERT INTO documents(document_id,user_id,filename,file_type,file_size,sha256,processing_status,storage_path) VALUES (%s,%s,%s,%s,%s,%s,'processing',%s)", (document_id, user, filename, suffix, len(data), digest, object_name))
    except UniqueViolation:
        raise HTTPException(409, "This document has already been uploaded.") from None
    try:
        reserve(user, sum(token_count(text) for _, text in chunks), "embedding_reserved")
        bucket().blob(object_name).upload_from_string(data, content_type="application/octet-stream", timeout=60)
        for index, (page, text) in enumerate(chunks):
            vector = embed(text, "RETRIEVAL_DOCUMENT")
            with connection() as conn:
                conn.execute("INSERT INTO document_chunks(chunk_id,document_id,chunk_text,embedding,page_number,chunk_index) VALUES (%s,%s,%s,%s::vector,%s,%s)", (uuid.uuid4(), document_id, text, str(vector), page, index))
        with connection() as conn:
            conn.execute("UPDATE documents SET processing_status='ready' WHERE document_id=%s AND user_id=%s", (document_id, user))
        event("document_ingested", document_id=str(document_id), chunks=len(chunks), suspicious_chunks=sum(suspicious(text) for _, text in chunks))
    except Exception as exc:
        with connection() as conn:
            conn.execute("UPDATE documents SET processing_status='failed', error_message=%s WHERE document_id=%s AND user_id=%s", ("Processing failed. Delete this document and retry.", document_id, user))
        event("ingestion_failed", document_id=str(document_id), error_type=type(exc).__name__)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, "Document processing failed. Delete the document and retry.") from None
    return {"document_id": str(document_id), "processing_status": "ready", "chunks": len(chunks)}


@app.get("/documents")
def documents(user: str = Depends(authorize)):
    with connection() as conn:
        return conn.execute("SELECT document_id,filename,file_type,file_size,upload_timestamp,processing_status,error_message FROM documents WHERE user_id=%s ORDER BY upload_timestamp DESC", (user,)).fetchall()


@app.get("/documents/{document_id}")
def document(document_id: uuid.UUID, user: str = Depends(authorize)):
    with connection() as conn:
        row = conn.execute("SELECT document_id,filename,file_type,file_size,upload_timestamp,processing_status,error_message FROM documents WHERE document_id=%s AND user_id=%s", (document_id, user)).fetchone()
    if not row:
        raise HTTPException(404, "Document not found")
    return row


@app.delete("/documents/{document_id}")
def delete_document(document_id: uuid.UUID, user: str = Depends(authorize)):
    with connection() as conn:
        row = conn.execute("SELECT storage_path FROM documents WHERE document_id=%s AND user_id=%s", (document_id, user)).fetchone()
        if not row:
            raise HTTPException(404, "Document not found")
        blob = bucket().blob(row["storage_path"])
        if blob.exists(timeout=30):
            blob.delete(timeout=30)
        conn.execute("DELETE FROM documents WHERE document_id=%s AND user_id=%s", (document_id, user))
    return {"status": "deleted"}


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)


@app.post("/chat")
def chat(body: ChatRequest, user: str = Depends(authorize)):
    start = time.monotonic()
    question = body.question.strip()
    if not question or len(question) > settings.max_question_chars:
        raise HTTPException(422, "Question is empty or too long.")
    session_id = body.session_id or uuid.uuid4()
    with connection() as conn:
        if body.session_id:
            if not conn.execute("SELECT 1 FROM chat_sessions WHERE session_id=%s AND user_id=%s", (session_id, user)).fetchone():
                raise HTTPException(404, "Session not found")
        else:
            conn.execute("INSERT INTO chat_sessions(session_id,user_id) VALUES (%s,%s)", (session_id, user))
    reserve(user, token_count(question) + settings.top_k * settings.chunk_size + settings.max_output_tokens, "chat_reserved")
    try:
        vector = embed(question, "RETRIEVAL_QUERY")
        retrieval_start = time.monotonic()
        with connection() as conn:
            rows = conn.execute("SELECT c.chunk_id,c.chunk_text,c.page_number,d.filename,d.document_id,1-(c.embedding <=> %s::vector) AS similarity FROM document_chunks c JOIN documents d ON d.document_id=c.document_id WHERE d.user_id=%s AND d.processing_status='ready' AND (%s::uuid[] IS NULL OR d.document_id = ANY(%s::uuid[])) AND 1-(c.embedding <=> %s::vector) >= %s ORDER BY c.embedding <=> %s::vector LIMIT %s", (str(vector), user, body.document_ids, body.document_ids, str(vector), settings.min_similarity, str(vector), settings.top_k)).fetchall()
        retrieval_ms = (time.monotonic() - retrieval_start) * 1000
        citations = []
        answer = FALLBACK
        actual_tokens = 0
        model_ms = 0.0
        if rows:
            sources = [{"source_id": str(index + 1), "text": row["chunk_text"]} for index, row in enumerate(rows)]
            prompt = json.dumps({"question": question, "fallback": FALLBACK, "sources": sources}, ensure_ascii=False)
            result, actual_tokens, model_ms = generate(prompt, SYSTEM)
            try:
                parsed = json.loads(result)
            except (TypeError, json.JSONDecodeError):
                parsed = {}
            if not isinstance(parsed, dict):
                parsed = {}
            candidate = parsed.get("answer", FALLBACK)
            ids = parsed.get("source_ids", [])
            valid = {str(index + 1): row for index, row in enumerate(rows)}
            if isinstance(candidate, str) and isinstance(ids, list) and all(isinstance(item, str) and item in valid for item in ids) and (ids or candidate == FALLBACK):
                answer = candidate
                citations = [{"source_id": item, "document_id": str(valid[item]["document_id"]), "filename": valid[item]["filename"], "page_number": valid[item]["page_number"], "passage": valid[item]["chunk_text"]} for item in dict.fromkeys(ids)]
        with connection() as conn:
            for role, content, refs in (("user", question, []), ("assistant", answer, citations)):
                conn.execute("INSERT INTO chat_messages(message_id,session_id,role,content,citations) VALUES (%s,%s,%s,%s,%s)", (uuid.uuid4(), session_id, role, content, Jsonb(refs)))
            conn.execute("INSERT INTO usage_events(user_id,event_type,tokens,latency_ms) VALUES (%s,'generation_actual',%s,%s)", (user, actual_tokens, model_ms))
        event("chat_complete", retrieval_ms=round(retrieval_ms, 2), latency_ms=round((time.monotonic()-start)*1000, 2), model_tokens=actual_tokens, model_ms=round(model_ms, 2), sources=len(citations))
        return {"session_id": str(session_id), "answer": answer, "citations": citations}
    except HTTPException:
        raise
    except Exception as exc:
        event("chat_failed", error_type=type(exc).__name__)
        raise HTTPException(502, "AI processing failed. Please retry.") from None


@app.get("/chat/sessions")
def sessions(user: str = Depends(authorize)):
    with connection() as conn:
        return conn.execute("SELECT session_id,created_at FROM chat_sessions WHERE user_id=%s ORDER BY created_at DESC LIMIT 100", (user,)).fetchall()


@app.get("/chat/history")
def history(session_id: uuid.UUID, user: str = Depends(authorize)):
    with connection() as conn:
        if not conn.execute("SELECT 1 FROM chat_sessions WHERE session_id=%s AND user_id=%s", (session_id, user)).fetchone():
            raise HTTPException(404, "Session not found")
        return conn.execute("SELECT role,content,citations,created_at FROM chat_messages WHERE session_id=%s ORDER BY created_at,CASE role WHEN 'user' THEN 0 ELSE 1 END,message_id", (session_id,)).fetchall()


@app.get("/usage")
def usage(user: str = Depends(authorize)):
    with connection() as conn:
        rows = conn.execute("SELECT event_type,count(*) AS requests,COALESCE(sum(tokens) FILTER (WHERE event_type IN ('embedding_reserved','chat_reserved')),0) AS reserved_tokens,COALESCE(sum(tokens) FILTER (WHERE event_type='generation_actual'),0) AS model_tokens FROM usage_events WHERE user_id=%s AND created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' GROUP BY event_type ORDER BY event_type", (user,)).fetchall()
    return {"period": "UTC day", "daily_token_limit": settings.daily_token_limit, "events": rows, "note": "Reservations are estimates, not actual billing."}


@app.get("/admin/health")
def admin_health(user: str = Depends(authorize)):
    if user not in {subject.strip() for subject in settings.admin_subjects.split(",") if subject.strip()}:
        raise HTTPException(403, "Administrator access required")
    return ready()