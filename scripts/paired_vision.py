"""Opt-in paired reading of the 16 frozen public crops. Run from the repo root."""

import argparse
import base64
import getpass
import hashlib
import http.client
import json
import os
import re
import ssl
import sys
import time
import warnings
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit

from scripts.deep_inputs import manifest, source

FROZEN = Path("data/paired")
BASELINE = Path("reports/deep/vision.json")
DIGEST = "dbf686359b9d88ddc02e1bc920f413cb49925737b835d6c962ccaefe5fb8e375"
LEDGER = Path("raw/paired-v1")
PROMPTS = {
    "row": "Return only the maximum operating supply voltage in volts, as a number.",
    "cell": "Transcribe only the number exactly as printed. Preserve the sign and decimal point.",
}
# Host, path, model, credential, tenths of a microdollar per input/output token.
MODELS = {
    "openai": (
        "api.openai.com",
        "/v1/responses",
        "gpt-4.1-mini-2025-04-14",
        "OPENAI_API_KEY",
        4,
        16,
    ),
    "anthropic": (
        "api.anthropic.com",
        "/v1/messages",
        "claude-haiku-4-5-20251001",
        "ANTHROPIC_API_KEY",
        10,
        50,
    ),
}
INPUT_RESERVE, OUTPUT_LIMIT = 4096, 64
USD = 10_000_000
LIMIT = USD


def configure_tls():
    # Only the CLI opts into native macOS TLS. No global Python installation changes.
    if sys.platform == "darwin":
        try:
            import truststore
        except ImportError:
            raise RuntimeError(
                "Run bash scripts/run_paired.sh to install macOS TLS support."
            ) from None
        truststore.inject_into_ssl()


def check_hosts():
    """TLS handshakes only, before prompting for keys or recording paid attempts."""
    for host, *_ in MODELS.values():
        conn = http.client.HTTPSConnection(host, timeout=15)
        try:
            conn.connect()
        except OSError as exc:
            raise RuntimeError(
                f"{host} TLS connection failed ({type(exc).__name__}). No API request sent."
            ) from None
        finally:
            conn.close()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def original(doc, fetch):
    name = doc + ".pdf"
    try:
        return source(name, fetch=fetch).read_bytes()
    except URLError as exc:
        host = urlsplit(manifest[name]["url"]).hostname
        reason = (
            "certificate verification failed"
            if isinstance(exc.reason, ssl.SSLCertVerificationError)
            else f"HTTP {getattr(exc, 'code', type(exc.reason).__name__)}"
        )
        raise RuntimeError(f"{name} ({host}): {reason}. No API request sent.") from None


def crops(fetch=False, *, frozen=False):
    raw = BASELINE.read_bytes()
    if digest(raw) != DIGEST:
        raise ValueError("baseline mismatch")
    cases = []
    for item in json.loads(raw)["runs"]:
        if not item["gold"]:
            continue
        doc, page = item["doc"], item["page"]
        if not frozen:
            from buildset.readings import render_cell

            data = original(doc, fetch)
        for region in PROMPTS:
            if frozen:
                image = (FROZEN / f"{doc}-{region}.png").read_bytes()
            else:
                image = render_cell(data, page, item["layout"][region])
            reads = [x for x in item["reads"] if x["region"] == region]
            if len(reads) != 2 or {x["png"] for x in reads} != {digest(image)}:
                raise ValueError(f"image mismatch: {doc} {region}")
            cases.append(
                dict(
                    doc=doc,
                    page=page,
                    region=region,
                    png=digest(image),
                    gold=item["gold"][1],
                    image=image,
                    baseline={x["engine"]: x["exact"] for x in reads},
                )
            )
    if len(cases) != 16 or len({x["png"] for x in cases}) != 16:
        raise ValueError("unexpected image set")
    return cases


def price(provider, n_in=INPUT_RESERVE, n_out=OUTPUT_LIMIT):
    a, b = MODELS[provider][-2:]
    return n_in * a + n_out * b


def request(provider, case, key):
    host, path, model = MODELS[provider][:3]
    prompt = PROMPTS[case["region"]]
    image = base64.b64encode(case["image"]).decode("ascii")
    headers = {"Content-Type": "application/json"}
    body = dict(model=model, temperature=0)
    if provider == "openai":
        headers["Authorization"] = "Bearer " + key
        parts = [
            dict(
                type="input_image",
                image_url="data:image/png;base64," + image,
                detail="high",
            ),
            dict(type="input_text", text=prompt),
        ]
        body.update(
            store=False,
            max_output_tokens=OUTPUT_LIMIT,
            input=[dict(role="user", content=parts)],
        )
    else:
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        parts = [
            dict(
                type="image",
                source=dict(type="base64", media_type="image/png", data=image),
            ),
            dict(type="text", text=prompt),
        ]
        body.update(
            max_tokens=OUTPUT_LIMIT, messages=[dict(role="user", content=parts)]
        )
    conn = http.client.HTTPSConnection(host, timeout=45)
    try:
        conn.request("POST", path, json.dumps(body).encode(), headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{provider} HTTP {response.status}")
        return json.loads(response.read(262144))
    finally:
        conn.close()


def observation(provider, case, result, ms):
    if result["model"] != MODELS[provider][2]:
        raise ValueError("model mismatch")
    usage = result["usage"]
    a, b = usage["input_tokens"], usage["output_tokens"]
    if not all(type(n) is int and n >= 0 for n in (a, b)):
        raise ValueError("invalid usage")
    if provider == "openai":
        complete = result["status"] == "completed"
        texts = [
            c["text"]
            for m in result["output"]
            if m["type"] == "message"
            for c in m["content"]
            if c["type"] == "output_text"
        ]
    else:
        complete = result["stop_reason"] == "end_turn"
        texts = [c["text"] for c in result["content"] if c["type"] == "text"]
    text = texts[0].strip() if len(texts) == 1 else ""
    value = (
        text if complete and re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", text) else None
    )
    return dict(
        provider=provider,
        model=result["model"],
        doc=case["doc"],
        page=case["page"],
        region=case["region"],
        png=case["png"],
        value=value,
        exact=value == case["gold"],
        complete=complete,
        input_tokens=a,
        output_tokens=b,
        ms=ms,
        cost=price(provider, a, b),
    )


def read_keys(interactive):
    keys = {}
    for name, spec in MODELS.items():
        key = os.getenv(spec[3], "").strip()
        if not key and interactive and sys.stdin.isatty():
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass(spec[3] + " (hidden): ").strip()
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError(spec[3] + " missing or invalid")
        keys[name] = key
    if len(set(keys.values())) != 2:
        raise ValueError("distinct credentials required")
    return keys


def run(cases, live=False, interactive=False):
    work = [(p, c) for c in cases for p in MODELS]
    reserve = sum(price(p) for p, _ in work)
    if len(work) != 32 or reserve > LIMIT:
        raise ValueError("budget or count exceeded")
    print(f"{len(cases)} images, {len(work)} requests, planned USD {reserve / USD:.6f}")
    if not live:
        print("Offline check only. No API requests.")
        return
    LEDGER.mkdir(parents=True, exist_ok=True, mode=0o700)
    records, keys = [], None
    for provider, case in work:
        marker = LEDGER / (provider + "-" + case["png"] + ".started")
        saved = marker.with_suffix(".json")
        if saved.exists():
            row = json.loads(saved.read_text())
            if (row["provider"], row["png"], row["model"]) != (
                provider,
                case["png"],
                MODELS[provider][2],
            ):
                raise ValueError("stale record")
        else:
            if marker.exists():
                raise RuntimeError("unresolved attempt, automatic retry blocked")
            if keys is None:
                if interactive:
                    check_hosts()
                keys = read_keys(interactive)
            # O_EXCL and durable intent before charging, even on timeout or interruption.
            with marker.open("x") as f:
                f.write(MODELS[provider][2])
                f.flush()
                os.fsync(f.fileno())
            start = time.monotonic()
            try:
                result = request(provider, case, keys[provider])
                row = observation(
                    provider, case, result, round((time.monotonic() - start) * 1000)
                )
            except Exception as exc:
                reason = (
                    str(exc)
                    if type(exc) is RuntimeError
                    and re.fullmatch(r"(openai|anthropic) HTTP [0-9]{3}", str(exc))
                    else type(exc).__name__
                )
                raise RuntimeError(
                    f"{provider} stopped ({reason}), no automatic retry"
                ) from None
            with saved.open("x") as f:
                json.dump(row, f)
        records.append(row)
        if row["input_tokens"] > INPUT_RESERVE or row["output_tokens"] > OUTPUT_LIMIT:
            raise RuntimeError("token reserve exceeded, further requests blocked")
        print(len(records), provider, case["doc"], case["region"], flush=True)
    summary = {
        p: {
            region: sum(
                row["exact"]
                for row in records
                if row["provider"] == p and row["region"] == region
            )
            for region in PROMPTS
        }
        for p in MODELS
    }
    for p in ("ocr", "vlm"):
        summary[p] = {
            region: sum(c["baseline"][p] for c in cases if c["region"] == region)
            for region in PROMPTS
        }
    report = dict(
        baseline=DIGEST,
        exact_out_of_8=summary,
        estimated_usd=sum(row["cost"] for row in records) / USD,
        records=records,
    )
    (LEDGER / "comparison.json").write_text(json.dumps(report, indent=2))
    print(summary, report["estimated_usd"], LEDGER / "comparison.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--fetch", action="store_true", help="fetch missing public PDFs")
    cli.add_argument(
        "--live", action="store_true", help="send approved crops to both services"
    )
    cli.add_argument(
        "--interactive", action="store_true", help="allow hidden local terminal entry"
    )
    args = cli.parse_args()
    try:
        configure_tls()
        run(crops(args.fetch, frozen=not args.fetch), args.live, args.interactive)
    except (ValueError, RuntimeError, getpass.GetPassWarning) as error:
        sys.exit(str(error))
