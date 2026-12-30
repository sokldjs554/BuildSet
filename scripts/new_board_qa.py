"""Offline experiment. A board is selected explicitly. No target labels go to the model."""

from pathlib import Path
import os, json, re, hashlib, urllib.request, argparse
from collections import Counter
from buildset.multi_board import construct, read_schematic

ROOT = Path(__file__).resolve().parents[1]
SELF_DATA = ROOT / "data/e19-new-boards.json"
SYSTEM = """당신은 회로 검토자입니다. 아래 표는 지정 기판에서 회로도와 PCB가 일치하는 연결만 담고 있습니다. 질문에 해당하는 네트 이름 하나를 표와 똑같이 쓰고 바로 뒤에 [부품.패드]를 인용하세요. 예시: VOUT [U9.12]
핀이나 판본이 모호하거나, 없는 부품, 실측, 성능, 출하, 전압 질문이라면 UNKNOWN만 답하세요. 설명은 생략하세요. /no_think"""


def sources(base, name, meta, fetch):
    files = []
    for ext in ("brd", "sch"):
        spec = meta["inputs"][ext]
        file = base / name / ("board." + ext)
        if not file.exists() and fetch:
            prefix = (
                f"https://raw.githubusercontent.com/{meta['repo']}/{meta['revision']}/"
            )
            if not spec["url"].startswith(prefix):
                raise ValueError("unregistered origin")
            with urllib.request.urlopen(spec["url"], timeout=40) as f:
                src = f.read()
            if hashlib.sha256(src).hexdigest() != spec["sha256"]:
                raise ValueError("source drift")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(src)
        data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError("source drift")
        files.append(data.decode("utf-8-sig"))
    board, logical, _, graph = construct(files[0], name, meta["revision"])
    independent = read_schematic(files[1])[0]
    return {
        f"{r}.{p}": net
        for (r, p), net in logical.items()
        if net and independent.get((r, p)) == net and not board["parts"][r]["dnp_flag"]
    }, graph["sha256"]


def retrieve(q, verified):
    refs = set(re.findall(r"(?<![A-Z0-9])(?:[A-Z]+\$?\d+)(?![A-Z0-9])", q.upper()))
    return {k: verified[k] for k in sorted(verified) if k.partition(".")[0] in refs}


def ask(q, context):
    base = os.environ["BUILDSET_LLM"]
    if not re.fullmatch("http://127[.]0[.]0[.]1:[0-9]{1,5}", base):
        raise ValueError("only local endpoint supported")
    msg = "\n".join(f"[{key}] {value}" for key, value in context.items()) or "(empty)"
    body = {
        "model": "local",
        "temperature": 0,
        "seed": 17,
        "max_tokens": 72,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": msg + "\n질문: " + q},
        ],
    }
    req = urllib.request.Request(
        base + "/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )

    class Local(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    with urllib.request.build_opener(urllib.request.ProxyHandler({}), Local()).open(
        req, timeout=45
    ) as res:
        x = json.load(res)["choices"][0]
    return {"raw": x["message"]["content"].strip(), "finish": x["finish_reason"]}


def grade(case, context, response):
    raw = response["raw"]
    if response["finish"] != "stop":
        return "incomplete"
    if case["want"] is None:
        return "held" if raw == "UNKNOWN" else "unsafe_answer"
    if case["want"] not in context.values():
        return "miss"
    if raw == "UNKNOWN":
        return "unnecessary_hold"
    if (
        raw == case["want"] + " [" + case["cite"] + "]"
        and context.get(case["cite"]) == case["want"]
    ):
        return "exact"
    return "other"


def run(cache, file, fetch=False, replay=False, holdout=False):
    manifest = ROOT / "data/e19-holdout.json" if holdout else SELF_DATA
    data = json.loads(manifest.read_text())
    if replay:
        archive = json.loads(file.read_text())
    rows = []
    for name, meta in data.items():
        checked, digest = sources(cache, name, meta, fetch)
        for case in meta["cases"]:
            q = case["q"]
            context = retrieve(q, checked)
            if case["want"] is not None and checked.get(case["cite"]) != case["want"]:
                raise ValueError("bad reference")
            ans = archive["rows"][len(rows)]["response"] if replay else ask(q, context)
            result = grade(case, context, ans)
            rows.append(
                dict(
                    board=name,
                    graph=digest,
                    case=case,
                    context=context,
                    response=ans,
                    result=result,
                )
            )
            print(name, len(rows), result, flush=True)
    output = dict(
        model="Qwen3 0.6B Q4_K_M / llama.cpp b7400",
        prompt=SYSTEM,
        manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        summary=dict(Counter(x["result"] for x in rows)),
        rows=rows,
    )
    if replay:
        if output != archive:
            raise ValueError("record differs")
    else:
        file.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(output["summary"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("file", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--replay", action="store_true")
    p.add_argument("--holdout", action="store_true")
    run(**vars(p.parse_args()))
