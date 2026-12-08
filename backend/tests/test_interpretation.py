from datetime import date
import pytest

from app.services.interpretation import parse_period
from .test_questions import ask, ingest


@pytest.mark.parametrize("text,start,end",[
    ("in february 2026",date(2026,2,1),date(2026,3,1)),
    ("during 2025",date(2025,1,1),date(2026,1,1)),
    ("last month",date(2025,12,1),date(2026,1,1)),
    ("before march 2026",None,date(2026,3,1)),
    ("after march 1, 2026",date(2026,3,2),None),
])
def test_calendar_intervals(text,start,end):
    period=parse_period(text,None,date(2026,1,20),False)
    assert (period.start,period.end)==(start,end)


def test_question_without_filters(client):
    a=ingest(client,"Server Finch uses Python 3.10 in production.","2026-01-01")
    b=ingest(client,"Server Finch upgraded from Python 3.10 to Python 3.11 in production.","2026-02-15")
    c=ingest(client,"Server Finch upgraded from Python 3.11 to Python 3.12 in production.","2026-03-01")
    dev=ingest(client,"Server Finch uses Python 3.9 in development.","2026-01-01")
    def lookup(q):
        return ask(client,q)["memory_ids"]
    assert lookup("What Python version did Server Finch use in production in February 2026?")==[a,b]
    assert lookup("What Python version did Server Finch use in production on February 15, 2026?")==[b]
    assert lookup("Which Python version does Server Finch currently use in production?")==[c]
    assert lookup("Which Python version does Server Finch use in development?")==[dev]
    assert lookup("How has Python changed over time for Server Finch in production?")==[a,b,c]
    assert not lookup("What Python version did Server Missing use in February 2026?")
    assert ask(client,"What did Server Finch use previously?")["interpretation"]["Query type"]=="Clarification needed"
    assert ask(client,"Python in February 2026",subject="Server Finch",context="production",as_of="2026-03-01")["memory_ids"]==[c]


def test_ambiguous_attribute_quota(client,monkeypatch):
    from dataclasses import replace
    from app.services.providers import ProviderError
    ingest(client,"Juniper uses SQLite.","2025-01-01")
    state=client.app.state
    monkeypatch.setattr(state,"settings",replace(state.settings,ai_mode="gemini"))
    def fail(*args):
        raise ProviderError("Quota exhausted",429)
    monkeypatch.setattr(state.providers.extraction,"_structured",fail,raising=False)
    response=ask(client,"Which datastore powers Juniper?")
    assert response["provider_status"]=="interpretation_error_429" and not response["evidence"]

def test_additional_intents(client):
    a=ingest(client,"Cedar uses SQLite.","2025-01-01")
    b=ingest(client,"Cedar uses MySQL.","2025-01-01")
    ingest(client,"Finch uses SQLite.","2025-01-01")
    result=ask(client,"Explain the database contradiction for Cedar")
    assert result["warnings"] and set(result["memory_ids"])=={a,b}
    assert ask(client,"Which sources support the database for Cedar?")["interpretation"]["Query type"]=="Provenance"
    assert ask(client,"Compare the database for Cedar and Finch")["interpretation"]["Subject"]=="Cedar, Finch"
    assert not ask(client,"Which database for Unknown Host?")["evidence"]
