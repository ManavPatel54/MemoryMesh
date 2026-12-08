from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import open_database
from app.migrations import migrate
from app.models import Memory
from app.routers.resolutions import Review, resolve
from app.schemas.ingestion import Ingest
from app.services.ingestion import ingest
from app.services.providers import ProviderError, make_providers
from app.services.resolution import DecisionEvent


@pytest.fixture
def ledger(settings):
    engine = open_database(settings.database_url)
    migrate(engine)
    providers = make_providers(settings)
    def submit(passage, source="Deployment log"):
        with Session(engine) as db:
            return ingest(db, settings, providers, Ingest(text=passage,
                source={"title":source,"kind":"log"}, reliability=.95))
    yield engine, submit, providers
    engine.dispose()


def test_concurrent_ingestion_and_review(ledger):
    engine, submit, _ = ledger
    with ThreadPoolExecutor(2) as pool:
        copies = list(pool.map(submit, ["Server A uses SQLite."] * 2))
    assert sum(r.replayed for r in copies) == 1
    extra = submit("Server A uses SQLite.", "Independent record")
    assert extra.extracted_facts[0].resolution_action == "MERGE_DUPLICATE"
    c, = submit("Server A uses MySQL.").potential_conflicts
    def review(_):
        with Session(engine) as db:
            return resolve(c, Review(action="COEXIST", rationale="Reviewed distinct installations."), db)
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(review, range(2))
    assert first == second
    with Session(engine) as db:
        assert len(list(db.scalars(select(DecisionEvent)))) == 4
        with pytest.raises(IntegrityError):
            db.execute(text("DELETE FROM decision_events"))


def test_rollback_and_classifier_quota(ledger, monkeypatch):
    engine, submit, provider = ledger
    monkeypatch.setattr(provider.embeddings, "embed", lambda xs: [[1.0]*128 for x in xs])
    submit("Atlas's purpose is tracking changes.")
    def exhausted(*args):
        raise ProviderError("Quota exhausted",429)
    monkeypatch.setattr(provider.extraction, "equivalent", exhausted)
    assert submit("Atlas's purpose is documenting changes.").potential_conflicts
    monkeypatch.setattr(provider.embeddings, "embed", exhausted)
    with pytest.raises(ProviderError):
        submit("Server B uses SQLite.")
    with Session(engine) as db:
        assert len(list(db.scalars(select(Memory)))) == 2
        assert len(list(db.scalars(select(DecisionEvent)))) == 2


def test_populated_schema_three_upgrade(ledger):
    engine, submit, _ = ledger
    receipt = submit("Server A uses SQLite.")
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE decision_events")
        conn.exec_driver_sql("PRAGMA user_version=3")
    migrate(engine)
    assert submit("Server A uses SQLite.").submission_id == receipt.submission_id
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert conn.exec_driver_sql("PRAGMA user_version").scalar() == 5
