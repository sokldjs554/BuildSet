"""Recalculate submission metrics from the published trials without network access."""

import json
from pathlib import Path

BASE = Path("reports/final")


def read(name):
    return json.loads((BASE / (name + ".json")).read_text())


def audit():
    dev, held = read("dev"), read("held")
    assert not dev["boards"].keys() & held["boards"].keys()
    assert set(dev["boards"]) | set(held["boards"]) == {
        s[:-4] for s in json.loads(Path("data/final-boards.json").read_text())
    }
    totals = {}
    for dataset in (dev, held):
        total = dataset["total"]
        boards = dataset["boards"].values()
        rows = [r for b in boards for r in b["trials"]]
        assert total["positive"] == sum(bool(r["gold"]) for r in rows)
        assert total["negative"] == sum(b["negative"] for b in boards)
        for m in ("graph", "exhaustive", "two_pass"):
            assert total[m]["exact"] == sum(
                bool(r["gold"]) and r[m] == r["gold"] for r in rows
            )
            assert total[m]["fp"] == sum(not r["gold"] and bool(r[m]) for r in rows)
            assert total[m]["unknown"] == sum(
                not r["gold"] and r[m] is None for r in rows
            )
        totals[dataset["split"]] = [
            len(boards),
            total["positive"],
            total["negative"],
            total["graph"]["exact"],
            total["two_pass"]["exact"],
        ]
    peer = read("peers")
    for name, tool in [("population", "prism"), ("resistance", "deeperc")]:
        totals[name] = [len(peer[name])] + [
            sum(r[k] == r["gold"] for r in peer[name]) for k in (tool, "after")
        ]
    q = peer["quantity"]
    totals["quantity"] = [
        len(q),
        sum(r["preflight"] == int(bool(r["changed"])) for r in q),
        sum(r["buildset"] == ([r["changed"]] if r["changed"] else []) for r in q),
    ]
    totals["configs"] = 0
    for file in ("ocr-grid", "ocr-white", "ocr-ink"):
        exp = read(file)
        totals["configs"] += len(exp["results"])
        for i, params in enumerate(exp["results"]):
            wrong = {}
            count = hits = 0
            for name, gold, raw in exp["readings"]:
                n = len(gold)
                assert len(raw) == len(exp["results"]) * n
                pred = raw[i * n : i * n + n]
                if pred != gold:
                    wrong[name] = pred
                hits += sum(a == b for a, b in zip(pred, gold))
                count += n
            assert wrong == params["errors"]
            if file == "ocr-grid" and (params["scale"], params["pad"]) in [
                (4, 2),
                (6, 2.5),
            ]:
                totals[f"scale{params['scale']}"] = [count, hits, list(wrong)]
    return totals


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False))
