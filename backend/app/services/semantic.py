import hashlib
import math
from datetime import datetime, time, UTC
from .normalization import context_key
from .temporal import visible

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..models import Memory
from ..models.ingestion import Embedding
from ..schemas.ingestion import Search
from ..schemas.records import MemoryRead
from .normalization import attribute_key, embedding_context_v1, embedding_value_v1, entity_key
from .providers import Embedder, check_vector, ProviderError
from .records import memory_query


def cosine(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        raise ValueError("Cosine requires vectors of the same nonzero dimension.")
    a, b = math.hypot(*left), math.hypot(*right)
    if not a or not b or not math.isfinite(a) or not math.isfinite(b):
        raise ValueError("Invalid vector norm.")
    return max(-1.0, min(1.0, math.fsum((x/a)*(y/b) for x, y in zip(left, right))))


def representation(subject, attribute, value, context) -> str:
    attr = attribute_key(attribute)
    return " ".join(filter(None, (entity_key(subject), attr.replace("_", " "),
                                  embedding_value_v1(attr, value), embedding_context_v1(context))))


def input_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generate(db: Session, provider: Embedder, texts: list[str]):
    keys = [input_hash(text) for text in texts]
    unique_inputs = dict(zip(keys, texts))
    rows = db.execute(select(Embedding.input_hash, Embedding.vector).where(
        Embedding.model == provider.identity, Embedding.dimensions == provider.dimensions,
        Embedding.input_hash.in_(unique_inputs)).group_by(Embedding.input_hash))
    cached = {key: check_vector(vector, provider.dimensions) for key, vector in rows}
    missing = [key for key in unique_inputs if key not in cached]
    if missing:
        vectors = provider.embed([unique_inputs[key] for key in missing])
        if len(vectors) != len(missing):
            raise ProviderError("Unexpected embedding batch size.")
        for key, vector in zip(missing, vectors):
            cached[key] = check_vector(vector, provider.dimensions)
    return [cached[key] for key in keys]


def store_vector(db, provider, memory_id, text, vector):
    db.execute(insert(Embedding).values(memory_id=memory_id, model=provider.identity, input_hash=input_hash(text),
               dimensions=provider.dimensions, vector=vector).on_conflict_do_nothing())


def vectors_for(db: Session, provider: Embedder, records: list[Memory]):
    cached = {}
    for offset in range(0, len(records), 64):
        batch = records[offset:offset+64]
        rows = db.scalars(select(Embedding).where(Embedding.model == provider.identity,
                          Embedding.dimensions == provider.dimensions,
                          Embedding.memory_id.in_([m.id for m in batch])))
        cached.update({row.memory_id: check_vector(row.vector, provider.dimensions) for row in rows})
        missing = [m for m in batch if m.id not in cached]
        if missing:
            texts = [representation(m.subject, m.attribute, m.value, m.context) for m in missing]
            for memory, text, vector in zip(missing, texts, generate(db, provider, texts)):
                store_vector(db, provider, memory.id, text, vector)
                cached[memory.id] = vector
    return cached


def search(db, provider, settings, request: Search):
    records = [m for m in db.scalars(memory_query())
               if (not request.subject or entity_key(m.subject) == entity_key(request.subject))
               and (not request.attribute or attribute_key(m.attribute) == attribute_key(request.attribute))
               and (not request.context or context_key(m.context) == context_key(request.context))
               and (not request.as_of or visible(m,datetime.combine(request.as_of,time.min,UTC),True))]
    if not records:
        return {"embedding_model": provider.identity, "dimensions": provider.dimensions, "results": []}
    vectors = vectors_for(db, provider, records)
    query_vector = generate(db, provider, [request.query])[0]
    threshold = settings.search_threshold if request.min_similarity is None else request.min_similarity
    ranked = [(cosine(query_vector, vectors[m.id]), m) for m in records]
    ranked.sort(key=lambda row: (-row[0], row[1].id))
    results = [{"memory": MemoryRead.model_validate(m), "similarity": score}
               for score, m in ranked[:request.limit] if score >= threshold]
    db.commit()
    return {"embedding_model": provider.identity, "dimensions": provider.dimensions, "results": results}
