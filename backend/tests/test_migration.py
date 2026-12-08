from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.database import open_database
from app.main import create_app
from app.migrations import migrate


@pytest.fixture
def legacy_database(settings):
    engine = open_database(settings.database_url)
    entity, memory, source = (uuid4() for _ in range(3))
    with engine.begin() as conn:
        # Released Phase 1 column types and constraints, including the mandatory start.
        conn.exec_driver_sql("CREATE TABLE entities (name VARCHAR(200) NOT NULL UNIQUE, id CHAR(32) PRIMARY KEY, created_at DATETIME NOT NULL)")
        conn.exec_driver_sql("CREATE TABLE sources (title VARCHAR(200), kind VARCHAR(60), reference VARCHAR(500), id CHAR(32) PRIMARY KEY, created_at DATETIME)")
        conn.exec_driver_sql("""CREATE TABLE memories (entity_id CHAR(32) NOT NULL REFERENCES entities(id),
            attribute VARCHAR(120) NOT NULL, value TEXT NOT NULL, context TEXT, confidence FLOAT NOT NULL,
            valid_from DATETIME NOT NULL, valid_until DATETIME, updated_at DATETIME NOT NULL,
            status VARCHAR(10) NOT NULL, id CHAR(32) PRIMARY KEY, created_at DATETIME NOT NULL)""")
        conn.exec_driver_sql("CREATE TABLE memory_sources (memory_id CHAR(32) REFERENCES memories(id), source_id CHAR(32) REFERENCES sources(id), PRIMARY KEY(memory_id, source_id))")
        stamp = "2025-01-01 00:00:00"
        conn.exec_driver_sql("INSERT INTO entities VALUES ('Atlas',?,?)", (entity.hex, stamp))
        conn.exec_driver_sql("INSERT INTO sources VALUES ('Log','Note',NULL,?,?)", (source.hex, stamp))
        conn.exec_driver_sql("INSERT INTO memories VALUES (?,'location','South',NULL,0.9,?,NULL,?,'ACTIVE',?,?)",
                             (entity.hex, stamp, stamp, memory.hex, stamp))
        conn.exec_driver_sql("INSERT INTO memory_sources VALUES (?,?)", (memory.hex, source.hex))
    engine.dispose()
    return entity, memory, source


def test_populated_phase_one_database_upgrade(settings, legacy_database):
    entity, memory, source = legacy_database
    for _ in range(2):
        with TestClient(create_app(settings)) as client:
            item = client.get(f"/api/memories/{memory}").json()
            assert item["entity_id"] == str(entity) and item["source_ids"] == [str(source)]
            assert item["value"] == "South" and item["confidence"] == 0.9
            with client.app.state.engine.connect() as conn:
                assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
                assert conn.exec_driver_sql("PRAGMA user_version").scalar() == 5
                assert conn.exec_driver_sql("PRAGMA foreign_key_check").all() == []
                assert any(r[1] == "ix_memories_subject_attribute" for r in conn.exec_driver_sql("PRAGMA index_list(memories)"))


def test_failed_migration_restores_original_table(settings, legacy_database):
    engine = open_database(settings.database_url)
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql("INSERT INTO memory_sources VALUES (?,?)", (uuid4().hex, legacy_database[2].hex))
    with pytest.raises(ValueError, match="integrity check failed"):
        migrate(engine)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA user_version").scalar() == 0
        assert conn.exec_driver_sql("SELECT value FROM memories").scalar_one() == "South"
        assert next(r for r in conn.exec_driver_sql("PRAGMA table_info(memories)") if r[1] == "valid_from")[3] == 1
        assert not conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE name='memory_evidence'").first()
    engine.dispose()


def test_version_two_vectors_are_reusable_after_upgrade(settings, monkeypatch):
    payload = {"effective_from": "2025-01-01", "text": "Server A uses SQLite.", "source": {"kind": "Note", "title": "Inventory"}}
    with TestClient(create_app(settings)) as client:
        first = client.post("/api/ingest", json=payload).json()
        assert first["created_memories"]
        with client.app.state.engine.begin() as conn:
            conn.exec_driver_sql("DROP INDEX ix_embedding_input")
            conn.exec_driver_sql("ALTER TABLE memory_embeddings DROP COLUMN input_hash")
            conn.exec_driver_sql("PRAGMA user_version=2")
    with TestClient(create_app(settings)) as client:
        def unexpected_call(texts):
            pytest.fail("Existing compatible vectors should satisfy this request.")
        monkeypatch.setattr(client.app.state.providers.embeddings, "embed", unexpected_call)
        dated = client.post("/api/ingest", json={**payload, "effective_from": "2026-01-01"}).json()
        assert dated["created_memories"] and dated["created_memories"] != first["created_memories"]
        assert len(client.post("/api/memories/search", json={"query":"server a database sqlite"}).json()["results"]) == 2
        assert client.post("/api/ingest", json=payload).json() == {**first, "replayed": True}
