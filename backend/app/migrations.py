"""Transactional SQLite upgrade from the released, unversioned Phase 1 schema."""

from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateTable

from .services.resolution import DecisionEvent
from .database import Base
from .models import Memory
from .models.chat import Conversation, Message
from .models import ingestion  # Register additive Phase 2 tables.
from .services.semantic import input_hash, representation


def index_existing_embeddings(conn):
    # Version 2 stored the exact structured-v1 input fields on each linked memory.
    conn.exec_driver_sql("ALTER TABLE memory_embeddings ADD COLUMN input_hash VARCHAR(64)")
    records = conn.exec_driver_sql("""
        SELECT m.id, e.name, m.attribute, m.value, m.context
        FROM memories m JOIN entities e ON e.id = m.entity_id
        WHERE EXISTS (SELECT 1 FROM memory_embeddings v WHERE v.memory_id = m.id
                      AND v.model LIKE '%:structured-v1')
    """)
    for batch in records.partitions(128):
        updates = [(input_hash(representation(*fields)), memory_id) for memory_id, *fields in batch]
        conn.exec_driver_sql("UPDATE memory_embeddings SET input_hash=? WHERE memory_id=? "
                             "AND model LIKE '%:structured-v1'", updates)
    conn.exec_driver_sql("CREATE INDEX ix_embedding_input ON memory_embeddings(model, dimensions, input_hash)")


def migrate(engine: Engine) -> None:
    with engine.connect() as conn:
        # SQLite requires changing FK enforcement outside a transaction for a table rebuild.
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            version = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
            if version > 5:
                raise ValueError("This database requires a newer MemoryMesh version.")
            if version < 2:
                if inspect(conn).has_table("memories"):
                    table = Memory.__table__
                    existing = {c["name"] for c in inspect(conn).get_columns("memories")}
                    if existing != set(table.columns.keys()):
                        raise ValueError("Unrecognized memories schema. Migration rolled back.")
                    model_indexes = {index.name for index in table.indexes}
                    extra_ddl = [sql for name, sql in conn.exec_driver_sql(
                        "SELECT name, sql FROM sqlite_master WHERE tbl_name='memories' "
                        "AND type IN ('index', 'trigger') AND sql IS NOT NULL"
                    ) if name not in model_indexes]
                    ddl = str(CreateTable(table).compile(conn)).replace(
                        "CREATE TABLE memories (", "CREATE TABLE memories_phase2 (", 1
                    )
                    conn.exec_driver_sql(ddl)
                    columns = ", ".join(table.columns.keys())
                    conn.exec_driver_sql(f"INSERT INTO memories_phase2 ({columns}) SELECT {columns} FROM memories")
                    conn.exec_driver_sql("DROP TABLE memories")
                    conn.exec_driver_sql("ALTER TABLE memories_phase2 RENAME TO memories")
                    for index in table.indexes:
                        index.create(conn)
                    for statement in extra_ddl:
                        conn.exec_driver_sql(statement)
                Base.metadata.create_all(conn)
                if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
                    raise ValueError("Foreign-key integrity check failed. Migration rolled back.")
            if version == 2:
                index_existing_embeddings(conn)
            if version < 4:
                DecisionEvent.__table__.create(conn, checkfirst=True)
                for operation in ("UPDATE", "DELETE"):
                    conn.exec_driver_sql(f"CREATE TRIGGER IF NOT EXISTS decision_no_{operation} BEFORE {operation} "
                                         "ON decision_events BEGIN SELECT RAISE(ABORT, 'immutable decision'); END")
                conn.exec_driver_sql("PRAGMA user_version=4")
                if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
                    raise ValueError("Foreign-key integrity check failed. Migration rolled back.")
            if version < 5:
                Conversation.__table__.create(conn, checkfirst=True)
                Message.__table__.create(conn, checkfirst=True)
                conn.exec_driver_sql("PRAGMA user_version=5")
            conn.commit()
        finally:
            conn.rollback()
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
