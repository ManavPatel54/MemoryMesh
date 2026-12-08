from datetime import UTC, date, datetime
from copy import deepcopy

from app.services.answer_format import format_answer


def fact(id, value, status, start, end=None):
    return dict(id=id, subject="Cedar", attribute="database_engine", context="production",
                value=value, status=status, valid_from=start, valid_until=end)


jan = datetime(2025,1,1,tzinfo=UTC)
mar = datetime(2025,3,1,tzinfo=UTC)
old = fact("old","SQLite","SUPERSEDED",jan,mar)
new = fact("new","MySQL","ACTIVE",mar)


def test_history_uses_evidenced_transition_without_mutating_facts():
    evidence = [new.copy(), old.copy()]
    snapshot = deepcopy(evidence)
    edges = [dict(kind="SUPERSEDES",from_id="new",to_id="old")]
    answer = format_answer(evidence, edges, history=True, now=mar)
    assert answer.index("January 1, 2025") < answer.index("changed from SQLite to MySQL on March 1, 2025")
    assert "MySQL is the currently active value" in answer and "production" in answer
    assert evidence == snapshot
    assert "changed from" not in format_answer(evidence, [], history=True)


def test_historical_answer_and_missing_bounds():
    answer = format_answer([old], [], day=date(2025,2,2))
    assert "database engine" in answer and "SQLite as of February 2, 2025" in answer
    assert "currently" not in answer and "00:00" not in answer
    assert "start date is unknown" in format_answer([dict(new,valid_from=None)],[])


def test_disputed_dependency_and_empty():
    assert "enough evidence" in format_answer([],[])
    assert "depends on MySQL" in format_answer([dict(new,attribute="depends_on")],[],now=mar)
    answer=format_answer([dict(new,status="DISPUTED")],[])
    assert "disputed claim" in answer and "uncertain" in answer and "currently active" not in answer
