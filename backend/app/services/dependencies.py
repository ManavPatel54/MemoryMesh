"""Link a directly evidenced dependency when its target fact is unambiguous."""
import re

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from ..models.ingestion import Evidence
from ..models.records import Memory, MemoryRelationship
from .normalization import context_key, entity_key
from .records import memory_query


def supported(db, source, target):
    if (source.id == target.id or source.attribute != "depends_on"
            or entity_key(source.value) != entity_key(target.subject)
            or source.context and target.context and context_key(source.context) != context_key(target.context)):
        return False
    pattern = re.escape(source.subject) + " depends on " + re.escape(target.subject) + r"\.?"
    claims = db.scalars(select(Evidence.claim).where(Evidence.memory_id == source.id))
    return any(re.fullmatch(pattern, claim["evidence"].strip(), re.I) for claim in claims)


def link(db, source, target):
    db.execute(insert(MemoryRelationship).values(from_memory_id=source.id, to_memory_id=target.id,
               kind="DEPENDS_ON").on_conflict_do_nothing())


def link_new_dependencies(db, records):
    if not records:
        return
    new_ids = {m.id for m in records}
    changed_subjects = {entity_key(m.subject) for m in records}
    dependencies = db.scalars(memory_query().where(Memory.status=="ACTIVE", Memory.attribute=="depends_on"))
    candidates = [m for m in dependencies if m.id in new_ids or entity_key(m.value) in changed_subjects]
    if not candidates:
        return
    active = list(db.scalars(memory_query().where(Memory.status=="ACTIVE")))
    for source in candidates:
        targets = [m for m in active if entity_key(m.subject)==entity_key(source.value)
                   and (not source.context or not m.context or context_key(source.context)==context_key(m.context))]
        if len(targets)==1 and (source.id in new_ids or targets[0].id in new_ids) and supported(db,source,targets[0]):
            link(db,source,targets[0])
