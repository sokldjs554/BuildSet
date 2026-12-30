"""E-19: test transfer of grounded Korean generation on non-GateMate supply pins."""

import argparse
from collections import Counter
import json
from pathlib import Path
from buildset.board_review import review
from buildset.multi_board import read_schematic
from buildset.graphrag import Claim, complete, valid
from scripts.board_suite import get_case, CATALOG, ROOT


def corpus(cache, fetch=False):
    saved = json.loads((ROOT / "team/catalog.json").read_text())
    for key, b in sorted(saved.items()):
        if b["project"] == "GateMateA1-EVB":
            continue
        checks = [x for x in b["electrical"]["checks"] if x["rule"] == "supply"]
        if not checks:
            continue
        src = get_case(key, cache, fetch)
        now = json.loads(json.dumps(review(src)))
        truth = read_schematic(src.schematic)[0]
        if any(
            now[field] != b[field]
            for field in ("graph_sha256", "input_sha256", "sources", "electrical")
        ):
            raise ValueError(key + " differs from E18 snapshot")
        for x in checks:
            ref, pin = x["ref"], x["pin"]
            if x["net"] is None or x["net"] not in [
                truth.get((ref, p)) for p in [pin, "P$" + pin]
            ]:
                raise ValueError(key + " unverified connection")
            yield dict(
                board=key,
                project=b["project"],
                revision=b["revision"],
                graph=b["graph_sha256"],
                input_files=CATALOG[key]["files"],
                rule_source=b["sources"][x["source"]],
                case=x,
            )


def claims(row):
    x = row["case"]
    subject = f"{x['ref']}.{x['pin']}"
    lo, hi = x["allowed"]
    return [
        Claim(subject + " 전원망", x["net"], row["board"]),
        Claim(x["model"] + " 허용 전압", f"{lo:g}~{hi:g} V", x["source"]),
    ]


def probe(row, generate=complete):
    x = row["case"]
    q = f"{row['project']}의 {x['ref']} {x['pin']}번 핀의 전원망과 데이터시트 전압 범위는?"
    evidence = claims(row)
    attempts = []
    for constrained in [False, True]:
        try:
            d = generate(q, evidence, grammar=constrained)
        except (OSError, ValueError) as e:
            attempts.append(dict(error=type(e).__name__))
            continue
        attempts.append(dict(text=d, accepted=valid(d, evidence)))
        if attempts[-1]["accepted"]:
            break
    status = (
        ("retry" if len(attempts) == 2 else "first")
        if attempts[-1].get("accepted")
        else "no_verified_generation"
    )
    return dict(**row, question=q, attempts=attempts, status=status)


def verify(rows):
    seen = set()
    for r in rows:
        x = r["case"]
        key = (r["board"], x["ref"], x["pin"])
        if key in seen:
            raise ValueError("duplicate case")
        seen.add(key)
        a = r["attempts"]
        if len(a) not in (1, 2):
            raise ValueError("bad attempt count")
        flags = [valid(t.get("text", ""), claims(r)) for t in a]
        if flags != [t.get("accepted", False) for t in a]:
            raise ValueError("score mismatch")
        expected = (
            "first" if flags[0] else "retry" if flags[-1] else "no_verified_generation"
        )
        if (len(a) == 2) == flags[0] or r["status"] != expected:
            raise ValueError("invalid retry")
    return dict(
        boards=len({r["board"] for r in rows}),
        models=len({r["case"]["model"] for r in rows}),
        n=len(rows),
        generation=Counter(r["status"] for r in rows),
        electrical=Counter(r["case"]["status"] for r in rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    cases = list(corpus(args.cache, args.fetch))
    if args.replay:
        rows = json.loads(args.out.read_text())["rows"]
        if [{k: r[k] for k in c} for c, r in zip(cases, rows, strict=True)] != cases:
            raise ValueError("source mismatch")
    else:
        rows = []
        for n, c in enumerate(cases, 1):
            rows.append(probe(c))
            print(n, c["board"], rows[-1]["status"], flush=True)
        args.out.write_text(
            json.dumps(
                dict(summary=verify(rows), rows=rows), ensure_ascii=False, indent=2
            )
        )
    print(verify(rows))
