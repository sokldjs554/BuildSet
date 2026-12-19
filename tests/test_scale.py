"""Sanity checks on the published sample. The full benchmark is opt-in."""
from pathlib import Path
import hashlib
import json
import os

import pytest
from scripts.verify_scale import acquire, impact, production


def test_published_scale_artifact():
    report = json.loads(Path("reports/scale.json").read_text())
    assert report["manifest"] == hashlib.sha256(Path("data/scale.json").read_bytes()).hexdigest()
    i = report["injections"]
    assert i["detected"] == sum(i[k] for k in ["missing", "quantity", "value", "package"])
    assert i["detected"] + i["reordered_controls"] == i["cases"]
    assert not (i["unexpected"] or i["misses"] or i["lost_original_observations"])
    a = report["impact"]
    assert a["checks"]["full"] == a["checks"]["ran"] + a["checks"]["reused"]
    assert a["without_flags"]["missed"] == len(a["observations"]) == 29
    assert a["missed"] == 0 and not a["mismatches"]
    for r in a["observations"]:
        assert r["changes"]["dnp_flag"] == [False, True]
        assert r["changes"]["exclude_from_pos_files"] == [False, True]
        assert set(r["ran"]) == {"placement", "electrical", "bom", "stencil"}


@pytest.mark.skipif("SCALE_RAW" not in os.environ, reason="optional real board corpus")
def test_replay_scale_sources():
    root = Path(os.environ["SCALE_RAW"])
    acquire(root, False)
    report = json.loads(Path("reports/scale.json").read_text())
    result = impact(root)
    for k in ["observations", "mismatches", "unmatched", "checks", "without_flags"]:
        assert result[k] == report["impact"][k]
    for name, ref in report["production"].items():
        actual = production(root, name)
        for k in ["observed", "compared_sha256", "coverage", "raw_rejection"]:
            assert actual[k] == ref[k]
