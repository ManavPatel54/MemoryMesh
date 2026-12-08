"""Effective-time eligibility independent of ingestion or audit timestamps."""


def visible(memory, instant, historical, timeline=False):
    if timeline:
        return True
    if memory.status == "REJECTED" or (memory.status == "SUPERSEDED" and not memory.valid_until):
        return False
    if historical and not memory.valid_from:
        return False
    return ((not memory.valid_from or memory.valid_from <= instant)
            and (not memory.valid_until or instant < memory.valid_until))
