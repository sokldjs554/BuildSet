"""Reconcile the public answer with a second PCB export and reviewed source bindings."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from .applicability import resolve_device

_ROOT = Path(__file__).resolve().parents[1] / "evidence"
_PCB = "GateMateA1-EVB_Rev_A.kicad_pcb"
_NOTICE = "IMPORTANT-NOTE.txt"


@lru_cache(maxsize=1)
def _sources():
    manifest = json.loads((_ROOT / "manifest.json").read_bytes())
    board = (_ROOT / "board.json").read_bytes()
    note = (_ROOT / _NOTICE).read_bytes()
    if (
        hashlib.sha256(board).hexdigest() != manifest["artifacts"]["board.json"]
        or hashlib.sha256(note).hexdigest() != manifest["originals"][_NOTICE]
    ):
        return None
    sources = {
        key: {"sha256": manifest["originals"][name], "url": manifest["base"] + name}
        for key, name in (("gateAkicad_pcb", _PCB), ("gateAtxt", _NOTICE))
    }
    sources["g3"] = json.loads((_ROOT / "rule_sources.json").read_bytes())["txb"]
    return json.loads(board)["parts"], sources


def _pins(part):
    # The full export also contains unnumbered mechanical holes on UEXT1.
    return [(p["pin"], p["net"], p["line"]) for p in part["pads"] if p["pin"]]


def _matches(facts, search, proof):
    sources = _sources()
    if (
        not sources
        or facts["project"] != "GateMateA1-EVB_Rev_A"
        or facts["project"] != search.project
    ):
        return False
    board, registered = sources
    claims, links, path, _, assessment = proof
    ref = claims[0].source
    for c in links:
        if any(registered[c["source"]][k] != c[k] for k in ("sha256", "url")):
            return False
        doc = search.docs[c["id"]]
        if doc["project"] != facts["project"] or doc["tenant"] != "local":
            return False
        if c["id"] in ("notice", "pull-spec"):
            continue
        key = c["id"]
        old = board[key]
        current = facts["parts"][key]["board"]
        if (
            c["source"] != "gateAkicad_pcb"
            or c["anchor"] != f"L{old['line']}"
            or old["ref"] != key
            or any(
                old[k] != current[k]
                for k in ("ref", "uuid", "value", "package", "dnp_flag")
            )
            or current["dnp_flag"]
            or facts["parts"][key]["symbol"]["dnp"] != "no"
            or facts.get("bom", {}).get(key, {}).get("dnp") == "DNP"
            or _pins(old) != _pins(current)
        ):
            return False
        if c["excerpt"] != " ".join([key, old["value"], *(p[1] for p in _pins(old))]):
            return False
    support = links[1]
    if assessment is None:
        # The date is the shipping cutoff, not the publication date.
        note = facts["shipping"]
        return (
            ref == "R5"
            and support["source"] == "gateAtxt"
            and support["anchor"] == "L1-L3"
            and note["before"] == "2024-03-01"
            and note["fix"] == 22
            and support["excerpt"] == "R5 출하 수정 공지 before 2024-03-01 22.0 Ω"
        )
    scope = facts["scope"]
    rule = scope["source"]["rows"][0]
    if not (
        ref in {"R26", "R27"}
        and scope["device"] == "TXB0108"
        and scope["rail"] == "+3V3"
        and scope["driver"] == "U5"
        and scope["connector"] == "UEXT1"
        and support["source"] == "g3"
        and support["anchor"] == "page=17"
        and resolve_device(facts)["status"] == "matched"
        and rule["kind"] == "minimum"
        and rule["limit"] == 50000
        and rule["quote"] == "higher than 50kΩ"
        and support["excerpt"] == "TXB0108 pullup external 풀업 규격 higher than 50kΩ"
    ):
        return False
    # Check both ends against the independent export, not the cached path.
    for endpoint, key in [(path[0], "U5"), (path[-1], "UEXT1")]:
        if [f"{key}.{pin}" for pin, net, _ in _pins(board[key]) if net == path[1]] != [
            endpoint
        ]:
            return False
    return True


def confirmed(facts, search, proof):
    try:
        return _matches(facts, search, proof)
    except (OSError, KeyError, TypeError, ValueError, IndexError):
        return False
