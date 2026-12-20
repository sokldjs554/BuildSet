"""Explicit BOM import profile. Unknown/contradictory flags require review."""

import re

from .resistors import parsed_ohms, notation


def fitted(fields):
    """Eligible for a fitted BOM. BOM exclusion alone says nothing about placement."""
    groups = {"dnp": set(), "exclude": set()}
    for name, raw in fields.items():
        name = re.sub(r"[ _-]", "", name.lower())
        value = re.sub(r"[ _-]", "", str(raw).lower())
        if not value:
            continue
        if name in {"dnp", "donotplace", "donotpopulate", "nostuff"}:
            group = "dnp"
        elif name in {"inbom", "excludedfrombom", "excludefrombom"}:
            group = "exclude"
        else:
            continue
        if value in {"yes", "1", "true", "x"}:
            flag = True
        elif value in {"no", "0", "false"}:
            flag = False
        elif group == "dnp" and value in {
            "dnp",
            "donotplace",
            "donotpopulate",
            "nostuff",
        }:
            flag = True
        elif name != "inbom" and value == "excludedfrombom":
            flag = True
        else:
            return None
        groups[group].add(not flag if name == "inbom" else flag)
    if any(len(g) > 1 for g in groups.values()):
        return None
    return not any(True in g for g in groups.values())


def field_text(text):
    """Conservative resistor-field import, not arbitrary symbol name mining."""
    if not isinstance(text, str) or len(text) > 128:
        return None
    text = text.strip()
    wrapped = re.fullmatch(
        r"R_(\w+?)_\d{4}|R\d{4}_([A-Za-z0-9.]+)(?:_\d+(?:\.\d+)?(?:%|W|PPM))*", text
    )
    if wrapped:
        text = wrapped[1] or wrapped[2]
    if re.fullmatch(r"R\d{4}", text, re.I):
        return None
    if re.fullmatch(r"\d+,\d{1,2}[kKM]", text):
        text = text.replace(",", ".")
    if re.fullmatch(r"\d+[kKM]R", text):
        text = text[:-1]
    return text


def resistor_value(text):
    return parsed_ohms(notation(field_text(text)))
