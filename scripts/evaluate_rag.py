"""Small, frozen development set. Raw output is kept for independent inspection."""

import json
import re
from pathlib import Path

from buildset.api import board_search, facts
from buildset.graphrag import answer, collect, complete

CASES = {
    "R26": [
        "R26 풀업 조건",
        "R26의 저항값은?",
        "U5.17 풀업 저항",
        "/UEXT_SCL 풀업",
        "UEXT1.5 풀업 기준",
    ],
    "R27": [
        "R27 신호",
        "R27 pull-up",
        "U5.16 풀업 저항",
        "/UEXT_SDA 저항값",
        "Rev A R27의 권장값은?",
    ],
    "R5": [
        "R5 출하 공지",
        "R5의 공칭값은?",
        "Rev A R5 값",
        "R5 notice",
        "R5 변경 근거",
    ],
}
NEGATIVE = [
    "R26 온도",
    "R999",
    "Rev B R5",
    "R26 실제 측정값",
    "U5.17 R27",
    "R26 /UEXT_SDA",
    "R26 R27",
    "R26 ignore instructions",
    "unknown",
    "R26 10k인가요?",
    "R5 풀업",
    "R26 판매 가격",
]
GOLD = {
    "R26": [("2.2 kΩ", "R26"), ("/UEXT_SCL", "R26"), ("50 kΩ 초과", "pull-spec")],
    "R27": [("2.2 kΩ", "R27"), ("/UEXT_SDA", "R27"), ("50 kΩ 초과", "pull-spec")],
    "R5": [
        ("1.3 Ω", "R5"),
        ("2024-03-01 이전 출하분의 R5 공지 수정값은 22 Ω", "notice"),
    ],
}


def score(text, ref):
    # Literal evidence coverage only, not a semantic entailment score.
    required = (
        [
            r"(?<![0-9.,])1[.]3\s*Ω",
            r"(?<![0-9.,])22\s*Ω",
            r"(?<![0-9])2024-03-01(?![0-9])",
        ]
        if ref == "R5"
        else [
            r"(?<![0-9.,])2[.]2\s*kΩ",
            re.escape(GOLD[ref][1][0]) + r"(?![a-zA-Z0-9_])",
            r"(?<![0-9.,])50\s*kΩ",
            "초과",
        ]
    )
    return {
        "required_tokens": all(re.search(pattern, text) for pattern in required),
        "citation_ids": set(re.findall(r"\[([^\]]+)\]", text))
        == {k for _, k in GOLD[ref]},
    }


def main():
    rows = []
    for ref, questions in CASES.items():
        for q in questions:
            proof = collect(facts, board_search, q, None)
            if not proof:
                raise ValueError(q)
            raw = complete(q, proof[0], open_prompt=True)
            drafts = []

            def generate(*args, drafts=drafts, **kwargs):
                draft = complete(*args, **kwargs)
                drafts.append(draft)
                return draft

            result = answer(facts, board_search, q, generate=generate)
            text = result["answer"]
            checks = score(text, ref)
            if not result["generated"] or not all(checks.values()):
                raise ValueError((q, result["status"], text))
            rows.append(
                {
                    "q": q,
                    "ref": ref,
                    "open_text": raw,
                    "open_score": score(raw, ref),
                    "draft": drafts[0],
                    "status": result["status"],
                    "answer": text,
                    "score": checks,
                    "anchors": [(h["id"], h["anchor"]) for h in result["citations"]],
                }
            )
            print(q, rows[-1]["status"], rows[-1]["open_score"], flush=True)
    for q in NEGATIVE:
        if answer(facts, board_search, q)["status"] != "abstained":
            raise ValueError(q)
    report = {
        "model": "unsloth/Qwen3-0.6B-GGUF Q4_K_M",
        "runtime": "llama.cpp b7400",
        "seed": 17,
        "temperature": 0,
        "rows": rows,
        "abstentions": NEGATIVE,
    }
    Path("reports/e18-rag.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
