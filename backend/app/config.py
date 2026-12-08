import os
from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    database_url: str
    cors_origins: tuple[str, ...]
    ai_mode: str = "gemini"
    api_key: str = field(default="", repr=False)
    chat_model: str = "gemini-3.1-flash-lite"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    timeout: float = 30.0
    search_threshold: float = 0.2
    duplicate_threshold: float = 0.8

    def __post_init__(self):
        if self.ai_mode not in ("mock", "gemini"):
            raise ValueError("AI_MODE must be gemini or mock.")
        if self.chat_model not in {"gemini-3.1-flash-lite", "gemini-3.5-flash-lite"}:
            raise ValueError("GEMINI_MODEL must be a supported free-tier Gemini generation model.")
        if self.embedding_model not in {"gemini-embedding-001", "gemini-embedding-2"}:
            raise ValueError("GEMINI_EMBEDDING_MODEL must be a supported free-tier Gemini embedding model.")
        if not (0 < self.timeout <= 120 and 128 <= self.embedding_dimensions <= 3072):
            raise ValueError("Invalid Gemini timeout or embedding dimensions.")
        if not all(isfinite(v) and 0 <= v <= 1 for v in (self.search_threshold, self.duplicate_threshold)):
            raise ValueError("Similarity thresholds must be between zero and one.")

    @classmethod
    def load(cls) -> "Settings":
        values = {**dotenv_values(BACKEND_DIR / ".env"), **os.environ}
        origins = values.get("CORS_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173"
        if any(values.get(key, "gemini") != "gemini" for key in ("AI_PROVIDER", "EMBEDDING_PROVIDER")):
            raise ValueError("AI_PROVIDER and EMBEDDING_PROVIDER must be gemini. Use AI_MODE=mock for offline tests.")
        mode = values.get("AI_MODE") or "gemini"
        return cls(
            database_url=values.get("DATABASE_URL") or "sqlite:///./data/memorymesh.db",
            cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
            ai_mode="gemini" if mode == "hosted" else mode,
            api_key=values.get("GEMINI_API_KEY") or "",
            chat_model=values.get("GEMINI_MODEL") or "gemini-3.1-flash-lite",
            embedding_model=values.get("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-001",
            embedding_dimensions=int(values.get("EMBEDDING_DIMENSIONS") or 768),
            timeout=float(values.get("AI_TIMEOUT_SECONDS") or 30),
            search_threshold=float(values.get("SEARCH_SIMILARITY_THRESHOLD") or 0.2),
            duplicate_threshold=float(values.get("DUPLICATE_SIMILARITY_THRESHOLD") or 0.8),
        )
