import hashlib
import json
import re
from datetime import UTC, datetime, time
from time import perf_counter

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from pydantic import ValidationError

from ..models import Conflict, Entity, Memory, MemoryStatus, Source
from ..models.ingestion import Evidence, Submission
from ..models.records import utc_now
from ..schemas.ingestion import Claim, Decision, Extraction, Ingest, Receipt
from ..schemas.records import SourceRead
from .normalization import attribute_key, context_key, entity_key, value_meaning, words
from .providers import Providers, ProviderError
from . import resolution, transitions
from .dependencies import link_new_dependencies
from .records import memory_query
from .semantic import cosine, generate, representation, vectors_for


class SourceNotFound(Exception):
    pass


def fingerprint(request: Ingest, identity: dict) -> str:
    data = {"text": request.text, "identity": identity, "reliability": request.reliability,
            "effective": request.effective_from.astimezone(UTC).isoformat() if request.effective_from else None}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def date_in_excerpt(value: datetime, excerpt: str) -> bool:
    tokens = re.findall(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?", excerpt)
    for token in tokens:
        try:
            observed = datetime.fromisoformat(token)
        except ValueError:
            continue
        if len(token) == 10:
            observed = observed.replace(tzinfo=UTC)
        if observed == value:
            return True
    if value.astimezone(UTC).time() == time.min:
        for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
            rendering = value.astimezone(UTC).strftime(fmt).replace(" 0", " ").lstrip("0")
            if rendering.casefold() in excerpt.casefold():
                return True
    return False


def prior_observation_extraction(db, source, request, settings, model):
    if source is None or settings.ai_mode != "gemini":
        return None
    other_start = (Submission.effective_from.is_(None) if request.effective_from is not None
                   else Submission.effective_from.is_not(None))
    receipts = db.scalars(select(Submission.result).where(
        Submission.source_id == source.id, Submission.original_text == request.text,
        Submission.reliability == request.reliability, Submission.mode == "gemini",
        Submission.extraction_model == model, other_start).limit(2)).all()
    if len(receipts) != 1 or not receipts[0].get("_provider_facts"):
        return None
    try:
        extraction = Extraction(facts=receipts[0]["_provider_facts"])
    except ValidationError:
        return None
    if all(f.operation == "ASSERT" and f.previous_value is None for f in extraction.facts):
        return extraction
    return None


def grounded_facts(request, extraction, warnings):
    warnings = list(warnings)
    accepted = []
    for index, claim in enumerate(extraction.facts, 1):
        excerpt = claim.evidence
        dates = [t for t in (claim.valid_from, claim.valid_until) if t]
        literals = [claim.subject, claim.value, *([claim.previous_value] if claim.previous_value else []), *([claim.context] if claim.context else [])]
        if (excerpt not in request.text or any(not re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", excerpt, re.I)
                                              for v in literals) or any(not date_in_excerpt(d, excerpt) for d in dates)):
            warnings.append(f"Fact {index} skipped: its fields could not be grounded in the supporting excerpt.")
            continue
        start = claim.valid_from or request.effective_from
        if start and claim.valid_until and start >= claim.valid_until:
            warnings.append(f"Fact {index} skipped: its effective interval is empty.")
            continue
        accepted.append((claim, claim.model_copy(update={"valid_from": start})))
    if not accepted:
        warnings.append("No supported factual claims were stored.")
    return transitions.prepare(accepted, warnings), warnings, [claim.model_dump(mode='json') for claim in extraction.facts]


def matching_source(db, request):
    if request.source_id:
        source = db.get(Source, request.source_id)
        if not source:
            raise SourceNotFound
        return source
    spec = request.source
    return db.scalar(select(Source).where(Source.title == spec.title, Source.kind == spec.kind,
                     Source.reference == spec.reference).order_by(Source.created_at, Source.id).limit(1))


def overlaps(memory: Memory, fact: Claim) -> bool:
    left, right = context_key(memory.context), context_key(fact.context)
    if left and right and left != right:
        return False
    return not ((memory.valid_until and fact.valid_from and memory.valid_until <= fact.valid_from)
                or (fact.valid_until and memory.valid_from and fact.valid_until <= memory.valid_from))


# These attributes can contain paraphrases. Typed identifiers and quantities stay on
# the deterministic path, even if their embeddings are extremely similar.
DESCRIPTIVE_ATTRIBUTES = {"description", "responsibility", "purpose", "work_arrangement"}


def compare(db, fact, candidates, providers, threshold, assessments):
    conflicts = []
    aliases = []
    descriptive = []
    attr = attribute_key(fact.attribute)
    for memory in candidates:
        if memory.status not in (MemoryStatus.ACTIVE, MemoryStatus.DISPUTED):
            continue
        same_scope = (context_key(memory.context) == context_key(fact.context)
                      and memory.valid_from == fact.valid_from and memory.valid_until == fact.valid_until)
        same_meaning = transitions.meaning(attr, memory.value) == transitions.meaning(attr, fact.value)
        if same_scope and same_meaning:
            if " ".join(memory.value.split()) == " ".join(fact.value.split()):
                return memory, "Exact match on normalized subject, attribute, value, context and validity.", []
            aliases.append(memory)
        if not same_meaning and overlaps(memory, fact):
            conflicts.append(memory)
            if (same_scope and attr in DESCRIPTIVE_ATTRIBUTES
                    and re.findall(r"\d+", fact.value) == re.findall(r"\d+", memory.value)):
                descriptive.append(memory)

    if aliases:
        # Attribute-specific equality is sufficient here, independently of the stored vectors.
        return aliases[0], f"Semantic match: equivalent {attr} values with identical context and validity.", []
    if descriptive:
        provider = providers.embeddings
        cached = vectors_for(db, provider, descriptive)
        vector = generate(db, provider, [representation(fact.subject, attr, fact.value, fact.context)])[0]
        best = max(descriptive, key=lambda m: cosine(vector, cached[m.id]))
        similarity = cosine(vector, cached[best.id])
        try:
            equivalent = False
            if similarity >= threshold:
                classifier = getattr(providers.extraction, "classify", None)
                if classifier:
                    result = classifier(attr, fact.value, best.value)
                    assessments[str(best.id)] = result.model_dump()
                    equivalent = result.meaning == "equivalent"
                else:
                    equivalent = providers.extraction.equivalent(attr, fact.value, best.value)
        except ProviderError:
            assessments[str(best.id)] = {"meaning": "uncertain", "explanation": "Semantic classification unavailable."}
            equivalent = False
        if equivalent:
            return best, (f"Semantic match ({similarity:.3f} cosine): the classifier confirmed "
                          "equivalent descriptive values at identical scope and validity."), []
    return None, "", conflicts


def candidates_for(db, providers, group, attr, fact, threshold):
    rows = list(db.scalars(memory_query().where(Memory.entity_id.in_([e.id for e in group]))
                           .order_by(Memory.created_at, Memory.id)))
    keys = {m.id: transitions.property_key(m.attribute, m.value, m.context)[0] for m in rows}
    exact = [m for m in rows if keys[m.id] == attr]
    for m in rows:
        transitions.diagnostic("attribute_match", memory=str(m.id), stored_key=transitions.digest(keys[m.id]),
                               incoming_key=transitions.digest(attr), matches=m in exact,
                               scope_matches=context_key(fact.context)==context_key(m.context),
                               interval_overlaps=overlaps(m,fact), previous_start=m.valid_from,
                               previous_end=m.valid_until, incoming_start=fact.valid_from)
    if exact or not fact.previous_value:
        return exact, []
    # Only ask about a different property name after independent evidence agrees.
    possible = [m for m in rows if m.status == MemoryStatus.ACTIVE and overlaps(m, fact)
                and not keys[m.id].startswith(("previous_", "former_", "old_", "prior_"))
                and not (keys[m.id].endswith("_version") and attr.endswith("_version"))
                and transitions.meaning(attr, m.value) == transitions.meaning(attr, fact.previous_value)]
    if not possible:
        return [], []
    classifier = providers.extraction
    embedder = providers.embeddings
    target = generate(db, embedder, [representation(fact.subject, attr, fact.previous_value, fact.context)])[0]
    vectors = vectors_for(db, embedder, possible)
    accepted, uncertain = [], []
    for m in possible:
        score = cosine(target, vectors[m.id])
        if score < threshold:
            continue
        try:
            equivalent = classifier.equivalent("property name for " + fact.subject, attr, keys[m.id])
        except ProviderError:
            equivalent = False
            uncertain.append(m)
        transitions.diagnostic("semantic_candidate", memory=str(m.id), similarity=score, equivalent=equivalent)
        if equivalent:
            accepted.append(m)
    return accepted, uncertain


def same_observation(db, candidates, fact, source, request):
    """A missing start can be refined only on one otherwise identical observation."""
    if fact.operation != "ASSERT" or fact.previous_value or len(candidates) != 1:
        return None
    old = candidates[0]
    if (old.status != MemoryStatus.ACTIVE or set(old.source_ids) != {source.id}
            or context_key(old.context) != context_key(fact.context)
            or old.valid_until != fact.valid_until
            or (old.valid_from is None) == (fact.valid_from is None)
            or transitions.meaning(fact.attribute, old.value) != transitions.meaning(fact.attribute, fact.value)):
        return None
    rows = db.execute(select(Submission.original_text, Evidence.claim).join(
        Evidence, Evidence.submission_id == Submission.id).where(Evidence.memory_id == old.id)).all()
    if rows and all(passage == request.text and claim["evidence"] == fact.evidence
                    and claim.get("operation", "ASSERT") == "ASSERT" for passage, claim in rows):
        return old
    return None


def confidence(db, memory_id):
    rows = db.execute(select(Submission.reliability, Source, Evidence.claim)
                      .select_from(Evidence).join(Submission, Submission.id == Evidence.submission_id)
                      .join(Source, Source.id == Submission.source_id).where(Evidence.memory_id == memory_id))
    # One vote per cited origin. Rewording the same observation cannot increase corroboration.
    origins = {}
    cited = set()
    for reliability, source, raw in rows:
        origin = ("reference", source.reference) if source.reference else ("source", source.id)
        if source.reference:
            cited.add(source.reference)
        quality = 1.0 if words(raw["attribute"]).replace("_", " ") in words(raw["evidence"]) else 0.75
        prior = origins.get(origin, (0, 0))
        origins[origin] = (max(prior[0], reliability), max(prior[1], quality))
    reliability = sum(item[0] for item in origins.values()) / len(origins)
    quality = sum(item[1] for item in origins.values()) / len(origins)
    bonus = min(0.15, 0.05 * max(0, len(cited) - 1))
    factors = {"base": 0.15, "source_reliability": round(0.40 * reliability, 4),
               "grounded_evidence": round(0.30 * quality, 4), "corroboration": round(bonus, 4)}
    return round(sum(factors.values()), 4), factors


def ingest(db: Session, settings, providers: Providers, request: Ingest) -> Receipt:
    started = perf_counter()
    submitted_at = utc_now()
    source = matching_source(db, request)
    # Existing IDs distinguish independent sources with identical display metadata.
    def key_for(source):
        identity = {"id": str(source.id)} if source else request.source.model_dump()
        return fingerprint(request, identity)

    def replay(key):
        prior = db.scalar(select(Submission).where(Submission.fingerprint == key))
        return Receipt.model_validate({**{k:v for k,v in prior.result.items() if k != "_provider_facts"}, "replayed": True}) if prior else None

    previous = replay(key_for(source))
    if previous:
        return previous
    model = providers.extraction.model
    saved = prior_observation_extraction(db, source, request, settings, model)
    db.rollback()  # Release the read transaction during provider I/O.
    extraction, provider_warnings = (saved, []) if saved is not None else providers.extraction.extract(request.text)
    embedder = providers.embeddings
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        source = matching_source(db, request)
        if not source:
            source = Source(**request.source.model_dump())
            db.add(source)
            db.flush()
        key = key_for(source)
        previous = replay(key)
        if previous:
            return previous
        # Another submission of this passage may have committed during extraction.
        if saved is None:
            saved = prior_observation_extraction(db, source, request, settings, model)
        facts, warnings, raw_facts = grounded_facts(
            request, saved or extraction, [] if saved is not None else provider_warnings)
        submission = Submission(fingerprint=key, original_text=request.text, source_id=source.id,
                                created_at=submitted_at, effective_from=request.effective_from,
                                mode=settings.ai_mode, extraction_model=providers.extraction.model,
                                reliability=request.reliability, result={})
        db.add(submission)
        db.flush()
        receipt = Receipt(submission_id=submission.id, provider_mode=settings.ai_mode,
                          extraction_model=submission.extraction_model, embedding_model=embedder.identity,
                          extracted_facts=[], created_memories=[], duplicate_memories=[],
                          potential_conflicts=[], warnings=warnings, processing_ms=0)
        entities = {}
        for entity in db.scalars(select(Entity).order_by(Entity.created_at, Entity.id)):
            entities.setdefault(entity_key(entity.name), []).append(entity)
        new_records = []
        for original, fact in facts:
            key = entity_key(fact.subject)
            if key not in entities:
                entity = Entity(name=fact.subject)
                db.add(entity)
                db.flush()
                entities[key] = [entity]
            group = entities[key]
            attr = attribute_key(fact.attribute)
            candidates, uncertain = candidates_for(db, providers, group, attr, fact, settings.duplicate_threshold)
            # Bound a late observation by an established end for that exact historical value.
            historical = [m for m in candidates if m.status == MemoryStatus.SUPERSEDED
                          and fact.valid_until is None and fact.valid_from and m.valid_from and m.valid_until
                          and m.valid_from <= fact.valid_from < m.valid_until
                          and context_key(m.context) == context_key(fact.context)
                          and transitions.meaning(attr, m.value) == transitions.meaning(attr, fact.value)]
            if historical:
                fact = fact.model_copy(update={"valid_until": min(m.valid_until for m in historical)})
            assessments = {}
            memory, reason, conflicts = compare(db, fact, candidates, providers, settings.duplicate_threshold, assessments)
            observation = None if memory or conflicts else same_observation(db,candidates,fact,source,request)
            metadata_change = {}
            if observation is not None:
                memory = observation
                if memory.valid_from is None:
                    memory.valid_from = fact.valid_from
                    metadata_change["valid_from"] = {"previous": None, "value": fact.valid_from.isoformat()}
                    reason = "Identical source observation supplied its previously unknown effective start."
                else:
                    reason = "Identical source observation already has a known effective start."
            eligible = [m for m in candidates if m.status in (MemoryStatus.ACTIVE, MemoryStatus.DISPUTED)]
            # A dated resubmission of the same source passage can leave an undated
            # observation beside the dated version. Preserve both records and receipts.
            predecessors = conflicts
            if len(conflicts) > 1 and fact.previous_value and fact.operation in {"UPDATE","CORRECTION"}:
                dated = [m for m in conflicts if m.valid_from is not None]
                if len(dated) == 1 and all(
                        m.status == MemoryStatus.ACTIVE and m.valid_until is None
                        and set(m.source_ids) == {source.id}
                        and context_key(m.context) == context_key(fact.context)
                        and transitions.meaning(attr,m.value) == transitions.meaning(attr,fact.previous_value)
                        for m in conflicts):
                    evidence_sets = []
                    for m in conflicts:
                        passages = db.scalars(select(Submission.original_text).join(
                            Evidence, Evidence.submission_id == Submission.id).where(Evidence.memory_id == m.id))
                        evidence_sets.append(set(passages))
                    if all(parts == evidence_sets[0] and len(parts)==1 for parts in evidence_sets):
                        predecessors = dated
            trace = {}
            action, related, rationale = resolution.decide(fact, attr, eligible, predecessors, memory, source, request.reliability, trace)
            if observation is not None:
                trace["rule"] = "phase3.same_observation"
                rationale = reason
            if predecessors is not conflicts:
                related = conflicts
                trace.setdefault("checks", {})["identical_predecessor_evidence"] = True
            if uncertain and not memory:
                conflicts = list(dict.fromkeys(conflicts + uncertain))
                action, related, rationale = "DISPUTED", conflicts, "Candidate property equivalence requires review."
            if action in {"REPLACE", "MODIFY"}:
                linked = db.scalars(select(Conflict).where(Conflict.existing_memory_id.in_([m.id for m in related])))
                if any(not resolution.manual_event(db, row) for row in linked):
                    trace.setdefault("checks", {})["no_open_dispute"] = False
                    action, rationale = "DISPUTED", "An earlier dispute about this version remains open."
            transitions.diagnostic("resolution", action=action, eligible=[str(m.id) for m in eligible],
                                   overlaps=[str(m.id) for m in conflicts], effective_from=fact.valid_from,
                                   matched_attribute=transitions.digest(attr), selected=[str(m.id) for m in related])
            before = {str(m.id): m.status.value for m in related}
            if action != "DISPUTED":
                conflicts = []
            previous_confidence = memory.confidence if memory else None
            if memory:
                outcome = "duplicate"
                if source.id not in memory.source_ids:
                    memory.sources.append(source)
                if memory.id not in receipt.duplicate_memories:
                    receipt.duplicate_memories.append(memory.id)
            else:
                outcome = "potential_conflict" if conflicts else "created"
                reason = ("Different values with potentially overlapping context and validity."
                          if conflicts else "No equivalent assertion or overlapping different value found.")
                memory = Memory(entity_id=group[0].id, attribute=attr, value=fact.value, context=fact.context,
                                valid_from=fact.valid_from, valid_until=fact.valid_until, confidence=0,
                                status=MemoryStatus.DISPUTED if conflicts else MemoryStatus.ACTIVE, sources=[source])
                db.add(memory)
                db.flush()
                new_records.append(memory)
                receipt.created_memories.append(memory.id)
                conflict_rows = []
                for existing in conflicts:
                    conflict = Conflict(existing_memory_id=existing.id, incoming_memory_id=memory.id, reason=rationale)
                    db.add(conflict)
                    db.flush()
                    receipt.potential_conflicts.append(conflict.id)
                    conflict_rows.append(conflict)
            db.add(Evidence(memory_id=memory.id, submission_id=submission.id, claim=original.model_dump(mode="json")))
            memory.confidence, factors = confidence(db, memory.id)
            changes = resolution.apply(db, action, memory, related, fact)
            if historical and action in {"CREATE", "COEXIST"}:
                memory.status = MemoryStatus.SUPERSEDED
                resolution.relation(db, memory, historical[0], "SUPPORTS")
            details = {"policy": trace.get("rule","phase3." + action.lower()), "checks": trace.get("checks",{}),
                       "operation": fact.operation, "manual": False, "reason": rationale,
                       "existing_ids": list(before), "previous": before,
                       "resulting": {str(m.id): m.status.value for m in [*related, memory]},
                       "source_id": str(source.id), "submission_id": str(submission.id),
                       "confidence_factors": factors, "effective_from": fact.model_dump(mode="json")["valid_from"],
                       "semantic_assessments": assessments, "incoming_reliability": request.reliability,
                       "existing_confidence": {str(m.id): m.confidence for m in related},
                       "changed_fields": changes or metadata_change}
            for conflict_row in (conflict_rows if conflicts else [None]):
                db.add(resolution.DecisionEvent(memory_id=memory.id, conflict_id=conflict_row.id if conflict_row else None,
                                                action=action, details=details))
            receipt.extracted_facts.append(Decision(**fact.model_dump(), resolution_action=action,
                policy=details["policy"], checks=details["checks"], source_reliability=request.reliability,
                affected_ids=list(dict.fromkeys([m.id for m in related] + [memory.id])), memory_id=memory.id,
                source_id=source.id, outcome=outcome, explanation=reason if action == 'MERGE_DUPLICATE' else rationale, confidence=memory.confidence,
                previous_confidence=previous_confidence, confidence_factors=factors))
        vectors_for(db, embedder, new_records)
        db.flush()
        link_new_dependencies(db, new_records)
        receipt.processing_ms = round((perf_counter() - started)*1000, 2)
        submission.result = receipt.model_dump(mode="json")
        submission.result = {**submission.result, '_provider_facts': raw_facts}
    return receipt


def history(db, limit):
    rows = db.execute(select(Submission, Source).join(Source, Source.id == Submission.source_id)
                      .order_by(Submission.created_at.desc(), Submission.id).limit(limit))
    return [{"submission_id": s.id, "submitted_at": s.created_at, "source_title": source.title,
             "provider_mode": s.mode, "facts": len(s.result["extracted_facts"]),
             "conflicts": len(s.result["potential_conflicts"]), "warnings": s.result["warnings"]}
            for s, source in rows]


def provenance(db, memory):
    rows = db.execute(select(Evidence, Submission).join(Submission, Evidence.submission_id == Submission.id)
                      .where(Evidence.memory_id == memory.id).order_by(Submission.created_at, Evidence.id))
    return {"sources": [SourceRead.model_validate(s) for s in memory.sources], "evidence": [
        {"submission_id": s.id, "source_id": s.source_id, "submitted_at": s.created_at,
         "excerpt": e.claim["evidence"], "reliability": s.reliability} for e, s in rows]}
