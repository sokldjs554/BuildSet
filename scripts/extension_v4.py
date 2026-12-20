"""Reproducible KiCad, retrieval and supply evidence experiments on public documents."""

import hashlib, json, sys, subprocess, urllib.request, re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from buildset.hierarchy import resolve, evidence, exact_candidate
from buildset.rails import inspect
from buildset.supply import supply_range
from scripts.deep_inputs import source

root = Path("raw/new")
manifest = json.loads(Path("data/extension-v4.json").read_text())


def fetch(download):
    for key, (url, h) in manifest.items():
        path = root / key
        if not path.exists() and download:
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=50) as res:
                blob = res.read()
            assert hashlib.sha256(blob).hexdigest() == h
            path.write_bytes(blob)
        if hashlib.sha256(path.read_bytes()).hexdigest() != h:
            raise ValueError(key)


def rank(parts, xml):
    import torch
    import numpy as np
    from transformers import (
        AutoTokenizer,
        AutoModel,
        AutoModelForSequenceClassification,
    )
    from rank_bm25 import BM25Okapi

    torch.set_num_threads(2)
    tk = AutoTokenizer.from_pretrained("raw/models/dense", local_files_only=True)
    encoder = AutoModel.from_pretrained(
        "raw/models/dense", local_files_only=True
    ).eval()
    tok = AutoTokenizer.from_pretrained("raw/models/cross", local_files_only=True)
    cross = AutoModelForSequenceClassification.from_pretrained(
        "raw/models/cross", local_files_only=True
    ).eval()

    @torch.inference_mode()
    def embed(texts):
        b = tk(texts, padding=True, truncation=True, max_length=96, return_tensors="pt")
        return torch.nn.functional.normalize(
            (encoder(**b).last_hidden_state * b.attention_mask[..., None]).sum(1), dim=1
        ).numpy()

    docs = [r for r in parts if r["source"]]
    refs = [r["ref"] for r in docs]
    corpus = [
        r["ref"] + " " + r["source"]["value"] + " " + " ".join(r["nets"]) for r in docs
    ]
    bm = BM25Okapi([s.lower().split() for s in corpus])
    matrix = np.concatenate(
        [embed(corpus[i : i + 32]) for i in range(0, len(corpus), 32)]
    )
    nets = [
        {n.get("ref") for n in net.findall("node")} for net in xml.findall("nets/net")
    ]
    records = []
    for ref in sorted(
        c.get("ref")
        for c in xml.findall("components/comp")
        if re.fullmatch(r"R[0-9]+", c.get("ref"))
    ):
        q = f"Which components share a net with {ref} ?"
        gold = set().union(*(net for net in nets if ref in net)) - {ref}
        sparse = bm.get_scores(q.lower().split())
        dense = matrix @ embed([q])[0]
        hybrid = sparse / max(1, sparse.max()) + dense
        top = np.argsort(-hybrid)[:10]
        with torch.inference_mode():
            b = tok(
                [q] * len(top),
                [corpus[i] for i in top],
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors="pt",
            )
            scores = cross(**b).logits.flatten().numpy()
        order = [refs[i] for i in top[np.argsort(-scores)]]
        g = evidence(dict(parts=parts), q)
        got = (
            {x["ref"] for x in g["links"] if not x["review"]}
            if g.get("anchor", {}).get("source")
            else set()
        )
        observation = set(g.get("board_observation", []))
        seed = next((p for p in parts if p["ref"] == ref), None)
        direct = (
            {
                p["ref"]
                for p in parts
                if p is not seed and p["ref"] and set(p["nets"]) & set(seed["nets"])
            }
            if seed
            else set()
        )
        # Top 1 is the reference lookup, not the multi-document answer.
        records.append(
            dict(
                ref=ref,
                bm25=refs[int(sparse.argmax())],
                dense=refs[int(dense.argmax())],
                hybrid=refs[top[0]],
                cross=order[0],
                rerank=exact_candidate(q, order),
                gold_count=len(gold),
                flat_hits=len((set(order) - {ref}) & gold)
                if len(order) <= 3
                else len(set([x for x in order if x != ref][:3]) & gold),
                graph_hits=len(set(sorted(observation)[:3]) & gold),
                available=min(len(gold), 3),
                flat_exact=set(order[:3]) - {ref} == gold,
                graph_exact=got == gold and g["decision"] == "observed",
                review=g["decision"] == "review",
                pcb_exact=observation == gold and bool(g.get("anchor")),
                scan_exact=direct == gold,
                missing=sorted(gold - observation),
                extra=sorted(observation - gold),
            )
        )
    return dict(
        queries=len(records),
        top1={
            k: sum(r[k] == r["ref"] for r in records)
            for k in ("bm25", "dense", "hybrid", "cross", "rerank")
        },
        **{
            k: sum(r[k] for r in records)
            for k in ("flat_exact", "graph_exact", "review", "pcb_exact", "scan_exact")
        },
        trials=records,
    )


def designs(models):
    results = {}
    for key in sorted(manifest):
        if "/" not in key or not key.endswith(".kicad_pcb"):
            continue
        p = root / key
        files = {
            Path(x).name: (root / x).read_bytes()
            for x in manifest
            if Path(x).parent == Path(key).parent
        }
        r = resolve(p.stem, files)
        out = results[p.stem] = dict(
            sheets=r["sheets"],
            pcb=len(r["parts"]),
            root_only=sum(
                bool(x["source"]) and x["path"].count("/") == 1 for x in r["parts"]
            ),
            linked=sum(bool(x["source"]) for x in r["parts"]),
            held=dict(Counter(x["review"] for x in r["parts"] if x["review"])),
        )
        dest = root / (p.stem + ".xml")
        rc = subprocess.run(
            [
                "kicad-cli",
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "-o",
                dest,
                p.with_suffix(".kicad_sch"),
            ],
            capture_output=True,
            timeout=40,
        )
        if rc.returncode:
            out["reference"] = "CLI load failed"
            continue
        xml = ET.parse(dest)
        expected = {
            (c.get("ref"), c.find("sheetpath").get("tstamps") + x)
            for c in xml.findall("components/comp")
            for x in c.findtext("tstamps", "").split()
        }
        out["unconfirmed"] = [
            x["ref"]
            for x in r["parts"]
            if x["source"] and (x["ref"], x["path"]) not in expected
        ]
        if models:
            out["search"] = rank(r["parts"], xml)
    return results


# Page and rough y positions transcribed from the rendered table layout.
CASES = {
    "ads1115": (4, [(417, "2", "5.5")]),
    "mcp": (5, [(159, "2.7", "5.5")]),
    "sn74lvc1g08": (5, [(112, "1.65", "5.5")]),
    "txs0108e": (6, [(127, "1.4", "3.6"), (141, "1.65", "5.5")]),
    "ina219": (4, []),
    "nxp": (6, []),
    "sht": (6, [(241, "2.15", "5.5")]),
    "ads1015": (4, [(417, "2", "5.5")]),
    "sn74lvc1g32": (6, [(125, "1.65", "5.5")]),
    "txs0102": (5, [(121, "1.65", "3.6"), (135, "2.3", "5.5")]),
}


def bbox(data, n, y, value):
    # Independent text engine proxy for the glyph rectangle, not human cell IoU.
    buf = subprocess.check_output(
        ["pdftotext", "-bbox", "-f", str(n), "-l", str(n), "-", "-"], input=data
    )
    matches = [
        w
        for w in ET.fromstring(buf).iter()
        if w.tag.endswith("}word")
        and w.text == value
        and abs(float(w.get("yMin")) - y) < 5
    ]
    if len(matches) != 1:
        return None
    return [float(matches[0].get(k)) for k in ("xMin", "yMin", "xMax", "yMax")]


def iou(a, b):
    if not b:
        return None
    u, v, x, y = a
    s, t, z, w = b
    inter = max(0, min(x, z) - max(u, s)) * max(0, min(y, w) - max(v, t))
    return round(inter / ((x - u) * (y - v) + (z - s) * (w - t) - inter), 4)


def measure_pdf():
    report = {}
    for name, (n, expected) in CASES.items():
        data = (
            source("sht.pdf", "--fetch" in sys.argv).read_bytes()
            if name == "sht"
            else (root / (name + ".pdf")).read_bytes()
        )
        baseline = supply_range(data, n)
        found = inspect(data, n, True)
        probes = {
            str(p): [x["ocr"] for x in inspect(data, n, True, pad=p)]
            for p in (1, 1.5, 2.5, 3, 3.5, 4)
        }
        probes["2"] = [x["ocr"] for x in found]
        report[name] = dict(
            page=n,
            expected=expected,
            baseline=baseline["status"],
            rows=found,
            probes=probes,
            exact=[(r["low"], r["high"]) for r in found] == [v[1:] for v in expected],
            highlight_iou=[
                iou(r["highlight"], bbox(data, n, y, hi))
                for r, (y, lo, hi) in zip(found, expected)
            ],
            iou=[
                iou(r["box"], bbox(data, n, y, hi))
                for r, (y, lo, hi) in zip(found, expected)
            ],
        )
    return report


def revision():
    from fastapi.testclient import TestClient
    from buildset.api import app
    from scripts.prepare import raw

    project = "GateMateA1-EVB_Rev_B"
    files = dict(
        schematic=(root / (project + ".kicad_sch")).read_bytes(),
        pcb=(root / (project + ".kicad_pcb")).read_bytes(),
        bom=raw("gateBcsv"),
        datasheet=raw("g3"),
    )
    res = TestClient(app).post(
        "/api/analyze",
        files={k: (k, b) for k, b in files.items()},
        data=dict(
            binding=json.dumps(
                dict(json.load(open("data/binding.json")), project=project)
            )
        ),
    )
    res.raise_for_status()
    return res.json()


if __name__ == "__main__":
    fetch("--fetch" in sys.argv)
    result = dict(
        kicad=subprocess.check_output(["kicad-cli", "version"], text=True).strip(),
        boards=designs("--models" in sys.argv),
        pdf=measure_pdf(),
        revision=revision(),
    )
    (root / "results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    )
