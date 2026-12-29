from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    google_cloud_project: str = ""
    google_cloud_location: str = "us-central1"
    bucket_name: str = ""
    database_url: str = ""
    google_client_id: str = ""
    allowed_origins: str = "http://localhost:8501"
    embedding_model: str = "gemini-embedding-001"
    generation_model: str = "gemini-2.5-flash"
    vector_dimensions: int = 768
    chunk_size: int = 800
    chunk_overlap: int = 100
    top_k: int = 5
    min_similarity: float = 0.4
    max_upload_bytes: int = 10485760
    max_document_expanded_bytes: int = 52428800
    max_pdf_pages: int = 300
    max_document_tokens: int = 50000
    max_question_chars: int = 4000
    max_output_tokens: int = 512
    temperature: float = 0.2
    requests_per_minute: int = 20
    daily_token_limit: int = 100000
    admin_subjects: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()