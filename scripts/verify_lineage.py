"""One export family, all single omissions, DNP insertions and balanced swaps."""

import json
from pathlib import Path
from buildset.production import compare_pair, pinned, summarize
from buildset.adapters import bom
from scripts.prepare import raw, manifest


def measure():
    facts = json.loads(Path("web/facts.json").read_text())
    pinned_rows = pinned(facts)
    generator = raw("dexport").decode().splitlines()
    assert "same net.json" in generator[36]
    assert "not in off" in generator[57]
    totals = {
        key: dict(trials=0, count_only_detected=0, exact=0, source_count_one=0)
        for key in ("missing", "dnp_placed", "balanced_swap")
    }
    source_pairs = []
    example = None
    for pair in json.loads(Path("data/production.json").read_text()):
        a, b = pair["bom"], pair["placement"]
        rows, placed = [bom(raw(k).decode("utf-8-sig")) for k in (a, b)]
        assert rows == facts["outputs"][a] and placed == facts["outputs"][b]
        sources = {role: pair["origin"] for role in ("bom", "placement")}
        original = compare_pair(rows, placed, sources)
        assert pinned_rows[a] == original
        source_pairs.append(
            dict(
                origin=pair["origin"],
                sha256={k: manifest[k]["sha256"] for k in (a, b)},
                mounted=original["count"],
                placed=original["placed"],
                dnp=len(original["dnp"]),
                issues=original["issues"],
                source_count=original["source_count"],
            )
        )
        off = sorted(ref for ref, row in rows.items() if row["dnp"] == "DNP")

        def change(remove=None, add=None):
            nonlocal example
            test = dict(placed)
            expected = []
            if remove:
                del test[remove]
                expected.append((remove, "missing"))
            if add:
                test[add] = dict(line=None)
                expected.append((add, "dnp_placed"))
            report = compare_pair(rows, test, sources)
            kind = "balanced_swap" if remove and add else expected[0][1]
            stats = totals[kind]
            actual = [(item["ref"], item["reason"]) for item in report["issues"]]
            stats["trials"] += 1
            stats["source_count_one"] += int(report["source_count"] == 1)
            stats["count_only_detected"] += int(report["count"] != report["placed"])
            stats["exact"] += int(
                report["status"] == "review" and sorted(expected) == sorted(actual)
            )
            if remove and add and example is None:
                example = dict(
                    origin=pair["origin"],
                    removed=remove,
                    added=add,
                    expected=report["count"],
                    placed=report["placed"],
                    issues=report["issues"],
                )

        for ref in sorted(placed):
            change(remove=ref)
            for extra in off:
                change(remove=ref, add=extra)
        for extra in off:
            change(add=extra)
    return dict(
        generator=dict(sha256=manifest["dexport"]["sha256"], lines=[37, 58]),
        declared=summarize(facts["origins"]),
        source_pairs=source_pairs,
        synthetic=totals,
        synthetic_example=example,
    )


if __name__ == "__main__":
    result = measure()
    Path("reports/lineage.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(result["synthetic"])
    if any(
        s["trials"] != s["exact"] or s["trials"] != s["source_count_one"]
        for s in result["synthetic"].values()
    ):
        raise SystemExit(1)
