"""Recompute reported counts from the six experiment exports."""

import json
from pathlib import Path
from statistics import median


def summarize(directory):
    def load(key):
        return json.loads((directory / (key + ".json")).read_text())

    v = load("vision")
    readings = [r for r in v["runs"] if r["gold"]]
    vision = {
        "targets": len(readings),
        "post_ocr": sum(r.get("ocr_postprocessed") == r["gold"][1] for r in readings),
        "replay_final": sum(
            r["border"]
            and r["decision"] == "accept"
            and all(s == r["gold"] for s in r["readings"].values())
            for r in v["replay"]
        ),
    }
    for mode in ("row", "cell"):
        for eng in ("ocr", "vlm"):
            rows = [
                x
                for r in readings
                for x in r["reads"]
                if x["region"] == mode and x["engine"] == eng
            ]
            vision[mode + "_" + eng] = dict(
                exact=sum(r["exact"] for r in rows),
                median_ms=round(median(x["ms"] for x in rows), 2),
            )
    l = load("layout")

    def located(r, k):
        return any(
            a["status"] == "candidate"
            and a["page"] == r["page"]
            and [a["low"], a["high"]] == r["gold"]
            for a in r[k]
        )

    layout = dict(
        pages=sum(r["pages"] for r in l),
        targets=sum(r["gold"] != "review" for r in l),
        first=sum(located(r, "first") for r in l),
        second=sum(located(r, "second") for r in l),
        other_candidates=sum(
            a["status"] == "candidate" and a["page"] != r["page"]
            for r in l
            for a in r["second"]
        ),
    )
    g = load("graph")
    graph = {
        method: dict(
            positive=sum(r[method]["exact"] for r in g if r["gold"]),
            negative=sum(r[method]["exact"] for r in g if not r["gold"]),
        )
        for method in ("hybrid", "anchor", "two_pass", "graph")
    }
    c = load("circuit")
    circuit = {
        k: dict(
            total=len(rows),
            before=sum(r["base"] == r["gold"] for r in rows),
            after=sum(r["status"] == r["gold"] for r in rows),
        )
        for k, rows in c.items()
    }
    h = load("history")
    steps = h["steps"][1:]
    history = dict(
        full=sum(s["full_size"] for s in steps),
        reused=sum(s["counts"]["reused"] for s in steps),
        ran=sum(s["counts"]["ran"] + s["rebuilt"] for s in steps),
        equal=sum(s["full_equal"] for s in steps),
        open=len(h["open_items"]),
        unlinked=sum(r["reason"] == "unlinked" for r in h["open_items"]),
        mixed=sum(len(a) for v in h["ducks"] for a in v["scenarios"].values()),
    )
    p = load("peers")
    peers = {
        k: {
            t: sum(row[t] == row["gold"] for row in p[k])
            for t in ["before", "after", peer]
        }
        for k, peer in [("population", "prism"), ("resistance", "deeperc")]
    }
    peers["quantity"] = dict(
        total=len(p["quantity"]),
        preflight=sum(x["preflight"] == int(bool(x["changed"])) for x in p["quantity"]),
        buildset=sum(
            x["buildset"] == ([x["changed"]] if x["changed"] else [])
            for x in p["quantity"]
        ),
    )
    return dict(
        vision=vision,
        layout=layout,
        graph=graph,
        circuit=circuit,
        history=history,
        peers=peers,
    )


if __name__ == "__main__":
    import sys

    print(
        json.dumps(
            summarize(Path(sys.argv[1] if len(sys.argv) > 1 else "reports/deep")),
            indent=2,
        )
    )
