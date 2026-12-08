"""Ground state changes before routing claims to the ordinary ingestion transaction."""
from datetime import datetime
import hashlib
import json
import logging
import re

from .normalization import attribute_key, context_key, words, value_meaning

logger = logging.getLogger(__name__)
ENV = r"production|prod|testing|staging|development|dev"
PRODUCT = r"([A-Za-z][A-Za-z0-9+#.-]*)\s+v?(\d+(?:\.\d+)*)"
ALIASES = {"job_title":"role", "job_role":"role", "position":"role", "employee_role":"role",
           "employee_position":"role", "job_position":"role",
           "office_closing_time":"closing_time", "closing_hour":"closing_time",
           "annual_leave_days":"leave_days", "leave_entitlement":"leave_days", "leave_policy":"leave_days"}
CHANGE = re.compile(r"\b(?:migrated|upgraded|downgraded|replaced|corrected|promoted|changed|switched|updated) from "
                    r"(?P<old>.+?) to (?P<new>.+?)(?: in (?P<scope>[^,]+?))?"
                    r"(?:,? (?:effective|as of|from) (?P<day>\d{4}-\d\d-\d\d|[A-Za-z]+ \d{1,2}, \d{4}))?\.?$", re.I)


def diagnostic(stage, **fields):
    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(json.dumps({"stage": stage, **fields}, default=str))


def digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


def property_key(attribute, value, context=None, evidence=""):
    key = attribute_key(attribute)
    scope = context_key(context)
    if scope and scope.startswith("at ") and ALIASES.get(key,key) == "role":
        scope = scope[3:]
    qualifier = re.match(rf"^({ENV})_(.+)$", key)
    if qualifier and (scope == context_key(qualifier[1]) or
                      (not scope and re.search(r"\bin "+qualifier[1]+r"\b", evidence,re.I))):
        scope, key = context_key(qualifier[1]), qualifier[2]
    # A language or runtime field can contain the full, versioned product.
    # Leave unversioned values, bare numbers and unrelated properties alone.
    runtime = re.fullmatch(r"(java|python)\s+v?\d+(?:\.\d+)*", value.strip(), re.I)
    if runtime:
        product = runtime[1].casefold()
        if key in {"language", "programming_language", "runtime", f"runtime_{product}_version"}:
            key = f"{product}_version"
    if key in {"software_version","runtime_version","version","language_version","database_version"}:
        typed = re.fullmatch(PRODUCT, value.strip(), re.I)
        if not typed:
            matches = {m[1].casefold(): m for m in re.finditer(PRODUCT,evidence)
                       if m[2] == value.strip() and m[1].lower() in {"python","java","postgresql","postgres"}}
            typed = next(iter(matches.values())) if len(matches)==1 else None
        if typed:
            product = typed[1].casefold()
            key = ("postgresql" if product == "postgres" else product) + "_version"
    if key == "position" and not re.search(r"\b(job|employee|promoted|promotion|title)\b", evidence, re.I):
        return key,scope
    # A leave policy may also describe approvals, carryover or eligibility.
    if key in {"leave_policy","leave_entitlement"} and not re.fullmatch(r"\d+(?:\s+days?)?",value.strip(),re.I):
        return key,scope
    return ALIASES.get(key,key), scope


def meaning(attr, value):
    typed = re.fullmatch(PRODUCT,value.strip(),re.I)
    if typed and property_key("software_version",value)[0] == attr:
        return typed[2]
    if attr == "leave_days":
        return re.sub(r"\s+days?$","",words(value))
    return value_meaning(attr,value)


def transition_parts(fact):
    evidence = fact.evidence.strip()
    if not re.match(re.escape(fact.subject)+r"(?:\b|'s)", evidence,re.I):
        return None
    if re.search(r"\b(not|never|might|may|could|would|should|if|plans?|planned|allegedly|or|and)\b|[?!;]",evidence,re.I):
        return None
    # Recast an active replacement into the same directional grammar.
    evidence = re.sub(r"\breplaced (?!from\b)(.+?) with ", r"replaced from \1 to ", evidence, count=1, flags=re.I)
    if fact.context and property_key(fact.attribute,fact.value,fact.context,fact.evidence)[0] == "role":
        employer = re.sub(r"^at\s+", "", fact.context.strip(), flags=re.I)
        evidence = re.sub(r"\s+at\s+("+re.escape(employer)+r")(?=[.,]|$)", r" in \1", evidence, flags=re.I)
    match = CHANGE.search(evidence)
    if not match:
        return None
    # Restrict the grammatical subject so a report about another entity cannot supersede this one.
    prefix = evidence[len(fact.subject):match.start()].strip().casefold()
    if not re.fullmatch(r"(?:(?:'s )?(?:office closing time|closing time|leave policy|role|position|job title|runtime|version) )?(?:(?:was|has|has been|officially|successfully) ?)*", prefix + (" " if prefix else "")):
        return None
    if match["day"] and fact.valid_from:
        for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"):
            try:
                day = datetime.strptime(match["day"],fmt).date()
                break
            except ValueError:
                continue
        else:
            return None
        if day != fact.valid_from.date():
            return None
    return match["old"],match["new"],context_key(match["scope"])


def prepare(pairs, warnings):
    prepared = []
    for original,fact in pairs:
        # Recover a dropped host prefix or hexadecimal ID from a direct statement.
        # Never infer an alias across passages or from a mention in another clause.
        identifier = r"(?:\s+(?=[a-f0-9]*\d)[a-f0-9]+)?"
        actor = re.match(r"((?:Server\s+)?" + re.escape(fact.subject) + identifier +
                         r")\s+(?=(?:uses|runs|works as|(?:was )?(?:officially )?"
                         r"(?:upgraded|migrated|updated|switched|downgraded|promoted) from)\b)",
                         fact.evidence, re.I)
        if actor and actor[1] != fact.subject and len(actor[1]) <= 200:
            fact = fact.model_copy(update={"subject": actor[1]})
        parts = transition_parts(fact)
        raw_key = attribute_key(fact.attribute)
        historical = raw_key.startswith(("previous_","prior_","former_","old_"))
        key,scope = property_key(raw_key, fact.value, fact.context, fact.evidence)
        diagnostic("extraction", attribute_hash=digest(raw_key), value_hash=digest(fact.value),
                   context_hash=digest(fact.context), operation=fact.operation, evidence_hash=digest(fact.evidence))
        if historical:
            warnings.append("Historical qualifier retained in extraction evidence only.")
            continue
        changes = {"attribute":key,"context":scope}
        if parts:
            old,new,stated_scope = parts
            if meaning(key,fact.value) == meaning(key,old) and meaning(key,old) != meaning(key,new):
                continue
            if (meaning(key,fact.value) == meaning(key,new)
                    and (not fact.previous_value or meaning(key,fact.previous_value) == meaning(key,old))
                    and (not stated_scope or not scope or scope == stated_scope)):
                changes.update(previous_value=old, context=scope or stated_scope,
                               operation="CORRECTION" if "corrected from" in fact.evidence.lower() else "UPDATE")
            else:
                changes.update(operation="UPDATE", previous_value=None)
        normalized = fact.model_copy(update=changes)
        if any(words(prev.subject) == words(normalized.subject) and prev.attribute == normalized.attribute
               and prev.context == normalized.context and prev.valid_from == normalized.valid_from
               and prev.valid_until == normalized.valid_until and prev.evidence == normalized.evidence
               and prev.operation == normalized.operation and prev.previous_value == normalized.previous_value
               and meaning(key,prev.value) == meaning(key,normalized.value)
               for _,prev in prepared):
            continue
        diagnostic("normalized", attribute_hash=digest(key), operation=normalized.operation,
                   previous_hash=digest(normalized.previous_value), start=normalized.valid_from)
        prepared.append((original,normalized))
    return prepared
