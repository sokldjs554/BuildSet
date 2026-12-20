"""Compare two KiCad snapshots. Validate source inputs, not fabricated outputs."""

from math import isfinite
from lab.impact import affected_checks

# Keep process inputs separate from source positions, which move on every export.
READS = {
    "bom": ("ref", "package", "value", "mpn", "dnp_flag", "exclude_from_bom"),
    "placement": ("ref", "package", "at", "layer", "dnp_flag", "exclude_from_pos_files"),
    "stencil": ("package", "layer", "at", "pad_positions", "dnp_flag"),
    "electrical": ("value", "connections", "dnp_flag"),
}


PROPERTY_READS = {k: fields + ("population_note",) for k, fields in READS.items()}


def index(rows):
    result = {}
    for part in rows:
        uuid = part["uuid"]
        if not uuid.strip() or uuid in result:
            raise ValueError("missing or duplicate footprint UUID")
        result[uuid] = part
    return result


def inputs(row):
    if row is None:
        return {}
    points = [row["at"], *(p["at"] for p in row["pads"])]
    if not all(isfinite(x) for p in points for x in p):
        raise ValueError("non-finite coordinates")
    return {
        **{k: row[k] for k in ("ref", "package", "layer", "at", "mpn", "value")},
        **{k: row.get(k, False) for k in ("dnp_flag", "exclude_from_bom", "exclude_from_pos_files")},
        **({"population_note": row["population_note"]} if "population_note" in row else {}),
        "connections": sorted([p["pin"], p["role"], p["net"]] for p in row["pads"]),
        "pad_positions": sorted(p["at"] for p in row["pads"]),
    }


def evaluate(fields, part):
    evidence = {key: part[key] for key in fields}
    missing = [key for key, value in evidence.items() if not value and value is not False]
    if "at" in evidence and len(evidence["at"]) not in (0, 2, 3):
        missing.append("at")
    return dict(
        status="review" if missing else "present", missing=missing, evidence=evidence
    )


def compare(before, after, *, reads=READS):
    old, new = index(before), index(after)
    common = old.keys() & new.keys()
    if not common or any(
        not old[k]["path"] or old[k]["path"] != new[k]["path"] for k in common
    ):
        raise ValueError("cannot establish shared footprint identity")

    rows = []
    mismatches = []
    for uid in sorted(old.keys() | new.keys()):
        a, b = old.get(uid), new.get(uid)
        left, right = inputs(a), inputs(b)
        affected = affected_checks(dict(before=left, after=right, reads=reads))
        prior = {k: evaluate(fields, left) for k, fields in reads.items()} if a else {}
        # A removal evicts old checks. It must never create a new production row.
        actual = dict(prior)
        for key in affected:
            if b:
                actual[key] = evaluate(reads[key], right)
            else:
                actual.pop(key, None)
        # Audit the complete new snapshot independently of the invalidation plan.
        full = {k: evaluate(fields, right) for k, fields in reads.items()} if b else {}
        for key in reads:
            if actual.get(key) != full.get(key):
                mismatches.append(dict(uuid=uid, check=key))
        rows.append(
            dict(
                uuid=uid,
                ref=(b or a)["ref"],
                change="removed"
                if not b
                else "added"
                if not a
                else "modified"
                if left != right
                else "unchanged",
                changes={
                    field: [left.get(field), right.get(field)]
                    for field in sorted(left.keys() | right.keys())
                    if left.get(field) != right.get(field)
                },
                before_line=a["start"] if a else None,
                after_line=b["start"] if b else None,
                ran=affected if b else [],
                retired=affected if not b else [],
                reused=sorted(actual.keys() - set(affected)),
                checks=actual,
            )
        )
    return dict(
        counts=dict(
            matched=len(common),
            added=len(new) - len(common),
            removed=len(old) - len(common),
            ran=sum(len(r["ran"]) for r in rows),
            retired=sum(len(r["retired"]) for r in rows),
            reused=sum(len(r["reused"]) for r in rows),
            full=len(new) * len(reads),
        ),
        matches_full=not mismatches,
        mismatches=mismatches,
        rows=rows,
    )


def compare_uploads(before, after, *, reads=READS):
    """Compare path-bound rows. Quarantine both sides of any missing path."""
    old, new = index(before), index(after)
    blocked = {
        uid
        for board in (old, new)
        for uid, part in board.items()
        if not part["path"].strip()
    }
    report = compare(
        [row for uid, row in old.items() if uid not in blocked],
        [row for uid, row in new.items() if uid not in blocked],
        reads=reads,
    )
    report["unlinked"] = [
        dict(side=side, uuid=uid, ref=board[uid]["ref"], line=board[uid]["start"])
        for side, board in (("before", old), ("after", new))
        for uid in sorted(blocked & board.keys())
    ]
    report["coverage"] = "partial" if blocked else "complete"
    return report
