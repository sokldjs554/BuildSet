"""Compare two matched exports. Surface stale combinations only as scenarios."""

from .production import ScopeMismatch, _csv, compare_files, compare_pair


def release_delta(before, after):
    left, right = before[0].bom, after[0].bom
    if (left.project, left.variant) != (
        right.project,
        right.variant,
    ) or left.revision == right.revision:
        raise ScopeMismatch()
    pairs = []
    for binding, files in (before, after):
        report = compare_files(binding, files)
        if report["issues"]:
            raise ValueError("unresolved source discrepancy")
        pairs.append(
            {
                k: _csv(files[k], placement=k == "placement")[0]
                for k in ("bom", "placement")
            }
        )
    changes = []
    for k, fields in (
        ("bom", ("value", "package", "mpn", "dnp")),
        ("placement", ("value", "package")),
    ):
        a, b = [p[k] for p in pairs]
        for ref in sorted(a.keys() | b.keys()):
            x, y = a.get(ref, {}), b.get(ref, {})
            diff = {f: [x.get(f), y.get(f)] for f in fields if x.get(f) != y.get(f)}
            if diff:
                changes.append(
                    dict(
                        artifact=k,
                        ref=ref,
                        lines=[x.get("line"), y.get("line")],
                        fields=diff,
                    )
                )
    return dict(
        variant=left.variant,
        revisions=[left.revision, right.revision],
        changes=changes,
        scenarios={
            name: compare_pair(pairs[i]["bom"], pairs[1 - i]["placement"], {})["issues"]
            for i, name in enumerate(("old_bom", "old_placement"))
        },
    )
