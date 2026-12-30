"""Second pass on the same cases, with a two-row example. No tuning of scorer."""

import json
import sys
from pathlib import Path
import urllib.request
import os
import re
from scripts.bench_transfer import claims, valid, verify

SYSTEM = """회로 데이터를 한국어 두 문장으로 옮기세요. 입력은 제목, 값, 인용으로 이루어진 두 행입니다. 각 제목과 값과 인용을 그대로 한 번씩 사용합니다. 예시는 출력하지 마세요.
입력 예시
U7.2 전원망 | VDD33 | [pcb7]
ABC123 허용 전압 | 1.8~3.6 V | [doc7]
출력 예시
U7.2 전원망은 VDD33입니다. [pcb7]
ABC123 허용 전압은 1.8~3.6 V입니다. [doc7]
/no_think"""


def call(r):
    base = os.environ["BUILDSET_LLM"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", base):
        raise ValueError("local only")
    text = "\n".join(f"{c.subject} | {c.value} | [{c.source}]" for c in claims(r))
    body = dict(
        model="local",
        temperature=0,
        seed=17,
        max_tokens=192,
        messages=[
            dict(role="system", content=SYSTEM),
            dict(role="user", content=r["question"] + "\n" + text),
        ],
    )
    req = urllib.request.Request(
        base + "/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )

    class Direct(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    with urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct()).open(
        req, timeout=45
    ) as res:
        c = json.load(res)["choices"][0]
    d = c["message"]["content"]
    return dict(
        board=r["board"],
        question=r["question"],
        text=d,
        accepted=c["finish_reason"] == "stop" and valid(d, claims(r)),
    )


if __name__ == "__main__":
    samples = json.loads(Path(sys.argv[1]).read_text())["rows"]
    print(verify(samples), flush=True)
    out = Path(sys.argv[2])
    if "--replay" in sys.argv:
        results = json.loads(out.read_text())
        for row, s in zip(results, samples, strict=True):
            if (
                row["question"] != s["question"]
                or row["board"] != s["board"]
                or row["accepted"] != valid(row["text"], claims(s))
            ):
                raise ValueError("attempt mismatch")
    else:
        results = []
        for s in samples:
            results.append(call(s))
            print(len(results), results[-1]["accepted"], flush=True)
        out.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(sum(x["accepted"] for x in results), "/", len(samples))
