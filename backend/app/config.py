from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM providers (free tiers)
    gemini_api_key: str = ""
    groq_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    groq_model: str = "openai/gpt-oss-120b"
    llm_provider: str = "auto"  # auto | gemini | groq | fake

    # Auth
    jwt_secret: str = "dev-only-insecure-secret-change-me-in-env"
    jwt_expire_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False

    # Storage
    data_dir: Path = Path("../data")
    database_url: str = ""
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "chunks"

    # Models
    dense_model: str = "intfloat/multilingual-e5-small"
    # int8-quantized ONNX (118 MB, ~3-4x faster on CPU); "onnx/model.onnx" for full fp32 (470 MB)
    dense_model_file: str = "onnx/model_qint8_avx512_vnni.onnx"
    sparse_model: str = "Qdrant/bm25"
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    rerank_enabled: bool = True

    # Ingestion
    max_upload_mb: int = 50
    ocr_languages: str = "eng+fra+ara"
    chunk_tokens: int = 400
    chunk_overlap: int = 60

    # Retrieval
    prefetch_k: int = 30
    top_k: int = 6
    max_context_tokens: int = 6000
    history_turns: int = 6
    summarize_after_turns: int = 12

    cors_origins: list[str] = ["http://localhost:3000"]

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'app.db').resolve()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
