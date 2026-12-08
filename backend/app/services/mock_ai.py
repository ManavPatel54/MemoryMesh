from datetime import datetime
import hashlib
import re

from pydantic import ValidationError

from ..schemas.ingestion import Claim, Extraction
from .normalization import words


class MockProvider:
    model = "mock-rules-v1"
    identity = "mock:token-hash-v1:structured-v1"
    dimensions = 128

    def equivalent(self, attribute, incoming, existing):
        # Offline demonstrations only recognize documented deterministic aliases.
        return False

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimensions
            tokens = re.findall(r"\w+(?:\.\d+)*", words(text).replace("_", " "))
            for token in tokens or [text]:
                token = {"postgres": "postgresql", "prod": "production", "versions": "version"}.get(token, token)
                index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % self.dimensions
                vector[index] += 1
            vectors.append(vector)
        return vectors

    def extract(self, text: str) -> tuple[Extraction, list[str]]:
        facts = []
        skipped = 0
        for sentence in re.split(r"(?<=[.!?])\s+|[\n;]+|\s+and\s+(?=server[-_ ]?\w+\s+(?:uses|runs)\b)", text, flags=re.I):
            evidence = sentence.strip()
            if not evidence:
                continue
            if len(facts) >= 32:
                skipped += 1
                continue
            try:
                fact = self.parse(evidence)
            except (ValidationError, ValueError):
                fact = None
            if fact:
                facts.append(fact)
            else:
                skipped += 1
        warnings = [f"Mock extractor skipped {skipped} unsupported passage(s)."] if skipped else []
        return Extraction(facts=facts), warnings

    def parse(self, evidence: str) -> Claim | None:
        body = re.sub(r"\b(?:migrated to|upgraded to|updated to)\b", "uses", evidence.removesuffix("."), flags=re.I)
        body = re.sub(r"\bwas patched to\b", "is", body, flags=re.I)
        if re.search(r"\b(if|maybe|might|not|never|possibly|would|should|may|ignore|pretend)\b|[?!]", body, re.I):
            return None
        if re.search(r"\b(?:and|or)\b", body, re.I):
            return None
        dates = {}
        effective = re.search(r", effective ([A-Za-z]+ \d{1,2}, \d{4})$", body, re.I)
        if effective:
            dates["valid_from"] = datetime.strptime(effective[1], "%B %d, %Y").date().isoformat()
            body = body[:effective.start()]
        for label, pattern in (("valid_until", r"\s+until (\d{4}-\d{2}-\d{2})$"),
                               ("valid_from", r"\s+(?:from|since|as of) (\d{4}-\d{2}-\d{2})$")):
            match = re.search(pattern, body, re.I)
            if match:
                dates[label] = match[1]
                body = body[:match.start()]
        context = None
        scope = re.search(r"\s+in (production|prod|staging|development|dev|testing)$", body, re.I)
        if scope:
            context = scope[1]
            body = body[:scope.start()]
        subject = r"(?P<subject>[\w][\w ._-]{0,100}?)"
        version = r"(?P<value>v?\d+(?:\.\d+){0,3})"
        transition = r"\s+(?:migrated|upgraded|updated|switched) from "
        patterns = [
            ("depends_on", subject + r" depends on (?P<value>[\w][\w -]*)"),
            ("python_version", subject + transition + r"Python v?\d+(?:\.\d+)* to Python " + version),
            ("database", subject + transition + r"(?:Postgres(?:ql)?|SQLite|MySQL|MariaDB) to (?P<value>Postgres(?:ql)?|SQLite|MySQL|MariaDB)"),
            ("python_version", subject + r"\s+(?:uses|runs) Python\s+" + version),
            ("python_version", r"(?:The )?Python version (?:on|of|for) " + subject + r" is " + version),
            ("database", subject + r" (?:uses|runs) (?P<value>Postgres(?:ql)?|SQLite|MySQL|MariaDB)"),
            ("database", r"(?:The )?database (?:on|of|for) " + subject + r" is (?P<value>Postgres(?:ql)?|SQLite|MySQL|MariaDB)"),
            (None, subject + r"'s (?P<attr>[\w _-]{1,80}?) is (?P<value>[^;?!]{1,200})"),
        ]
        for attribute, pattern in patterns:
            match = re.fullmatch(pattern, body, re.I)
            if match:
                return Claim(subject=match["subject"], attribute=attribute or match["attr"],
                             value=match["value"], evidence=evidence, context=context, **dates)
        return None
