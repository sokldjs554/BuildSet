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


def workstation(call, prior):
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
    data = {"team": team, "workstation": workstation}[target](api(int(port)), prior)
    if prior is None:
        state.touch(mode=0o600, exist_ok=False)
        state.write_text(json.dumps(data))
