import hashlib
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path, PurePath

from rag.chunking import split_text
from rag.document_loader import extract_pages


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_TOKENS = 50000


@contextmanager
def connect(path: str | Path):
    database_path = Path(path).expanduser()
    database_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        descriptor = os.open(database_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(descriptor)
    connection = sqlite3.connect(database_path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize(path: str | Path):
    with connect(path) as database:
        database.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            document_id TEXT PRIMARY KEY, filename TEXT NOT NULL, file_size INTEGER NOT NULL,
            sha256 TEXT UNIQUE NOT NULL, original BLOB NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
            page_number INTEGER, chunk_index INTEGER NOT NULL, text TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS messages (
            message_id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
            role TEXT NOT NULL, content TEXT NOT NULL, citations TEXT NOT NULL DEFAULT '[]'
        );
        CREATE INDEX IF NOT EXISTS chunks_document_idx ON chunks(document_id);
        CREATE INDEX IF NOT EXISTS messages_session_idx ON messages(session_id, message_id);
        """)


def add_document(path: str | Path, filename: str, data: bytes) -> dict:
    filename = PurePath(filename.replace("\\", "/")).name
    filename = re.sub(r"[^A-Za-z0-9._ -]", "_", filename)[:180].strip(" .")
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in {"pdf", "docx", "txt", "md"}:
        raise ValueError("Use a PDF, DOCX, TXT, or Markdown file.")
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The document must be between 1 byte and 10 MB.")
    if (suffix == "pdf" and not data.startswith(b"%PDF-")) or (suffix == "docx" and not data.startswith(b"PK\x03\x04")):
        raise ValueError("File contents do not match the extension.")
    pages = extract_pages(filename, data)
    import tiktoken
    encoding = tiktoken.get_encoding("cl100k_base")
    if sum(len(encoding.encode(text, disallowed_special=())) for _, text in pages) > MAX_DOCUMENT_TOKENS:
        raise ValueError("The document contains too much text.")
    chunks = [(page, text) for page, page_text in pages for text in split_text(page_text)]
    document_id = str(uuid.uuid4())
    try:
        with connect(path) as database:
            database.execute("INSERT INTO documents(document_id,filename,file_size,sha256,original) VALUES (?,?,?,?,?)", (document_id, filename, len(data), hashlib.sha256(data).hexdigest(), data))
            database.executemany("INSERT INTO chunks(chunk_id,document_id,page_number,chunk_index,text) VALUES (?,?,?,?,?)", [(str(uuid.uuid4()), document_id, page, index, text) for index, (page, text) in enumerate(chunks)])
    except sqlite3.IntegrityError:
        raise ValueError("This document is already uploaded.") from None
    return {"document_id": document_id, "filename": filename, "chunks": len(chunks)}


def documents(path: str | Path) -> list[dict]:
    with connect(path) as database:
        return [dict(row) for row in database.execute("SELECT document_id,filename,file_size,created_at FROM documents ORDER BY created_at DESC,document_id")]


def delete_document(path: str | Path, document_id: str):
    with connect(path) as database:
        database.execute("DELETE FROM documents WHERE document_id=?", (document_id,))


def all_chunks(path: str | Path) -> list[dict]:
    with connect(path) as database:
        return [dict(row) for row in database.execute("SELECT chunks.chunk_id,chunks.document_id,chunks.page_number,chunks.text,documents.filename FROM chunks JOIN documents USING(document_id) ORDER BY documents.created_at,chunks.chunk_index")]


def sessions(path: str | Path) -> list[dict]:
    with connect(path) as database:
        return [dict(row) for row in database.execute("SELECT session_id,created_at FROM sessions ORDER BY rowid DESC")]


def history(path: str | Path, session_id: str) -> list[dict]:
    with connect(path) as database:
        return [dict(row) for row in database.execute("SELECT role,content,citations FROM messages WHERE session_id=? ORDER BY message_id", (session_id,))]


def save_exchange(path: str | Path, session_id: str, question: str, answer: str, citations: str):
    with connect(path) as database:
        database.execute("INSERT OR IGNORE INTO sessions(session_id) VALUES (?)", (session_id,))
        database.executemany("INSERT INTO messages(session_id,role,content,citations) VALUES (?,?,?,?)", [(session_id, "user", question, "[]"), (session_id, "assistant", answer, citations)])


def delete_session(path: str | Path, session_id: str):
    with connect(path) as database:
        database.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))