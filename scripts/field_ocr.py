"""Fixed independent word crops and automatic rail extraction. No model API."""

from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree as ET
import argparse, hashlib, io, json, subprocess, urllib.request
import pypdfium2 as pdf
from buildset import rails

ROOT = Path("raw/field")


def load(name):
    return json.loads(Path("data/field-" + name + ".json").read_text())


def sample(name, fetch=False):
    meta = load("ocr")[name]
    p = ROOT / (name + ".pdf")
    if not p.exists() and fetch:
        p.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(meta["url"], timeout=60) as r:
            b = r.read()
        if hashlib.sha256(b).hexdigest() != meta["sha256"]:
            raise ValueError("source replaced " + name)
        p.write_bytes(b)
    b = p.read_bytes()
    if hashlib.sha256(b).hexdigest() != meta["sha256"]:
        raise ValueError(name)
    return b


def words(data, n):
    raw = subprocess.check_output(
        ["pdftotext", "-bbox", "-f", str(n), "-l", str(n), "-", "-"],
        input=data,
        stderr=subprocess.DEVNULL,
    )
    return [
        (x.text, [float(x.get(k)) for k in ["xMin", "yMin", "xMax", "yMax"]])
        for x in ET.fromstring(raw).findall(".//{*}word")
    ]


def get_cells(tokens, row):
    y, lo, hi, *idx = row
    boxes = []
    for v in (lo, hi):
        cand = sorted(b for word, b in tokens if word == v and abs(b[1] - y) <= 6)
        boxes.append(
            cand[idx[0]]
            if idx and idx[0] < len(cand)
            else cand[0]
            if len(cand) == 1
            else None
        )
    return boxes


def png(page, b, pad=2):
    x, y, r, z = b
    w, h = page.get_size()
    with closing(
        page.render(
            scale=6,
            crop=(
                max(0, x - pad),
                max(0, h - z - pad),
                max(0, w - r - pad),
                max(0, y - pad),
            ),
        )
    ) as image:
        f = io.BytesIO()
        image.to_pil().save(f, format="PNG")
        return f.getvalue()


def evaluate(split, engine, fetch=False):
    def decode(p, b):
        return (
            engine.recognize(p, b)
            if hasattr(engine, "recognize")
            else engine.read(png(p, b))
        )

    report = {}
    for name, (n, *labels) in load(split).items():
        assert load("ocr")[name]["split"] == split
        data = sample(name, fetch)
        tokens = words(data, n)
        actual = engine.inspect(data, n)
        result = dict(page=n, rows=[], auto=[], extra=0)
        with closing(pdf.PdfDocument(data)) as doc:
            page = doc[n - 1]
            for r in actual:
                pair = [
                    engine.recognize(page, r["low_box"], 1.5)
                    if hasattr(engine, "recognize")
                    else decode(page, r["low_box"]),
                    decode(page, r["box"]),
                ]
                result["auto"].append(
                    dict(
                        text=r["quote"],
                        ocr=pair,
                        native=[r["low"], r["high"]],
                        y=round(r["box"][1], 2),
                    )
                )
            used = set()
            for row in labels:
                cells = get_cells(tokens, row)
                ocr = [decode(page, b) if b else None for b in cells]
                gold = row[1:3]
                match = [
                    i
                    for i, x in enumerate(result["auto"])
                    if i not in used
                    and abs(x["y"] - row[0]) <= 6
                    and x["native"] == gold
                ]
                if match:
                    used.add(match[0])
                result["rows"].append(
                    dict(
                        y=row[0],
                        gold=gold,
                        ocr=ocr,
                        correct=sum(x == y for x, y in zip(gold, ocr)),
                        layout=bool(match),
                        complete=bool(
                            match and result["auto"][match[0]]["ocr"] == gold
                        ),
                    )
                )
            result["extra"] = len(actual) - len(used)
        report[name] = result
    rows = [r for doc in report.values() for r in doc["rows"]]
    return dict(
        summary=dict(
            docs=len(report),
            rows=len(rows),
            cells=2 * len(rows),
            **{k: sum(r[k] for r in rows) for k in ["correct", "layout", "complete"]},
            extra=sum(d["extra"] for d in report.values()),
        ),
        docs=report,
    )


def previous():
    import types

    old = types.ModuleType("buildset.baseline")
    old.__package__ = "buildset"
    sha = "599ce285c8ac18a1fac3927adf7936044985a874"
    src = subprocess.check_output(["git", "show", sha + ":buildset/rails.py"])
    exec(compile(src, "rails-v4", "exec"), vars(old))
    return old


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("split", choices=["dev", "hold", "confirm"])
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    print(
        json.dumps(
            {
                k: evaluate(args.split, e, args.fetch)
                for k, e in [("prior", previous()), ("current", rails)]
            },
            indent=1,
        )
    )
