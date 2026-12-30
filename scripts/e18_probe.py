"""Probe only disposable loopback services. State contains a random test password."""

import hashlib
import json
import os
import secrets
import sys
from http.cookiejar import CookieJar
from pathlib import Path
from urllib import error, request


def check(value, msg):
    if not value:
        raise RuntimeError(msg)


def api(port):
    client = request.build_opener(
        request.HTTPCookieProcessor(CookieJar()), request.ProxyHandler({})
    )

    def call(path, body=None, status=200):
        data = json.dumps(body).encode() if body is not None else None
        req = request.Request(
            f"http://127.0.0.1:{port}" + path,
            data,
            {"Content-Type": "application/json", "x-buildset": "1"},
        )
        try:
            res = client.open(req, timeout=100)
        except error.HTTPError as exc:
            res = exc
        check(res.code == status, f"{path} HTTP {res.code} expected {status}")
        if status == 200:
            return json.load(res)

    return call


def questions(call, prior):
    """Replay every evaluation request through the actual Docker API."""
    saved = json.loads(Path("reports/e18-rag.json").read_bytes())
    counts = {"free": 0, "constrained": 0}
    check(len(saved["rows"]) == 15 and len(saved["abstentions"]) == 12, "case counts")
    for row in saved["rows"]:
        r = call("/api/graphrag", {"question": row["q"]})
        check(r["generated"] and r["status"] in counts, "expected model answer")
        counts[r["status"]] += 1
        check(
            [[c["id"], c["anchor"]] for c in r["citations"]] == row["anchors"],
            "source anchors",
        )
        required = (
            ["1.3 Ω", "22 Ω", "2024-03-01 이전", "[notice]"]
            if row["ref"] == "R5"
            else [
                "2.2 kΩ",
                "50 kΩ 초과",
                "[pull-spec]",
                "/UEXT_SCL" if row["ref"] == "R26" else "/UEXT_SDA",
            ]
        )
        check(
            all(token in r["answer"] for token in [*required, "[" + row["ref"] + "]"]),
            "claims",
        )
    for q in saved["abstentions"]:
        r = call("/api/graphrag", {"question": q})
        check(
            r["status"] == "abstained" and not r["generated"] and not r["citations"],
            "unexpected answer",
        )
    print("PASS · live service 15 generated, 12 abstained", counts)
    return prior


def dc_check(call, use_model):
    check(len(call("/api/dc/circuits")) == 5, "DC catalog")
    endpoint = "/api/dc/diagnose"
    for values, key in [
        ((93, 1023, 0), "normal"),
        ((0, 0, 0), "supply_open"),
        ((1023, 1023, 1023), "ground_open"),
        ((0, 1023, 0), "R1_open"),
        ((1023, 1023, 0), "R2_open"),
        ((930, 1023, 0), "swap"),
    ]:
        # Only one workstation example needs the slower Qwen generation per rollout.
        if use_model and key != "R1_open":
            continue
        r = call(
            endpoint, {"readings": {f"A{i}": [v] * 6 for i, v in enumerate(values)}}
        )
        check(
            r["candidates"] == [key] and key in r["rag"]["citations"]["DC"],
            "DC evidence",
        )
        check(r["rag"]["generated"] == use_model, "DC generation mode")
    if not use_model:
        for value, probe in [(0, "A1"), (1023, "A2")]:
            r = call(endpoint, {"readings": {"A0": [value] * 6}})
            check(
                r["status"] == "ambiguous" and r["next_probe"]["node"] == probe,
                "DC ambiguity",
            )
        call(endpoint, {"readings": {"A0": [0] * 6}, "truth": "normal"}, 422)
    print(
        "PASS · DC Qwen, R1 evidence"
        if use_model
        else "PASS · authenticated DC 6 states, 2 ambiguities, rejects labels"
    )


def workstation(call, prior):
    dc_check(call, True)
    check(call("/api/health")["commit"] == os.environ["BUILD_SHA"], "release")
    for scenario, mode in [
        ("original", "within"),
        ("r5_22", "outside"),
        ("dual_fault", "within"),
    ]:
        report = call("/api/knowledge/evaluate", {"scenario": scenario, "load_ma": 3})[
            "report"
        ]
        check(report["pll"]["model"] == mode, "RC")
        if scenario == "dual_fault":
            check(
                len(report["comparison"]["pins"])
                == len(report["comparison"]["pads"])
                == 1
                and report["graph"]["conflicts"] == 0,
                "external crosscheck",
            )
    check(
        call("/api/graphrag", {"question": "R99 저항"})["status"] == "abstained",
        "unknown",
    )
    r = call("/api/graphrag", {"question": "R26 풀업 조건"})
    check(
        r["generated"]
        and r["path"] == ["U5.17", "/UEXT_SCL", "UEXT1.5"]
        and "50 kΩ 초과" in r["answer"],
        "model or evidence",
    )
    if prior is None:
        for q, value, source in [
            ("U5.16 풀업 저항", "/UEXT_SDA", "[pull-spec]"),
            ("R5 출하 공지", "22 Ω", "[notice]"),
        ]:
            sample = call("/api/graphrag", {"question": q})
            check(
                sample["generated"]
                and value in sample["answer"]
                and source in sample["answer"],
                "missing claim",
            )
        print("PASS · R27 via U5.16 and R5 shipping notice")
    history = call("/api/knowledge/history")
    if prior is None:
        saved = call(
            "/api/knowledge/save",
            {
                "seq": history["seq"],
                "inputs": {"scenario": "dual_fault"},
                "label": "CI",
            },
        )
        prior = {"head": saved["head"], "digest": saved["graph_sha256"]}
        call(
            "/api/knowledge/save",
            {"seq": history["seq"], "inputs": {}, "label": "stale"},
            409,
        )
    check(call("/api/knowledge/history")["head"] == prior["head"], "head persisted")
    check(
        call("/api/knowledge/review/" + prior["head"])["graph_sha256"]
        == prior["digest"],
        "graph persisted",
    )
    print("PASS · release, RC, double fault, SQLite head and graph, Qwen", r["status"])
    return prior


def team(call, prior):
    call("/ready")
    call("/catalog", status=401)
    for path in ["/dc.html", "/dc.js", "/dc.css", "/api/dc/circuits"]:
        call(path, status=401)
    call("/api/dc/diagnose", {"readings": {"A0": [0] * 6}}, 401)
    if prior is None:
        login = {
            "org": "buildset",
            "handle": "lead",
            "password": secrets.token_urlsafe(25),
        }
        call("/login", dict(login, ticket=os.environ["TEST_INVITE"]))
        p = "/projects/" + call("/projects", {"label": "Test"})["id"]
        prior = {"login": login, "project": p, "runs": {}}
        for key in ["original", "r5_22", "dual_fault", "catalog"]:
            row = call(
                p + "/runs",
                {"label": key, "scenario": key, "load_ma": 3, "key": "rail"},
            )
            prior["runs"][key] = row
        call(p + "/runs/" + row["id"] + "/decision", {"outcome": "reviewed"}, 403)
    else:
        call("/login", prior["login"])
    dc_check(call, False)
    check(len(call("/catalog")) == 47, "catalog size")
    p = prior["project"]
    check(len(call(p + "/runs")) == 4, "team runs")
    for key, row in prior["runs"].items():
        result = call(p + "/runs/" + row["id"])
        digest = hashlib.sha256(
            json.dumps(
                result, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        check(row["sha"] == digest, "payload persisted")
        if key == "catalog":
            check(
                result["report"]["assembly"]["issues"][0]["ref"] == "R12",
                "production mismatch",
            )
    print("PASS · auth, catalog 47, R12, 4 PostgreSQL run hashes")
    return prior


if __name__ == "__main__":
    _, target, port, file = sys.argv
    state = Path(file)
    prior = json.loads(state.read_text()) if state.exists() else None
    data = {"team": team, "workstation": workstation, "questions": questions}[target](
        api(int(port)), prior
    )
    if prior is None:
        state.touch(mode=0o600, exist_ok=False)
        state.write_text(json.dumps(data))
