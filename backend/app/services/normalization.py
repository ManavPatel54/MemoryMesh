import re
from decimal import Decimal


def words(value: str) -> str:
    return " ".join(value.casefold().split())


def entity_key(name: str) -> str:
    # Only this explicit host naming convention treats a separator as optional.
    return re.sub(r"^server[-_ ]?([a-z]|\d+)$", r"server \1", words(name))


def attribute_key(name: str) -> str:
    key = re.sub(r"[\s_-]+", "_", words(name))
    return {"version_of_python": "python_version", "python_runtime_version": "python_version",
            "database_engine": "database", "dbms": "database", "operating_system": "os"}.get(key, key)


def embedding_context_v1(value: str | None) -> str | None:
    return {"prod": "production", "dev": "development"}.get(words(value), words(value)) if value else None


def embedding_value_v1(attribute: str, value: str) -> str:
    """Only attribute-specific equivalences can bridge different literal values."""
    clean = " ".join(value.split())
    if attribute in {"database", "os"}:
        lower = clean.casefold()
        return {"postgres": "postgresql", "win11": "windows 11"}.get(lower, lower)
    if attribute == "python_version":
        return re.sub(r"^[vV](?=\d)", "", clean)
    if attribute in {"location", "city", "country", "language", "environment"}:
        return clean.casefold()
    if attribute in {"timeout", "duration", "interval"}:
        match = re.fullmatch(r"(\d{1,12}(?:\.\d{1,6})?)\s*(ms|milliseconds?|seconds?|s|minutes?|min)", clean, re.I)
        if match:
            unit = match[2].lower()
            multiplier = Decimal(".001") if unit.startswith(("ms", "millisecond")) else 60 if unit.startswith("min") else 1
            return f"{(Decimal(match[1]) * multiplier).normalize()} seconds"
    return clean

def context_key(value: str | None) -> str | None:
    scope = words(value) if value else ""
    environment = re.fullmatch(r"(?:in (?:the )?)?(production|prod|staging|development|dev|testing)(?: environment)?", scope)
    return embedding_context_v1(environment[1] if environment else scope)


def value_meaning(attribute: str, value: str) -> str:
    if attribute == "python_version":
        version = re.fullmatch(r"(?:python\s+)?v?(\d+(?:\.\d+)*)", value.strip(), re.I)
        if version:
            return version[1]
    return embedding_value_v1(attribute, value)
