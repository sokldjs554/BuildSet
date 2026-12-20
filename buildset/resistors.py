"""Keep the original unit lexemes through the learner's exact comparison."""

from decimal import Decimal
import re
from lab.units import parse_guard, parse_quantity

OPS = {
    "higher than": ">",
    "at least": ">=",
    "lower than": "<",
    "at most": "<=",
    "≥": ">=",
    "≤": "<=",
    ">=": ">=",
    "<=": "<=",
    ">": ">",
    "<": "<",
}
WORDS = r"higher\s+than|at\s+least|lower\s+than|at\s+most"
CONDITION = re.compile(rf"({WORDS}|>=|<=|>|<|≥|≤)\s*(.+)", re.I | re.ASCII)
# Extract explicit resistance units only. Do not take the lower end of a range.
PHRASE = re.compile(
    rf"(?<!\w)(?:{WORDS})\s+[0-9]+(?:\.[0-9]+)?\s*[mkKM]?\s*(?:Ω|Ω|ohms?)(?!\w)",
    re.I | re.ASCII,
)


def notation(text):
    """BOM convention: allow decimal k/M and a resistor package, never a ratio."""
    if not isinstance(text, str) or len(text) > 128:
        return ""
    value = re.sub(r"/R[0-9]{4}$", "", text.strip()).strip()
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?\s*[kKM]", value):
        return value + "Ω"
    return value


def rule_for(quote):
    match = (
        CONDITION.fullmatch(quote.strip())
        if isinstance(quote, str) and len(quote) <= 256
        else None
    )
    if not match:
        return None
    op = OPS[" ".join(match[1].lower().split())]
    limit = parse_quantity({"notation": match[2]})
    if limit is None or limit > 1e9:
        return None
    return dict(
        kind="minimum" if op.startswith(">") else "maximum",
        op=op,
        limit=float(limit),
        unit="Ω",
        quote=quote,
    )


def resistance_candidates(text):
    for match in PHRASE.finditer(text):
        before = text[max(0, match.start() - 45) : match.start()]
        after = text[match.end() : match.end() + 60]
        if re.search(
            r"\b(?:not|never|no|nor|or|and|but)(?:\s+be)?\s*$", before, re.I
        ) or re.match(
            r"\s*(?:[±/–—-]|\+|(?:or|and|through|but)\b|to\s*[0-9])", after, re.I
        ):
            continue
        rule = rule_for(match[0])
        if rule:
            yield rule


def decimal_ohms(number):
    return format(Decimal(str(number)), "f") + " Ω"


def parsed_ohms(text):
    """Parse a normalized observation without doing a production round-trip."""
    value = parse_quantity(dict(notation=text))
    if value is not None and value > 1e9:
        value = None
    return value


def assess(quote, raw):
    text = notation(raw)
    value = parsed_ohms(text)
    rule = rule_for(quote)
    meets = (
        parse_guard(dict(quote=quote.strip(), test=text))
        if value is not None and rule
        else None
    )
    # A CSV import becomes a numeric state. Reject a lossy conversion there.
    reusable = value is not None and all(
        parse_guard(dict(quote=op + decimal_ohms(value), test=text))
        for op in (">=", "<=")
    )
    return dict(notation=raw, ohms=value, rule=rule, meets=meets, reusable=reusable)


def pull_checks(scope, parts, ohms, bom=None):
    rules = [r for r in scope["source"]["rows"] if r.get("unit") == "Ω"]
    rule = rules[0] if len(rules) == 1 else None
    quote = rule.get("quote") if rule else None
    checks = {}
    for ref in scope["pulls"]:
        design = parts[ref]["board"]["value"]
        if bom is not None:
            raw = bom[ref]["value"]
        elif ref in ohms:
            raw = decimal_ohms(ohms[ref])
        else:
            raw = design
        row = assess(quote, raw)
        if row["rule"] != rule:
            row["meets"] = None
        if bom is not None:
            original = assess(quote, design)
            row["design"] = original["ohms"]
            row["discrepancy"] = None
            if row["ohms"] is not None and original["ohms"] is not None:
                row["discrepancy"] = any(
                    parse_guard(dict(test=notation(raw), quote=op + notation(design)))
                    for op in ("<", ">")
                )
        checks[ref] = row
    return checks
