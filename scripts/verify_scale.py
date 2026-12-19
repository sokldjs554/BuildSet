"""Run from repo root with PYTHONPATH=. Fixed inputs, no participant records."""
import argparse
import csv
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import resource
from statistics import median
import sys
import time
import urllib.request

from buildset.adapters import native
from buildset.production import Binding, ScopeMismatch, compare_files
from buildset.revisions import compare_uploads

SOURCES = json.loads(Path("data/scale.json").read_text())
FLAGS = {"dnp": "dnp_flag", "exclude_from_bom": "exclude_from_bom",
         "exclude_from_pos_files": "exclude_from_pos_files"}


def acquire(root, fetch):
    root.mkdir(exist_ok=True, parents=True)
    for name, src in SOURCES.items():
        path = root / name
        if not path.exists() and fetch:
            with urllib.request.urlopen(src["url"], timeout=120) as response:
                blob = response.read()
            if hashlib.sha256(blob).hexdigest() != src["sha256"]:
                raise ValueError(name + " download digest mismatch")
            path.write_bytes(blob)
        if hashlib.sha256(path.read_bytes()).hexdigest() != src["sha256"]:
            raise ValueError(name + " digest mismatch")


def timed(fn, n):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        result = fn()
        times.append(round(1000 * (time.perf_counter() - start), 3))
    return result, {"samples_ms": times, "median_ms": median(times)}


def csv_bytes(rows):
    f = io.StringIO(newline="")
    csv.writer(f, lineterminator="\n").writerows(rows)
    return f.getvalue().encode()


def binding(project):
    # A repository snapshot is not proof of a shared production release.
    scope = dict(project=project, revision=SOURCES[project + "Bom"]["url"].split("/")[5],
                 variant="repository snapshot / exploratory")
    return Binding(bom=scope, placement=scope)


def production(root, project):
    scope = binding(project)
    files = {k: (root / (project + name)).read_bytes()
             for k, name in (("bom", "Bom"), ("placement", "Pos"))}
    projection = "none"
    if project == "vna":
        # The lower-side file is header-only in this snapshot.
        assert (root / "vnaBottom").read_bytes().strip() == files["placement"].splitlines()[0]
    else:
        try:
            compare_files(scope, files)
        except ValueError as exc:
            projection = str(exc)
        else:
            raise AssertionError("revisit vendor profile, strict parser now accepts raw input")
        # Explicit mapping for this source only. Keep physical rows and original digests.
        rows = list(csv.reader(io.StringIO(files["bom"].decode())))
        assert rows[0][:3] == ["Comment", "Designator", "Footprint"]
        assert all(3 <= len(row) <= len(rows[0]) and not any("\n" in s for s in row) for row in rows)
        files["bom"] = csv_bytes([["Value", "Designator", "Footprint"]] + [r[:3] for r in rows[1:]])
    report, latency = timed(lambda: compare_files(scope, files), 21)
    assert report["source_count"] is None and report["status"] == "review"
    return dict(raw_rejection=projection, compared_sha256=report["sha256"],
                expected_by_csv_rule=report["count"], placements=report["placed"],
                coverage=report["coverage"], observed=report["issues"], timing=latency)


def challenges(root):
    # Compare each injected difference against the unedited observation set.
    scope = binding("vna")
    files = dict(bom=(root / "vnaBom").read_bytes(), placement=(root / "vnaPos").read_bytes())
    base = compare_files(scope, files)
    rows = list(csv.reader(io.StringIO(files["placement"].decode())))
    assert rows[0][:3] == ["Ref", "Val", "Package"]
    original = {(x["ref"], x["reason"]) for x in base["issues"]}
    assert not original.intersection({(r[0], "missing") for r in rows[1:]})
    stats = Counter()
    def check(data, expected):
        found = compare_files(scope, {**files, **data})["issues"]
        keys = [(x["ref"], x["reason"]) for x in found]
        stats["lost_original_observations"] += len(original - set(keys))
        extra = set(keys) - original
        stats["misses"] += len(expected - extra)
        stats["unexpected"] += len(extra - expected) + len(keys) - len(set(keys))
        stats["detected"] += len(extra & expected)
        stats["cases"] += 1
    # One site per run. The four unresolved original differences stay in scope.
    for i, row in enumerate(rows[1:], 1):
        kind = ("missing", "value", "package")[(i - 1) % 3]
        changed = rows.copy()
        if kind == "missing":
            del changed[i]
        else:
            changed[i] = row.copy()
            changed[i][1 if kind == "value" else 2] += "_injected"
        check({"placement": csv_bytes(changed)}, {(row[0], kind)})
        stats[kind] += 1
    # Every quantity line, including multi-reference groups, once.
    bom = list(csv.reader(io.StringIO(files["bom"].decode())))
    for i, row in enumerate(bom[1:], 1):
        changed = bom.copy()
        changed[i] = row.copy()
        changed[i][-1] = str(int(row[-1]) + 1)
        check({"bom": csv_bytes(changed)}, {(row[3], "quantity")})
        stats["quantity"] += 1
    for shift in range(1, 21):
        check({"placement": csv_bytes(rows[:1] + rows[1+shift:] + rows[1:1+shift])}, set())
        stats["reordered_controls"] += 1
    for field in ["revision", "project", "variant"]:
        wrong = scope.model_copy(deep=True)
        setattr(wrong.placement, field, "other")
        try:
            compare_files(wrong, files)
        except ScopeMismatch:
            stats["scope_rejections"] += 1
    return dict(stats)


def attributes(path):
    # Independent line scan for the two pinned KiCad serializations, never the app parser.
    result = {}
    uid = None
    marker = re.compile(r'^\s*\((?:uuid|tstamp) "?([\da-f-]{36})"?\)')
    with path.open() as f:
        for i, line in enumerate(f, 1):
            if line.startswith(('  (footprint "', '\t(footprint "')):
                start, uid, flags = i, None, set()
            elif line.startswith(('    (tstamp ', '\t\t(uuid ')):
                m = marker.match(line)
                if m:
                    uid = m[1]
            elif line.startswith(('    (attr ', '\t\t(attr ')):
                assert uid and uid not in result
                flags = set(line.strip()[1:-1].split()[1:])
                result[uid] = (start, i, flags & FLAGS.keys())
    return result


def impact(root):
    paths = [root / x for x in ("artixBefore", "artixAfter")]
    before, after = map(attributes, paths)
    def parse():
        return [native(p.read_bytes().decode(), "pcb")["objects"] for p in paths]
    pair, parsing = timed(parse, 3)
    for board, scanned in zip(pair, [before, after]):
        assert len(board) == len(scanned)
        for r in board:
            start, _, flags = scanned[r["uuid"]]
            assert r["start"] == start
            assert {f for f, key in FLAGS.items() if r[key]} == flags
    report, timing = timed(lambda: compare_uploads(*pair), 11)
    # Controlled ablation, removing only assembly attributes from both inputs.
    stripped = [[{k:v for k,v in x.items() if k not in FLAGS.values()} for x in board] for board in pair]
    ablated = compare_uploads(*stripped)
    targets = {k for k in before.keys() & after.keys() if before[k][2] != after[k][2]}
    def missed(r):
        checked = {x["uuid"] for x in r["rows"] if x["ran"]}
        return len(targets - checked)
    changed = [dict(ref=r["ref"], uuid=r["uuid"], before_attr_line=before[r["uuid"]][1],
                    after_attr_line=after[r["uuid"]][1], changes=r["changes"], ran=r["ran"])
               for r in report["rows"] if r["uuid"] in targets]
    return dict(input_bytes=[p.stat().st_size for p in paths], footprints=list(map(len,pair)),
                changed_attributes=len(targets), observations=changed, unmatched=report["unlinked"],
                checks=report["counts"], mismatches=report["mismatches"], missed=missed(report),
                without_flags=dict(checks=ablated["counts"], missed=missed(ablated),
                                   matches_full=ablated["matches_full"]),
                parse_both=parsing, compare_with_full_audit=timing)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    root = Path(os.getenv("SCALE_RAW", "raw/scale"))
    acquire(root, args.fetch)
    output = dict(platform=platform.system(), machine=platform.machine(), python=platform.python_version(),
                  manifest=hashlib.sha256(Path("data/scale.json").read_bytes()).hexdigest(),
                  production={k:production(root,k) for k in ("vna","rail")},
                  injections=challenges(root), impact=impact(root))
    output["python_peak_rss_mib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss /
                                          (1024**2 if sys.platform == "darwin" else 1024), 2)
    print(json.dumps(output, indent=2, ensure_ascii=False))
    i, a = output["injections"], output["impact"]
    if (i["misses"] or i["unexpected"] or i["lost_original_observations"] or i["scope_rejections"] != 3
            or a["mismatches"] or a["missed"] or a["changed_attributes"] != 29
            or any(len(x["ran"]) != 4 for x in a["observations"])):
        raise SystemExit("scale verification failed")


if __name__ == "__main__":
    main()
