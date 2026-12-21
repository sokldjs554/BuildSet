"""Offline checks for published trial counts and links. --sources reads local pinned inputs only."""

import argparse
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from scripts.audit_final import audit
from buildset.supplier import compare

COHORTS = {
    "dev": ("dev", "dev-retest"),
    "hold": ("held-first", "held-retest"),
    "confirm": ("confirm-first", "confirm-retest"),
}


def read(path):
    return json.loads(Path(path).read_text())


def check(value, label):
    if not value:
        raise ValueError(label)


def relative_links():
    count = 0
    for path in [
        Path("README.md"),
        *Path("docs").rglob("*.md"),
        *Path("reports").rglob("*.md"),
        *Path("data").rglob("*.md"),
    ]:
        for url in re.findall(r"\]\(([^\s()]+)\)", path.read_text()):
            parsed = urlsplit(url)
            if not parsed.scheme and parsed.path:
                check((path.parent / unquote(parsed.path)).exists(), f"{path} -> {url}")
                count += 1
    return count


def recount(docs, labels):
    """Re-match observed rows one to one, including misses and extra detections."""
    check(docs.keys() == labels.keys(), "document split")
    score = dict(
        docs=len(docs), rows=0, cells=0, correct=0, layout=0, complete=0, extra=0
    )
    for key, (page, *expected) in labels.items():
        doc = docs[key]
        check(page == doc["page"] and len(doc["rows"]) == len(expected), key)
        unused = dict(enumerate(doc["auto"]))
        for (y, lo, hi, *_), row in zip(expected, doc["rows"], strict=True):
            pair = [lo, hi]
            check(row["gold"] == pair and row["y"] == y, key)
            hit = next(
                (
                    i
                    for i, r in unused.items()
                    if abs(r["y"] - y) <= 6 and r["native"] == pair
                ),
                None,
            )
            layout = hit is not None
            complete = layout and unused.pop(hit)["ocr"] == pair
            correct = sum(a == b for a, b in zip(row["ocr"], pair, strict=True))
            for field, value in dict(
                layout=layout, complete=complete, correct=correct
            ).items():
                check(row[field] == value, f"{key} {field}")
                score[field] += value
            score["rows"] += 1
            score["cells"] += 2
        check(len(unused) == doc["extra"], key)
        score["extra"] += len(unused)
    return score


def check_sources(split, labels, expected):
    from scripts import field_ocr as ocr

    actual = ocr.evaluate(split, ocr.rails)
    check(actual == expected, f"{split} retest, check local OCR versions")
    # Equal limits for two models can hide a column swap in a text-only score.
    matched = 0
    for key, (page, *rows) in labels.items():
        data = ocr.sample(key)
        tokens = ocr.words(data, page)
        candidates = ocr.rails.inspect(data, page)
        for row in rows:
            boxes = ocr.get_cells(tokens, row)
            check(all(boxes), key + " label box")

            def aligned(item):
                for field, word in zip(("low_box", "box"), boxes, strict=True):
                    x, y, r, b = item[field]
                    if not (
                        word[0] - 1 <= (x + r) / 2 <= word[2] + 1
                        and word[1] - 1 <= (y + b) / 2 <= word[3] + 1
                    ):
                        return False
                return True

            found = [r for r in candidates if aligned(r)]
            check(
                len(found) == 1 and [found[0]["low"], found[0]["high"]] == row[1:3],
                key + " unmatched column",
            )
            candidates.remove(found[0])
            matched += 1
        check(not candidates, key + " extra row")
    return matched


def verify(sources=False):
    if not __debug__:
        raise RuntimeError("audit requires Python assertions enabled")
    result = dict(links=relative_links(), boards=audit(), ocr={})
    manifest = read("data/field-ocr.json")
    hashes = [x["sha256"] for x in manifest.values() if x["sha256"]]
    check(len(hashes) == len(set(hashes)), "cross-split PDF reuse")
    for split, names in COHORTS.items():
        labels = read(f"data/field-{split}.json")
        check(
            set(labels)
            == {k for k, v in manifest.items() if v["split"] == split and v["sha256"]},
            split,
        )
        for name in names:
            report = read(f"reports/field-{name}.json")
            for method in ("prior", "current"):
                score = recount(report[method]["docs"], labels)
                check(score == report[method]["summary"], name + " " + method)
            result["ocr"][name] = score
        if sources:
            result["ocr"][name]["coordinate_pairs"] = check_sources(
                split, labels, report["current"]
            )
    production = read("reports/field-production.json")
    observed = compare(**read("data/supplier-sample.json"))
    check(
        all(production[k] == v for k, v in observed.items()),
        "normalized supplier results",
    )
    if sources:
        from scripts.field_supplier import inputs

        b, p, r = inputs()
        check(
            dict(
                bom_groups=len(b),
                placements=len(p),
                quote_groups=len(r),
                **compare(b, p, r),
            )
            == production,
            "original spreadsheets",
        )
    result["supplier_notes"] = observed["notes"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", action="store_true")
    print(json.dumps(verify(parser.parse_args().sources), indent=2))
