CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS users (user_id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS documents (
 document_id uuid PRIMARY KEY, user_id text NOT NULL REFERENCES users(user_id), filename text NOT NULL,
 file_type text NOT NULL, file_size bigint NOT NULL, sha256 text NOT NULL,
 upload_timestamp timestamptz NOT NULL DEFAULT now(), processing_status text NOT NULL,
 storage_path text NOT NULL, error_message text, UNIQUE (user_id, sha256)
);
CREATE TABLE IF NOT EXISTS document_chunks (
 chunk_id uuid PRIMARY KEY, document_id uuid NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
 chunk_text text NOT NULL, embedding vector(768) NOT NULL, page_number integer, chunk_index integer NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (document_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS documents_owner_idx ON documents(user_id, upload_timestamp DESC);
CREATE INDEX IF NOT EXISTS chunks_document_idx ON document_chunks(document_id);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx ON document_chunks USING hnsw (embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS chat_sessions (session_id uuid PRIMARY KEY, user_id text NOT NULL REFERENCES users(user_id), created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS sessions_owner_idx ON chat_sessions(user_id, created_at DESC);
CREATE TABLE IF NOT EXISTS chat_messages (message_id uuid PRIMARY KEY, session_id uuid NOT NULL REFERENCES chat_sessions(session_id) ON DELETE CASCADE, role text NOT NULL, content text NOT NULL, citations jsonb NOT NULL DEFAULT '[]', created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS messages_session_idx ON chat_messages(session_id, created_at);
CREATE TABLE IF NOT EXISTS usage_events (event_id bigserial PRIMARY KEY, user_id text NOT NULL REFERENCES users(user_id), event_type text NOT NULL, tokens integer NOT NULL DEFAULT 0, latency_ms double precision, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS usage_user_time_idx ON usage_events(user_id, created_at DESC);