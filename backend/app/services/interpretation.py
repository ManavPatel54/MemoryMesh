"""Interpret English calendar expressions and resolve names against the local register."""
import calendar
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from .answer_format import readable_date
from .normalization import attribute_key, context_key, entity_key
from .temporal import visible


class Clarify(ValueError):
    pass


MONTHS = {name.lower(): i for names in (calendar.month_name, calendar.month_abbr)
          for i, name in enumerate(names) if i}
MONTH = "|".join(sorted(MONTHS,key=len,reverse=True))
CALENDAR = re.compile(rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}|(?:{MONTH})\s+(?:\d{{1,2}},?\s+)?\d{{4}}|last month|(?:19|20)\d{{2}})\b",re.I)
UNCLEAR = "Which date or period should I look up? You can give a day, a month and year, or a year."


@dataclass
class Period:
    label: str = ""
    point: date | None = None
    start: date | None = None
    end: date | None = None

    def includes(self, memory, now, history):
        if self.start or self.end:
            return (memory.status != "REJECTED" and memory.valid_from is not None
                    and (memory.status != "SUPERSEDED" or memory.valid_until is not None)
                    and (not self.end or memory.valid_from < datetime.combine(self.end,time.min,UTC))
                    and (not self.start or not memory.valid_until or memory.valid_until > datetime.combine(self.start,time.min,UTC)))
        instant = datetime.combine(self.point,time.min,UTC) if self.point else now
        return visible(memory,instant,bool(self.point),history)


def month_after(start):
    return date(start.year + (start.month == 12), start.month % 12 + 1, 1)


def parse_period(question, explicit, today, history):
    if explicit:
        return Period(readable_date(explicit),point=explicit)
    matches=list(CALENDAR.finditer(question))
    if not matches:
        if re.search(rf"\b({MONTH}|previously|formerly|before|after|during|earlier|ago|recently|last|yesterday|tomorrow|next|since|until|spring|summer|autumn|winter|quarter|as of|back then|past|prior|\d{{1,2}}/\d{{1,2}})\b",question) or (
                not history and re.search(r"\b(was|were|did)\b",question)):
            raise Clarify(UNCLEAR)
        return Period()
    if len(matches)!=1:
        raise Clarify(UNCLEAR)
    match=matches[0]
    if question[match.end():].startswith(("-", "/")):
        raise Clarify(UNCLEAR)
    remainder=question[:match.start()]+" "+question[match.end():]
    if re.search(rf"\b({MONTH}|spring|summer|autumn|winter|fall|quarter|early|late|mid|around|between|since|until|through|ago|yesterday|last)\b",remainder) or re.search(r"\d/\d",remainder):
        raise Clarify(UNCLEAR)
    raw=match[0].lower()
    exact=False
    try:
        if raw=="last month":
            end=today.replace(day=1)
            start=(end-timedelta(days=1)).replace(day=1)
        elif "-" in raw:
            start=date.fromisoformat(raw)
            exact=True
        elif raw.isdigit():
            start,end=date(int(raw),1,1),date(int(raw)+1,1,1)
        else:
            pieces=raw.replace(",","").split()
            exact=len(pieces)==3
            start=date(int(pieces[-1]),MONTHS[pieces[0]],int(pieces[1]) if exact else 1)
            if not exact:
                end=month_after(start)
        if exact:
            end=start+timedelta(days=1)
    except (ValueError,OverflowError):
        raise Clarify(UNCLEAR) from None
    label=readable_date(start) if exact else (raw if raw.isdigit() else start.strftime("%B %Y"))
    prefix=question[:match.start()].strip()
    if re.search(r"\bbefore$",prefix):
        return Period("Before "+label,end=start)
    if re.search(r"\bafter$",prefix):
        return Period("After "+label,start=end)
    return Period(label,point=start) if exact else Period(label,start=start,end=end)


def mentioned(term, question):
    return bool(term and re.search(r"(?<!\w)"+re.escape(term.lower())+r"(?!\w)",question))


def interpret(request, rows, now):
    q=request.question.lower()
    patterns=[("Comparison",r"compare|versus|\bvs\b|difference between"),
              ("Change history",r"\bhistory|timeline|chang(?:e|ed|es)\b|upgrades|over time"),
              ("Dependency",r"\bdepend"),("Contradiction",r"contradict|disput|conflict|disagree"),
              ("Provenance",r"evidence|source|provenance|supporting passage")]
    intent=next((name for name,pattern in patterns if re.search(pattern,q)),"Current")
    names={m.subject for m in rows if mentioned(m.subject,q)}
    names={n for n in names if not any(n!=other and mentioned(n,other.lower()) for other in names)}
    subjects={entity_key(request.subject)} if request.subject else {entity_key(n) for n in names}
    attrs={attribute_key(m.attribute) for m in rows if mentioned(m.attribute.replace("_"," "),q)
           or mentioned(m.attribute.removesuffix("_version").replace("_"," "),q)}
    if request.attribute:
        attrs={attribute_key(request.attribute)}
    if intent=="Dependency":
        attrs={"depends_on"}
    contexts={context_key(m.context) for m in rows if m.context and mentioned(m.context,q)}
    contexts.update(context_key(s) for s in re.findall(r"\b(production|prod|testing|staging|development|dev)\b",q))
    if request.context:
        contexts={context_key(request.context)}
    # A named but unknown actor must not turn into a register-wide attribute search.
    actor=re.search(r"\b(?:does|did|is)\s+(.+?)\s+(?:use|run|using|running|depend)\b",q)
    if not request.subject and actor and not any(mentioned(n,actor[1]) for n in names):
        subjects={entity_key(actor[1])}
    elif not subjects and attrs:
        owner=re.search(r"(?<!as )\b(?:for|of)\s+(.+?)(?=\s+(?:in|on|during|before|after|currently)\b|[?.!]|$)",q)
        if owner and not CALENDAR.search(owner[1]) and not mentioned(owner[1], " ".join(contexts)):
            subjects={entity_key(owner[1])}
    period=parse_period(q,request.as_of,now.date(),intent=="Change history")
    if period.label and intent=="Current":
        intent="Historical"
    return subjects,attrs,contexts,period,intent
