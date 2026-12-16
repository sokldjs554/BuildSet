"""Exact supporting set evaluation on a small, disclosed development set."""

import json, time, resource
from pathlib import Path
import numpy as np, torch
from transformers import AutoTokenizer, AutoModel, AutoModelForSequenceClassification
from buildset.evidence import Index, tokenize

questions = [
    ("R26 풀업 조건", ["R26", "pull-spec"]),
    ("R27 SDA", ["R27"]),
    ("R5 출하 수정", ["R5", "notice"]),
    ("U2 supply voltage", ["flash-U2", "operating", "absolute"]),
    ("U3 VCC3V3", ["flash-U3", "operating", "absolute"]),
    ("C26 패키지 변경", ["gg2pcb", "gfixpcb"]),
    ("TXB0108 external pullup", ["pull-spec"]),
    ("W25Q32JWSSIQ absolute maximum", ["absolute"]),
    ("R26 R27", ["R26", "R27"]),
    ("U6", ["U6"]),
]


def run():
    torch.set_num_threads(3)
    idx = Index(json.load(open("web/facts.json")))
    corpus = [d["text"] for d in idx.docs.values()]
    tk = AutoTokenizer.from_pretrained("raw/models/dense")
    encoder = AutoModel.from_pretrained("raw/models/dense").eval()
    cross = AutoModelForSequenceClassification.from_pretrained(
        "raw/models/cross"
    ).eval()
    tok = AutoTokenizer.from_pretrained("raw/models/cross")

    def encode(texts):
        batch = tk(texts, padding=True, truncation=True, return_tensors="pt")
        with torch.inference_mode():
            return torch.nn.functional.normalize(
                (
                    encoder(**batch).last_hidden_state * batch.attention_mask[..., None]
                ).sum(1),
                dim=1,
            )

    matrix = encode(corpus)
    logs = []
    for q, expected in questions:
        start = time.perf_counter()
        d = (matrix @ encode([q])[0]).numpy()
        bm = idx.bm.get_scores(tokenize(q))
        hybrid = d + bm / max(1, bm.max())
        top = np.argsort(-hybrid)[:10]
        ctx = tok(
            [q] * len(top),
            [corpus[i] for i in top],
            padding=True,
            truncation=True,
            return_tensors="pt",
        )
        with torch.inference_mode():
            scores = cross(**ctx).logits.flatten().numpy()
        # Preserve part identifiers and combine independently scaled sparse and semantic scores.
        exact = np.array(
            [
                sum(
                    w in tokenize(corpus[i])
                    for w in tokenize(q)
                    if any(c.isdigit() for c in w)
                )
                for i in top
            ]
        )
        blended = (
            hybrid[top] + 0.2 * (scores - scores.mean()) / (scores.std() + 1e-9) + exact
        )
        methods = {
            "BM25": np.argsort(-bm),
            "MiniLM": np.argsort(-d),
            "Hybrid": top,
            "CrossEncoder": top[np.argsort(-scores)],
            "HybridCrossExact": top[np.argsort(-blended)],
        }
        row = {k: [idx.ids[i] for i in v[:5]] for k, v in methods.items()}
        for flag in [True, False]:
            row["Graph" if flag else "Flat"] = [
                d["id"] for d in idx.search(q, graph=flag, preserve=False)["hits"]
            ]
        row["GraphExplicit"] = [h["id"] for h in idx.search(q)["hits"]]
        logs.append(
            dict(
                q=q,
                expected=expected,
                ranks=row,
                wall_ms=round((time.perf_counter() - start) * 1000, 3),
            )
        )
    summary = {}
    for k in logs[0]["ranks"]:
        counts = []
        for entry in logs:
            gold = set(entry["expected"])
            out = entry["ranks"][k]
            counts.append(
                [
                    len(gold & set(out)) / len(gold),
                    int(gold <= set(out[:3])),
                    max([1 / (i + 1) for i, x in enumerate(out) if x in gold] or [0]),
                ]
            )
        summary[k] = dict(
            zip(["recall5", "bundle3", "mrr5"], np.mean(counts, axis=0).round(4))
        )
    print(summary)
    Path("reports/retrieval.json").write_text(
        json.dumps(
            dict(
                logs=logs,
                summary=summary,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    run()
