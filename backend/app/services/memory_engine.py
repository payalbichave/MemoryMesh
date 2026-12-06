import re
from datetime import datetime, timezone
from difflib import SequenceMatcher

MONTHS = {
    m.lower(): i
    for i, m in enumerate(
        ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
        1,
    )
}

FIRST_PERSON_RE = re.compile(r"^(?:i\s*'?m|i\s+am|im|i)$", re.I)
TRAILING_FILLER_RE = re.compile(r"\s+(?:today|currently|right now|at the moment|now)$", re.I)
LEADING_VERB_STOP_RE = re.compile(
    r"\b(?:is|are|was|were|am|has|have|had|uses?|runs?|works?|lives?|resides?|prefers?|likes?|supports?|requires?|migrated|upgraded|moved|switched|updated|completed|started|focusing|learning|studying)\b",
    re.I,
)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def parse_date(text: str) -> datetime | None:
    match = re.search(r"\b(?:on\s+)?([A-Z][a-z]+)\s+(\d{1,2})(?:,)?\s+(\d{4})\b", text)
    if match and match.group(1).lower() in MONTHS:
        try:
            return datetime(int(match.group(3)), MONTHS[match.group(1).lower()], int(match.group(2)), tzinfo=timezone.utc)
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y"):
        for match in re.finditer(
            r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{4}\b|\b[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}\b|\b[A-Z][a-z]{2}\s+\d{1,2},?\s+\d{4}\b",
            text,
        ):
            candidate = match.group(0).replace(",", "")
            normalized_fmt = fmt.replace(",", "")
            try:
                return datetime.strptime(candidate, normalized_fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


LEADING_ARTICLE_RE = re.compile(r"^\s*(?:the|a|an)\s+(?=\w)", re.I)


def key(text: str) -> str:
    """Normalized comparison key. A leading article word is ignored, so "The Billing Gateway" and
    "Billing Gateway" are treated as the same entity ("A/B testing" is left alone)."""
    return re.sub(r"[^a-z0-9]+", " ", LEADING_ARTICLE_RE.sub("", text).lower()).strip()


def normalize_value(value: str) -> str:
    value = re.sub(
        r"\b(currently|now|today|latest|version|uses?|using|is|are|migrated|to|the|in|at|on|department|environment)\b",
        " ",
        value.lower(),
    )
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.+#_-]", " ", value)).strip()


def _normalize_entity(raw_entity: str) -> str:
    cleaned = raw_entity.strip(" ,.")
    if FIRST_PERSON_RE.match(cleaned):
        return "User"
    return cleaned


TRAILING_DATE_RE = re.compile(
    r"\s+(?:on|since|from|as of|effective(?:\s+from)?|starting(?:\s+on)?)\s+"
    r"(?:[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})$",
    re.I,
)


def _clean_value(raw_value: str) -> str:
    val = raw_value.strip(" .")
    val = TRAILING_FILLER_RE.sub("", val).strip(" .")
    # The date is captured separately as the effective date; keep it out of the value.
    val = TRAILING_DATE_RE.sub("", val).strip(" .,")
    return val


def extract(statement: str, context: str | None = None) -> dict:
    raw = statement.strip().rstrip(".?!")
    lowered = raw.lower()
    inferred_context = context
    if not inferred_context or key(inferred_context) == "general":
        ctx = re.search(
            r"\b(?:in|for) (?:the )?(production|staging|development|testing|test|qa|research|personal|work)(?: environment)?\b",
            raw,
            re.I,
        )
        inferred_context = ctx.group(1).lower() if ctx else (inferred_context or "general")

    patterns = [
        (r"^(?P<entity>.+?)'s\s+(?P<attribute>[a-z][a-z0-9 _-]{1,40})\s+(?:is|are|was|were)\s+(?P<value>.+)$", "configuration"),
        (r"^(?P<entity>.+?)\s+(?:supports?|requires?|is compatible with)\s+(?P<value>.+)$", "runtime compatibility"),
        (r"^(?P<entity>.+?)\s+(?:has\s+been\s+|has\s+|is\s+|will\s+|is\s+(?:scheduled|going|planned)\s+to\s+|plans\s+to\s+)?(?:migrated|upgraded|moved|switched|updated|migrate|upgrade|move|switch|update)\s+(?:to|at)\s+(?P<value>.+?)(?:\s+on\s+(?:[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}))?$", "programming language version"),
        (r"^(?P<entity>.+?)\s+(?:is\s+)?(?:developed|built)\s+(?:using|with)\s+(?P<value>.+)$", "framework"),
        (r"^(?P<entity>.+?)\s+(?:currently\s+)?(?:works\s+(?:in|at|for)|is\s+in|belongs\s+to)\s+(?:the\s+)?(?P<value>.+)$", "department"),
        (r"^(?P<entity>.+?)\s+(?:currently\s+)?(?:lives|stays|resides|is\s+staying|is\s+residing|is\s+based|is\s+located|is\s+from|hails\s+from|relocated\s+to)\s+(?:in\s+)?(?P<value>.+)$", "location"),
        (r"^(?P<entity>i\s*'?m|i\s+am|im|.+?)\s+(?:is\s+|am\s+|are\s+)?(?:currently\s+)?(?:also\s+)?(?:focusing\s+on|learning|studying|working\s+on)\s+(?P<value>.+)$", "current focus"),
        (r"^(?P<entity>.+?)\s+(?:currently\s+)?(?:works\s+as|serves\s+as)\s+(?:an?\s+)?(?P<value>.+)$", "role"),
        (r"^(?P<entity>.+?)\s+(?:currently\s+)?(?:uses?|runs?|is running)\s+(?P<value>.+)$", "runtime version"),
        (r"^(?P<entity>.+?)\s+(?:is|has)\s+(?:using|on)\s+(?P<value>.+)$", "configuration"),
        (r"^(?P<entity>.+?)\s+(?:has|uses?)\s+(?:an?\s+)?(?P<attribute>database|region|regions|owner|status|framework|operating system|os|database engine|department|role|location|manager|team|skills|tags|port|version)\s+(?:of|named|is|are|:)?\s*(?P<value>.+)$", "configuration"),
        (r"^(?P<entity>.+?)\s+(?:is\s+currently|is|are|has\s+been|was|were)\s+(?P<value>(?:still\s+)?(?:under\s+development|in\s+development|in\s+progress|being\s+developed|completed|complete|finished|done|active|inactive|paused|on\s+hold|cancelled|canceled|deprecated|retired|archived|deployed|live|pending|blocked|open|closed)(?:\s+[A-Za-z0-9._-]+){0,3})$", "status"),
        (r"^(?P<entity>.+?)\s+(?P<attribute>owner|maintainer|manager|team lead|lead|contact|region|deadline|budget|port)\s+(?:is|are|was)\s+(?P<value>.+)$", "configuration"),
        (r"^(?P<entity>.+?)\s+(?:is|are)\s+(?:scheduled\s+)?(?P<value>(?:at|every|on)\s+.+)$", "schedule"),
        (r"^(?P<entity>.+?)\s+(?:is|am|are)\s+(?:an?\s+)?(?P<value>(?:[A-Za-z0-9.+#/-]+\s*){1,5})$", "role"),
    ]
    result = None
    for pattern, attr in patterns:
        match = re.match(pattern, raw, re.I)
        if match:
            groups = match.groupdict()
            entity = _normalize_entity(groups["entity"])
            value = _clean_value(groups["value"])
            attribute = (groups.get("attribute") or attr).strip()

            if attribute == "department" and re.search(r"\bworks\s+at\b", raw, re.I) and not re.search(r"\b(department|dept|team|division|unit)\b", value, re.I):
                attribute = "workplace"
            elif re.search(r"\b(postgres(?:ql)?|mysql|mariadb|mongodb|redis)\b", value, re.I):
                attribute = "database engine"
                value = re.sub(r"\s+in (?:the )?(?:production|staging|development|testing|test)(?: environment)?$", "", value, flags=re.I).strip()
            elif re.search(r"\b(ubuntu|debian|windows server|rocky linux|rhel)\b", value, re.I):
                attribute = "operating system"
            elif attribute == "programming language version":
                if re.search(r"\bmov(?:e|ed)\s+to\b", raw, re.I) and not re.search(r"\d|\b(python|node|java|ruby|go|rust|v\d)\b", value, re.I):
                    attribute = "location"
                else:
                    py_match = re.search(r"Python\s*[0-9]+(?:\.[0-9]+){0,2}", value, re.I)
                    if py_match:
                        value = py_match.group(0).replace("  ", " ")
                    else:
                        ver_match = re.search(r"\b[0-9]+(?:\.[0-9]+){1,2}\b", value)
                        if ver_match and "version" in raw.lower():
                            value = f"Version {ver_match.group(0)}"
            elif "python" in value.lower() and attribute == "runtime version":
                attribute = "programming language version"
                py_match = re.search(r"Python\s*[0-9]+(?:\.[0-9]+){0,2}", value, re.I)
                value = py_match.group(0).replace("  ", " ") if py_match else value
            elif re.search(r"\b(node(?:\.js)?|java|ruby|go|rust)\b", value, re.I) and attribute == "runtime version":
                attribute = "runtime version"
                value = re.sub(r"\s+in (?:the )?(?:production|staging|development|testing|test)(?: environment)?$", "", value, flags=re.I).strip()
            elif attribute == "runtime version" and not re.search(r"\d|\b(?:node(?:\.js)?|java|jvm|ruby|go|golang|rust|deno|bun|php|dotnet|\.net|erlang|elixir)\b", value, re.I):
                # "X uses Tailwind CSS" names a technology, not a runtime version.
                attribute = "technology"

            result = {
                "entity": entity,
                "entity_type": "server" if re.match(r"server\b", entity, re.I) else "entity",
                "attribute": attribute,
                "value": value,
            }
            break

    if not result:
        # Conservative fallback: extract leading subject before the first verb, keeping multi-word names intact.
        verb_match = LEADING_VERB_STOP_RE.search(raw)
        if verb_match and verb_match.start() > 0:
            candidate_entity = raw[: verb_match.start()].strip(" ,.")
            words = candidate_entity.split()
            entity = _normalize_entity(" ".join(words[:4]) if words else raw.split()[0])
        else:
            words = raw.split()
            entity = _normalize_entity(" ".join(words[:2]) if len(words) >= 3 else words[0])
        result = {"entity": entity, "entity_type": "entity", "attribute": "statement", "value": raw}

    date = parse_date(raw)
    for token in (
        " in production",
        " in staging",
        " in development",
        " in testing environment",
        " in test environment",
        " in testing",
    ):
        if token in lowered:
            result["value"] = re.sub(token + r"$", "", result["value"], flags=re.I).strip()
            break

    result.update(
        {
            "context": inferred_context or "general",
            "normalized_value": normalize_value(result["value"]),
            "effective_date": date,
        }
    )
    return result


def same_entity(left: str, right: str) -> bool:
    a, b = key(left), key(right)
    if a == b:
        return True
    # Alias matching is intentionally strict: fuzzy match only long names with a very high ratio.
    return len(a) >= 10 and len(b) >= 10 and SequenceMatcher(None, a, b).ratio() >= 0.94


def _is_multi_item_update(incoming: dict, existing: dict) -> bool:
    attr_key = key(incoming["attribute"])
    protected = {
        "programming language version",
        "runtime version",
        "technology",
        "database engine",
        "operating system",
        "statement",
        "department",
        "workplace",
        "role",
        "location",
        "status",
        "salary",
        "monthly salary",
        "annual salary",
        "price",
        "cost",
        "budget",
        "age",
        "count",
        "version",
    }
    if attr_key in protected:
        return False
    inc_val = re.sub(r"(?<=\d),(?=\d{3}\b)", "", incoming.get("value", ""))
    ext_val = re.sub(r"(?<=\d),(?=\d{3}\b)", "", existing.get("value", ""))
    has_list_delimiters = any(sep in inc_val for sep in (",", ";", "|")) and any(sep in ext_val for sep in (",", ";", "|"))
    plural_attrs = {"regions", "region", "skills", "tags", "languages", "tools", "services", "dependencies", "members", "supported regions"}
    return has_list_delimiters or attr_key in plural_attrs


def classify(incoming: dict, existing: dict) -> str:
    if not same_entity(incoming["entity"], existing["entity"]):
        return "UNRELATED"
    if key(incoming["attribute"]) != key(existing["attribute"]):
        return "UNRELATED"
    if key(incoming.get("context", "general")) != key(existing.get("context", "general")):
        return "CONTEXT_DIFFERENCE"
    if incoming["normalized_value"] == existing["normalized_value"]:
        return "EXACT_DUPLICATE"
    if incoming.get("effective_date"):
        return "TEMPORAL_UPDATE"
    if _is_multi_item_update(incoming, existing):
        left = set(incoming["normalized_value"].split())
        right = set(existing["normalized_value"].split())
        overlap = len(left & right) / max(1, min(len(left), len(right)))
        if overlap >= 0.5:
            return "PARTIAL_UPDATE"
    return "SOURCE_CONFLICT" if incoming.get("source_type") != existing.get("source_type") else "VALUE_CONTRADICTION"


def score_confidence(
    source_reliability: float,
    extraction_certainty: float,
    corroboration: float = 0.0,
    verified: bool = False,
    disputed: bool = False,
) -> tuple[float, dict]:
    factors = {
        "source_reliability": round(source_reliability, 3),
        "extraction_certainty": round(extraction_certainty, 3),
        "corroborating_evidence": round(corroboration, 3),
        "verification": 0.12 if verified else 0.0,
        "contradiction_penalty": -0.18 if disputed else 0.0,
    }
    score = (
        0.2
        + 0.35 * source_reliability
        + 0.35 * extraction_certainty
        + 0.1 * corroboration
        + factors["verification"]
        + factors["contradiction_penalty"]
    )
    factors["formula"] = "0.20 + 0.35×source + 0.35×extraction + 0.10×corroboration + verification − contradiction"
    return round(max(0.0, min(1.0, score)), 3), factors
