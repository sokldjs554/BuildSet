"""Verify a fresh checkout locally, without access to participant data or API keys."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

SOURCES = {
    "final-boards": ("FINAL_RAW", "raw/final"),
    "sources": ("RAW", "raw"),
    "scale": ("SCALE_RAW", "raw/scale"),
    "transfer": ("TRANSFER_RAW", "raw/transfer"),
    "deep": ("DEEP_RAW", "raw/deep"),
}


def materialize(root, name, spec, fetch):
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("unsafe input path")
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
            raise ValueError(
                f"{path}: existing input digest differs, inspect it before retrying"
            )
        return
    if not fetch:
        raise FileNotFoundError(
            f"{path}: rerun with --fetch to download pinned public data"
        )
    url = urllib.parse.quote(spec["url"], safe=":/%?=&")
    if not url.startswith("https://"):
        raise ValueError("expected public HTTPS source")
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = None
    try:
        with (
            urllib.request.urlopen(url, timeout=90) as response,
            tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out,
        ):
            temp = Path(out.name)
            digest = hashlib.sha256()
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != spec["sha256"]:
            raise ValueError(f"{name}: changed upstream digest")
        temp.replace(path)
    except OSError as exc:
        raise RuntimeError(f"download failed for {name}: {exc}") from exc
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def stable(x):
    if isinstance(x, dict):
        return {
            k: stable(v)
            for k, v in x.items()
            if k not in {"query_ms", "index_ms", "total_ms"}
        }
    if isinstance(x, list):
        return list(map(stable, x))
    return x


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fetch", action="store_true", help="Download missing public sources only"
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Include optional corpus, regression tests and Chromium",
    )
    args = parser.parse_args()
    version = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    result = dict(
        commit=version,
        tracked_changes=bool(
            subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=no"]
            )
        ),
        python=platform.python_version(),
        system=platform.system(),
        arch=platform.machine(),
        full=args.full,
    )
    os.environ.update(PYTHONPATH=".", BUILD_SHA=version, OPENBLAS_NUM_THREADS="1")
    items = []
    for group, (var, folder) in SOURCES.items():
        if not args.full and group != "final-boards":
            continue
        os.environ[var] = folder
        data = json.loads(Path(f"data/{group}.json").read_text())
        items.extend((Path(folder), k, v) for k, v in data.items())
    print("Checking source hashes", len(items), flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda x: materialize(*x, args.fetch), items))
    result["checked_files"] = len(items)
    from scripts.final_boards import measure
    from scripts.audit_final import audit

    result["saved_metrics"] = audit()
    for split in ("dev", "held"):
        observed = measure(split, False)
        expected = json.loads(Path(f"reports/final/{split}.json").read_text())
        if stable(expected) != stable(observed):
            raise RuntimeError(f"{split} predictions differ from published results")
        result[split] = observed["total"]
    if args.full:
        for tool in ["node", "tesseract"]:
            if not shutil.which(tool):
                raise SystemExit(f"missing {tool}")
        result["node"] = subprocess.check_output(["node", "-v"], text=True).strip()
        result["ocr"] = subprocess.check_output(
            ["tesseract", "--version"], text=True
        ).splitlines()[0]
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-rs"],
            stdout=subprocess.PIPE,
            text=True,
        )
        print(proc.stdout, flush=True)
        proc.check_returncode()
        if re.search(r"\d+ skipped", proc.stdout):
            raise RuntimeError("full validation cannot skip tests")
        result["python_tests"] = proc.stdout.strip().splitlines()[-1]
        subprocess.run(
            ["node", "--test", *sorted(map(str, Path("tests").glob("*.test.mjs")))],
            check=True,
        )
        for path in ["scripts/verify_portable.py", "tests/workstation.py"]:
            subprocess.run([sys.executable, path], check=True)
    target = Path("raw") / ("replay-full.json" if args.full else "replay-boards.json")
    target.write_text(json.dumps(result, indent=2) + "\n")
    print("PASS", version, target)


if __name__ == "__main__":
    main()
