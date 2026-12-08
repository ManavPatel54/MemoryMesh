"""Render retrieved facts without changing their order, content or citations."""
from datetime import UTC, datetime


def readable_date(value):
    label = f"{value:%B} {value.day}, {value.year}"
    if isinstance(value, datetime) and any((value.hour, value.minute, value.second, value.microsecond)):
        label += f" at {value.time().isoformat()} UTC"
    return label


def format_answer(evidence, edges, day=None, history=False, now=None):
    if not evidence:
        return "There isn’t enough evidence in the stored memories to answer this question."
    now = now or datetime.now(UTC)
    rows = sorted(evidence, key=lambda f: (f["valid_from"] is None, f["valid_from"])) if history else evidence
    by_id = {f["id"]: f for f in rows}
    sentences = []
    uncertain = any(f["status"] == "DISPUTED" for f in rows)
    if uncertain:
        sentences.append("The records disagree, so the competing claims remain uncertain.")
    for f in rows:
        subject, value = f["subject"], f["value"]
        attr = f["attribute"].replace("_", " ")
        scope = f" in {f['context']}" if f["context"] else ""
        start, end = f["valid_from"], f["valid_until"]
        current = f["status"] == "ACTIVE" and (not start or start <= now) and (not end or now < end)
        old_values = list(dict.fromkeys(by_id[e["to_id"]]["value"] for e in edges
            if e["from_id"] == f["id"] and e["to_id"] in by_id and e["kind"] in {"SUPERSEDES","MODIFIES"}))
        if history and old_values and f["status"] in {"ACTIVE","SUPERSEDED"}:
            when = " on " + readable_date(start) if start else " (effective date unknown)"
            change = "is scheduled to change" if start and start > now else "changed"
            sentences.append(f"The {attr} for {subject}{scope} {change} from {' and '.join(old_values)} to {value}{when}.")
            if current and not uncertain:
                sentences.append(f"{value} is the currently active value.")
            continue
        if f["status"] in {"DISPUTED", "REJECTED"} or uncertain:
            label = {"DISPUTED":"A disputed claim","REJECTED":"A rejected claim"}.get(f["status"],"Another record")
            sentence = f"{label} lists {value} as the {attr} for {subject}{scope}"
        elif attr == "depends on":
            sentence = f"{subject} {'depends' if current and not day else 'depended'} on {value}{scope}"
        else:
            verb = "is" if current and not day else "was recorded as"
            sentence = f"The {attr} for {subject}{scope} {verb} {value}"
        if day:
            sentence += " as of " + readable_date(day)
        elif start:
            sentence += ", effective " + readable_date(start)
        if end:
            sentence += ". Its recorded validity ends on " + readable_date(end)
        sentences.append(sentence + ".")
        if not start:
            sentences.append("The start date is unknown.")
    return " ".join(sentences)
