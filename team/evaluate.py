"""E-18. Compare targeted pin errors against unchanged controls, and replay GateMate."""

import argparse, json
from pathlib import Path
from collections import Counter
from whole.review import evaluate, Inputs
from scripts.board_suite import CATALOG


def measure(reports, trials):
    if reports.keys() != CATALOG.keys():
        raise ValueError("missing boards")
    stats = Counter()
    by_board = []
    pins = Counter()
    hashes = set()
    for k, meta in CATALOG.items():
        r = reports[k]
        pcb = r["input_sha256"]["pcb"]
        if (
            pcb in hashes
            or pcb != meta["files"][meta["paths"]["pcb"]]["sha256"]
            or not r["round_trip"]
        ):
            raise ValueError("unverified board")
        hashes.add(pcb)
        stats[meta["kind"]] += 1
        for key in ("nodes", "edges"):
            stats[key] += sum(r["stats"][key].values())
        c = r["connections"]
        for key in ("checked", "exact", "alias_candidates"):
            stats[key] += c[key]
        stats["issues"] += len(c["issues"])
        stats["extra"] += len(c["extra"])
        e = r["electrical"]["counts"]
        stats.update(e)
        stats["covered"] += int(bool(e))
        if "native" in r:
            if r["native"]["missing"] or r["native"]["extra"]:
                raise ValueError("native disagreement")
            stats["native_pads"] += r["native"]["total"]
        (t,) = [t for t in trials if t["change"] == "disconnect" and t["board"] == k]
        control = any(
            [i["ref"], i["pin"]] == t["target"] and i["reason"] == "missing_connection"
            for i in c["issues"]
        )
        pins["FP" if control else "TN"] += 1
        pins["TP" if t["detected"] else "FN"] += 1
        by_board.append(
            dict(
                name=r["project"],
                rev=r["revision"],
                id=k,
                pins=c["checked"],
                exact=c["exact"],
                aliases=c["alias_candidates"],
                issues=len(c["issues"]),
                extra=len(c["extra"]),
                checks=e,
                target=t["target"],
                reference=meta["files"][meta["paths"]["pcb"]]["url"],
                sha256=pcb,
            )
        )
    observations = {}
    for kind in ["original", "r5_22", "dual_fault"]:
        d = evaluate(Inputs(scenario=kind, load_ma=3))["report"]
        observations[kind] = dict(
            conflicts=d["graph"]["conflicts"],
            pins=d["comparison"]["pins"],
            pads=d["comparison"]["pads"],
            pll=d["pll"].get("cases", [None])[0],
        )
    return dict(
        boards=by_board,
        stats=stats,
        controlled={k: pins[k] for k in ("TP", "TN", "FP", "FN")},
        matched=sum(t["detected"] for t in trials),
        trials=trials,
        gatemate=observations,
        production=reports["rail"]["assembly"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("reports", type=Path)
    p.add_argument("trials", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    d = measure(
        json.loads(args.reports.read_bytes()), json.loads(args.trials.read_bytes())
    )
    print(d["stats"], d["controlled"])
    body = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    args.output.with_suffix(".json").write_text(body)
    page = Path(__file__).with_name("demo.template").read_text()
    args.output.with_suffix(".html").write_text(
        page.replace("DATA_HERE", body.replace("<", r"\u003c"))
    )
