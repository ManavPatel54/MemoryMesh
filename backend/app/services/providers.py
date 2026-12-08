"""Language and embedding interfaces."""

import math
from dataclasses import dataclass
from typing import Protocol

from ..config import Settings
from ..schemas.ingestion import Extraction


class ProviderError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


class Extractor(Protocol):
    model: str

    def equivalent(self, attribute: str, incoming: str, existing: str) -> bool: ...

    def extract(self, text: str) -> tuple[Extraction, list[str]]: ...


class Embedder(Protocol):
    identity: str
    dimensions: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass
class Providers:
    extraction: Extractor
    embeddings: Embedder


def check_vector(vector, dimensions: int):
    if (not isinstance(vector, list) or len(vector) != dimensions
            or any(type(n) not in (int, float) or not math.isfinite(n) for n in vector)
            or not 0 < math.hypot(*vector) < math.inf):
        raise ProviderError("Provider returned an incompatible or invalid embedding.")
    return vector


def make_providers(settings: Settings) -> Providers:
    from .gemini import GeminiProvider
    from .mock_ai import MockProvider

    provider = GeminiProvider(settings) if settings.ai_mode == "gemini" else MockProvider()
    return Providers(provider, provider)
