"""Phase 3 policy. Decisions execute inside the caller's SQLite write transaction."""
import json
import re

from sqlalchemy import JSON, ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column
from uuid import UUID

from ..database import Base
from ..models.records import Conflict, MemoryRelationship, MemoryStatus, Record
from . import transitions
from .normalization import context_key


class DecisionEvent(Record, Base):
    __tablename__ = "decision_events"
    memory_id: Mapped[UUID] = mapped_column(ForeignKey("memories.id"), index=True)
    conflict_id: Mapped[UUID | None] = mapped_column(ForeignKey("conflicts.id"), index=True)
    action: Mapped[str] = mapped_column(String(30))
    details: Mapped[dict] = mapped_column(JSON)


def relation(db, incoming, existing, kind):
    edge = MemoryRelationship(from_memory_id=incoming.id, to_memory_id=existing.id, kind=kind)
    db.add(edge)


def manual_event(db, conflict):
    return db.scalar(select(DecisionEvent).where(DecisionEvent.conflict_id == conflict.id,
        DecisionEvent.action != "DISPUTED"))


def objects(value):
    try:
        result = json.loads(value)
    except ValueError:
        return {}
    return result if isinstance(result, dict) else {}


def merge_fields(original, patch):
    merged = original.copy()
    changes = {}
    for key, value in patch.items():
        old = original.get(key)
        if isinstance(old, dict) and isinstance(value, dict):
            merged[key], nested = merge_fields(old, value)
            if nested:
                changes[key] = nested
        elif key not in original or old != value:
            merged[key] = value
            changes[key] = {"previous": old, "value": value, "added": key not in original}
    return merged, changes


def decide(fact, attr, candidates, conflicts, duplicate, source, reliability, trace):
    if attr in {"tcp_port", "udp_port"} and re.fullmatch(r"-?\d+", fact.value) and not 0 <= int(fact.value) <= 65535:
        return "REJECT", [], "Port numbers must be integers between 0 and 65535."
    if duplicate:
        return "MERGE_DUPLICATE", [duplicate], "Equivalent assertion with the same context and validity."
    if not candidates:
        return "CREATE", [], "First assertion for this entity and attribute."
    if not conflicts or attr in {"tag", "skill", "language_spoken"}:
        return "COEXIST", candidates, "Compatible validity, context, values or multivalued attribute."
    if len(conflicts) == 1:
        old = conflicts[0]
        trusted = reliability >= 0.8 and source.id in old.source_ids
        scoped = bool(context_key(fact.context)) and context_key(fact.context) == context_key(old.context)
        later = old.valid_from and fact.valid_from and old.valid_from < fact.valid_from
        verb = "was patched to" if attr == "configuration" else "(?:migrated to|updated to|upgraded to)"
        subject = re.escape(fact.subject)
        target = re.escape(fact.value)
        template = (rf"{subject}'s configuration {verb} {target}" if attr == "configuration" else
                    rf"{subject} {verb} (?:Python )?{target}")
        explicit = re.match(template + r"(?=\s|[.]?$)", fact.evidence, re.I)
        parts = transitions.transition_parts(fact)
        if fact.operation in {"UPDATE","CORRECTION"} and (parts or fact.previous_value or not explicit):
            named_previous = (parts and fact.previous_value and
                              transitions.meaning(attr, parts[0]) == transitions.meaning(attr, old.value) and
                              transitions.meaning(attr, parts[1]) == transitions.meaning(attr, fact.value) and
                              transitions.meaning(attr, fact.previous_value) == transitions.meaning(attr, old.value))
            intrinsic = attr in {"role","closing_time","leave_days"} and not fact.context and not old.context
            checks = {
                "previous_and_target_match": bool(named_previous),
                "compatible_context": bool(scoped or intrinsic),
                "predecessor_start_known": old.valid_from is not None,
                "incoming_start_known": fact.valid_from is not None,
                "later_effective_start": bool(later),
                "active_predecessor": old.status == MemoryStatus.ACTIVE,
                "open_intervals": not old.valid_until and not fact.valid_until,
                "same_source": source.id in old.source_ids,
                "source_reliability_at_least_0.5": reliability >= 0.5,
                "single_valued_property": attr.endswith("_version") or attr in {"database","role","closing_time","leave_days"},
            }
            trace.update(rule="phase3.explicit_transition", checks=checks)
            if all(checks.values()):
                return "REPLACE", [old], "Dated, same-source transition confirms predecessor, target and scope."
            failed = ", ".join(key.replace("_"," ") for key,passed in checks.items() if not passed)
            return "DISPUTED", conflicts, "Transition checks failed: " + failed + "."
        if (old.status == MemoryStatus.ACTIVE and scoped and later and trusted and explicit
                and old.valid_until is None and fact.valid_until is None):
            if attr == "configuration" and objects(old.value) and objects(fact.value):
                return "MODIFY", [old], "Dated configuration patch from the same reliable source."
            if attr in {"database", "python_version"}:
                return "REPLACE", [old], "Dated migration for the same context from the same reliable source."
    trace["checks"] = {"unique_conflicting_candidate": len(conflicts)==1, "validated_transition": False}
    return "DISPUTED", conflicts, "Overlapping claims lack sufficient evidence for automatic resolution."


def apply(db, action, incoming, related, fact):
    changes = {}
    if action in {"REPLACE", "MODIFY"}:
        old = related[0]
        for predecessor in related:
            predecessor.valid_until = fact.valid_from
            predecessor.status = MemoryStatus.SUPERSEDED
        if action == "MODIFY":
            original, patch = objects(old.value), objects(fact.value)
            merged, changes = merge_fields(original, patch)
            incoming.value = json.dumps(merged, sort_keys=True)
    if action == "REJECT":
        incoming.status = MemoryStatus.REJECTED
    elif action == "DISPUTED":
        incoming.status = MemoryStatus.DISPUTED
    elif action != "MERGE_DUPLICATE":
        incoming.status = MemoryStatus.ACTIVE
    kind = {"REPLACE": "SUPERSEDES", "MODIFY": "MODIFIES", "COEXIST": "COEXISTS_WITH",
            "DISPUTED": "CONTRADICTS"}.get(action)
    if kind:
        for old in related:
            relation(db, incoming, old, kind)
    return changes
