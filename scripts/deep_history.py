import json
import resource
import time

from buildset.adapters import native
from buildset.ledger import RevisionLedger
from buildset.production import Binding
from buildset.releases import release_delta
from scripts.deep_inputs import manifest, source


def pair(variant, rev):
    keys = {
        kind: f"d{variant}{suffix}_{rev}"
        for kind, suffix in [("bom", "bom"), ("placement", "pos")]
    }
    scopes = {
        kind: dict(
            project="microduck-head",
            variant=variant,
            revision=manifest[k]["url"].split("/")[5],
            origin="head",
        )
        for kind, k in keys.items()
    }
    return Binding(**scopes), {kind: source(k).read_bytes() for kind, k in keys.items()}


def measure():
    result = []
    for i, key in enumerate(
        ("artix6", "artix5", "artixBefore", "artixAfter", "artix0")
    ):
        p = source(key)
        t = time.perf_counter()
        parts = native(p.read_text(), "pcb", track_properties=True)["objects"]
        sha = manifest[key]["url"].split("/")[5]
        step = dict(
            source=key,
            sha=sha,
            parts=len(parts),
            custom_dnp=sum(bool(r["population_note"]) for r in parts),
            dnp=sum(bool(x["dnp_flag"]) for x in parts),
            parse_ms=round(1000 * (time.perf_counter() - t), 2),
        )
        t = time.perf_counter()
        plain = [
            {k: v for k, v in row.items() if k != "population_note"} for row in parts
        ]
        if not i:
            baseline = RevisionLedger("artix", "repository snapshot", sha, plain)
            ledger = RevisionLedger("artix", "repository snapshot", sha, parts)
        else:
            step["attr_only_dirty"] = baseline.advance(baseline.revision, sha, plain)[
                "pair_only"
            ]
            step.update(ledger.advance(ledger.revision, sha, parts))
        step["audit_ms"] = round(1000 * (time.perf_counter() - t), 2)
        result.append(step)
    return dict(
        ducks=[
            release_delta(pair(v, "7378ea3"), pair(v, "95c6056"))
            for v in ("base", "full")
        ],
        steps=result,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        open_items=[
            dict(uuid=u, kind=k, ref=r, last_changed=rev, reason=c)
            for (u, k), (rev, c, r) in sorted(ledger.pending.items())
        ],
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
