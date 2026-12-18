"""One real MAX crop and controlled transcription faults, never independent pages."""

import json, os, subprocess
from pathlib import Path
from collections import Counter
from buildset.api import ingest, facts
from lab.reading import reconcile_readings
from scripts.prepare import raw
from scripts.models import repos


def measure():
    if not os.environ.get("BUILDSET_VISION_DIR"):
        raise RuntimeError("Set BUILDSET_VISION_DIR to local SmolVLM weights")
    anchor = facts["voltage"]["source"]
    doc = anchor["doc"]
    page = anchor["page"]
    audit = ingest(raw(doc), "pdf", page, False, "", vlm=True)["observations"][
        "vcc_table"
    ]["readings"]
    if audit["errors"]:
        raise RuntimeError(audit["errors"])
    # Labels only evaluate the outputs. They do not choose the crop.
    fixture = json.loads(Path("lab/cases/03.json").read_text())
    expected = fixture["native"]
    missing = fixture["ocr"]
    baseline = dict.fromkeys(["native", "ocr", "vlm"], expected)
    trials = []

    def trial(name, values):
        votes = Counter(
            v.strip() for v in values.values() if isinstance(v, str) and v.strip()
        )
        winner, n = votes.most_common(1)[0] if votes else (None, 0)
        decision = reconcile_readings(values)
        return dict(
            name=name,
            values=values,
            majority_value=winner if n >= 2 else None,
            decision=decision,
            majority_false_accept=n >= 2 and winner != expected,
            agreement_false_accept=decision == "accept"
            and values["native"].strip() != expected,
        )

    for name, patch in [
        ("ocr_decimal_loss", dict(ocr=missing)),
        ("vlm_decimal_loss", dict(vlm=missing)),
        ("shared_image_decimal_loss", dict(ocr=missing, vlm=missing)),
        ("unavailable_requested_vlm", dict(vlm=None)),
        ("unanimous_error", dict.fromkeys(baseline, missing)),
    ]:
        trials.append(trial(name, {**baseline, **patch}))
    return dict(
        independent_cells=1,
        document=doc,
        source=audit["source"],
        tesseract=subprocess.check_output(
            ["tesseract", "--version"], text=True
        ).splitlines()[0],
        model=repos["vision"][0],
        expected=expected,
        observed=trial("local_inference", audit["values"]),
        synthetic=trials,
        synthetic_counts=dict(
            total=len(trials),
            review=sum(t["decision"] == "review" for t in trials),
            majority_false_accept=sum(t["majority_false_accept"] for t in trials),
            agreement_false_accept=sum(t["agreement_false_accept"] for t in trials),
        ),
    )


if __name__ == "__main__":
    report = measure()
    Path("reports/readings.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(report["observed"], report["synthetic_counts"])
