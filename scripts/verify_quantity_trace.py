"""Controlled edits on both pinned MicroDuck BOMs. Run from repository root."""
import csv
import io
import json
import subprocess
from collections import Counter

from buildset.production import Binding, compare_files
from scripts.prepare import raw

PORTABLE = """
import {readFileSync} from 'node:fs'
import {compareFiles} from './web/production.mjs'
const results=[]
for(const {binding,files} of JSON.parse(readFileSync(0,'utf8'))){
 const form=new FormData()
 for(const [key,text] of Object.entries(files))form.set(key,new Blob([text]))
 const {traces,reviews}=await compareFiles(binding,form)
 results.push({traces,reviews})
}
process.stdout.write(JSON.stringify(results))
"""


def cases():
    for variant in ("base", "full"):
        source = raw("d" + variant + "bom")
        pos = raw("d" + variant + "pos")
        placed = {r["Ref"] for r in csv.DictReader(io.StringIO(pos.decode()))}
        scope = dict(project="MicroDuck", revision="trial", variant=variant, origin="export")
        old = dict(scope, revision="baseline", origin="prior")
        current = Binding(bom=scope, placement=scope)
        history = Binding(bom=scope, placement=scope, previous=old)
        files = dict(bom=source, placement=pos)
        yield current, files, 0, "clean", None
        rows = list(csv.reader(io.StringIO(source.decode())))
        for i, row in enumerate(rows[1:], 1):
            def edit(column, value):
                changed = [r[:] for r in rows]
                changed[i][column] = value
                out = io.StringIO()
                csv.writer(out).writerows(changed)
                return dict(files, bom=out.getvalue().encode())

            increased = edit(0, str(int(row[0]) + 1))
            yield current, increased, i+1, "unknown", None
            yield history, dict(increased, previous=source), i+1, "qty_only", None
            refs = row[1].split()
            if len(refs) > 1:
                ref = refs.pop()
                lost = edit(1, " ".join(refs))
                expected = "retained_pos" if ref in placed else "retained"
                yield history, dict(lost, previous=source), i+1, expected, ref


def measure():
    runs, results, failures = [], [], []
    counts = Counter()
    for binding, files, line, expected, missing in cases():
        runs.append(dict(binding=binding.model_dump(exclude_none=True),
                         files={k: v.decode() for k, v in files.items()}))
        report = compare_files(binding, files)
        traces, reviews = report["traces"], report["reviews"]
        results.append(dict(traces=traces, reviews=reviews))
        counts[expected] += 1
        valid = not traces and not reviews and report["status"] == "match"
        if line:
            keys = {r["key"] for r in reviews}
            valid = (len(traces) == 1 and traces[0]["code"] == expected
                     and traces[0]["line"] == line and traces[0]["delta"] == 1
                     and traces[0]["removed"] == ([missing] if missing else [])
                     and traces[0]["cause_status"] == "unconfirmed"
                     and keys >= {"bom", "purchase"}
                     and (keys >= {"placement", "cad", "aoi"} if missing
                          else not keys.intersection({"placement", "aoi", "stencil"})))
        if not valid:
            failures.append([binding.bom.variant, line, expected, traces])
    public = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", PORTABLE],
        input=json.dumps(runs), text=True, timeout=60))
    differences = [i for i, (a, b) in enumerate(zip(results, public, strict=True)) if a != b]
    return dict(data="MicroDuck base + full, controlled edits only", runs=len(runs),
                expected=counts, failures=failures, portable_mismatches=differences)


if __name__ == "__main__":
    result = measure()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["failures"] or result["portable_mismatches"]:
        raise SystemExit(1)
