"""Replay on a clean checkout. No upload or telemetry. Stdlib only on the operator host."""

import argparse, hashlib, http.client, json, platform, re, subprocess, sys, time
from pathlib import Path
from datetime import datetime, timezone


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def checkout():
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    need(re.fullmatch("[0-9a-f]{40}", sha), "checkout")
    need(
        not subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=no"]
        ),
        "modified-checkout",
    )
    return sha


def sample():
    return json.loads(Path("data/supplier-sample.json").read_text())


def summarize(result):
    expected = json.loads(Path("reports/field-production.json").read_text())
    for key in ("notes", "reasons", "reviews"):
        need(result[key] == expected[key], "supplier-trace")
    return {row["ref"]: row["reason"] for row in result["reviews"]}


def external():
    from buildset.hierarchy import resolve, evidence
    from buildset.supplier import compare
    from scripts.reproduce import materialize

    files = {}
    for name, (url, digest) in json.loads(
        Path("data/extension-v4.json").read_text()
    ).items():
        if name.startswith("multichannel/"):
            root = Path("raw/new")
            materialize(root, name, dict(url=url, sha256=digest), True)
            files[Path(name).name] = (root / name).read_bytes()
    need(len(files) == 3, "ki-input")
    r = resolve("multichannel_mixer", files)
    a = evidence(r, "R1")
    need(a["decision"] == "observed" and a["scope"] == "linked", "anchor")
    need(evidence(r, "R1 R2") == dict(decision="review", links=[]), "ambiguous")
    cases = sample()
    findings = summarize(compare(**cases))
    cases["placements"].append(cases["placements"][0])
    need(compare(**cases)["reviews"][0]["reason"] == "unresolved_identity", "duplicate")
    return dict(
        sheets=r["sheets"],
        linked=sum(not p["review"] for p in r["parts"]),
        pcb=len(r["parts"]),
        neighbours=len(a["board_observation"]),
        ambiguous_held=True,
        duplicates_held=True,
        supplier=findings,
    )


def fixture():
    """Tiny synthetic PDF. Does not require vendor downloads in a private network."""
    text = b"".join(
        f"BT /F1 12 Tf {x} {y} Td ({s}) Tj ET\n".encode()
        for x, y, s in [
            (40, 710, "Recommended Operating Conditions"),
            (300, 680, "MIN"),
            (395, 680, "MAX"),
            (490, 680, "UNIT"),
            (40, 650, "V+ Supply voltage"),
            (300, 650, "1.4"),
            (395, 650, "3.6"),
            (499, 650, "V"),
        ]
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(text) + text + b"endstream",
    ]
    doc = b"%PDF-1.4\n"
    table = b"xref\n0 6\n0000000000 65535 f \n"
    for i, obj in enumerate(objects, 1):
        table += b"%010d 00000 n \n" % len(doc)
        doc += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    return (
        doc
        + table
        + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % len(doc)
    )


def service(port, sha):
    def call(path, payload=None, status=200):
        pdf = isinstance(payload, bytes)
        body = payload if pdf or payload is None else json.dumps(payload).encode()
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=40)
        try:
            c.request(
                "GET" if body is None else "POST",
                "/api/" + path,
                body,
                {"Content-Type": "application/pdf" if pdf else "application/json"},
            )
            response = c.getresponse()
            need(
                response.status == status,
                "http-" + path.split("?")[0] + "-" + str(response.status),
            )
            return json.loads(response.read(2_000_000))
        finally:
            c.close()

    def health():
        h = call("health")
        need(h["status"] == "ok" and h["commit"] == sha, "health-sha")

    health()
    event = call("check", {"state": {"supply": 2.2}})["voltage_event"]
    bundle = dict(scopes=["Meower-V1/order-2025-05-24"] * 3, **sample())
    findings = summarize(call("supplier", bundle))
    bundle["scopes"][1] = "another-order"
    call("supplier", bundle, 422)
    pdf = fixture()
    doc = call("documents/pdf?rails=true&ocr=true", pdf)
    need(doc["digest"] == hashlib.sha256(pdf).hexdigest(), "digest")
    (row,) = doc["observations"]["rail_evidence"]
    need(row["reading"] == "match" and row["condition"] == "check_notes", "reading")
    health()
    return dict(
        events=event["events"],
        locations=len(event["conflicts"]),
        supplier=findings,
        rejected_scope=True,
        ocr=[row["low_ocr"], row["ocr"]],
        health_sha=True,
    )


def validate(report, sha, mode):
    need(
        report["mode"] == mode and report["commit"] == sha and report["passed"] is True,
        "wrong-report",
    )
    expected = dict(
        supplier={
            "D11": "check_package_drawing",
            "L1": "code_conflict_check_standard",
            "LED2": "dimension_conflict",
        }
    )
    if mode == "external":
        expected.update(
            sheets=5,
            linked=114,
            pcb=114,
            neighbours=13,
            ambiguous_held=True,
            duplicates_held=True,
        )
    else:
        expected.update(
            events=1,
            locations=4,
            rejected_scope=True,
            ocr=["1.4", "3.6"],
            health_sha=True,
        )
        if mode == "eks":
            expected.update(endpoint_match=True, rollout_ready=True, image_match=True)
    need(
        json.dumps(report["checks"], sort_keys=True)
        == json.dumps(expected, sort_keys=True),
        "unexpected-result",
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("external", "service", "eks"))
    p.add_argument("--port", type=int)
    p.add_argument("--verify", type=Path)
    for key in ("context", "namespace", "region", "cluster", "image"):
        p.add_argument("--" + key)
    args = p.parse_args()
    sha = checkout()
    if args.verify:
        validate(json.loads(args.verify.read_text()), sha, args.mode)
        print(
            "PASS · returned fields and release match. Confirm origin with the operator separately."
        )
        return
    started = time.monotonic()
    report = dict(
        mode=args.mode,
        commit=sha,
        os=platform.system(),
        arch=platform.machine(),
        python=platform.python_version(),
        utc=datetime.now(timezone.utc).isoformat(),
        passed=False,
    )
    try:
        if args.mode == "external":
            result = external()
        elif args.mode == "service":
            need(args.port and 0 < args.port < 65536, "port")
            result = service(args.port, sha)
        else:
            from scripts.field_eks import run

            result = run(args, sha, service)
        report.update(checks=result, passed=True)
        validate(report, sha, args.mode)
    except Exception as e:
        report["passed"] = False
        # Do not export paths, provider messages, location or credentials.
        report["error"] = type(e).__name__
        if isinstance(e, ValueError) and str(e) in {
            "health-sha",
            "endpoint",
            "context",
            "rollout",
            "image",
            "forward",
            "reading",
            "unexpected-result",
            "parameters",
            "kube-transport",
        }:
            report["step"] = str(e)
    report["seconds"] = round(time.monotonic() - started, 3)
    name = Path(
        "buildset-"
        + args.mode
        + "-"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        + ".json"
    )
    with name.open("x") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("PASS" if report["passed"] else "FAIL", name)
    return int(not report["passed"])


if __name__ == "__main__":
    sys.exit(main())
