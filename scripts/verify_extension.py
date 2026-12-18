"""Compare both importers against the KiCad CLI placement export."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import urllib.request
from collections import defaultdict

from buildset.adapters import native
from buildset.revisions import compare_uploads


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def placement(rows, positions):
    refs = defaultdict(list)
    for r in rows:
        refs[r["ref"]].append(r)
    matched, missing = 0, []
    for item in positions:
        candidates = refs[item["Ref"]]
        if len(candidates) != 1:
            missing.append(item["Ref"])
            continue
        row = candidates[0]
        if (abs(row["at"][0]-float(item["PosX"])) < 1e-5
            and abs(row["at"][1]+float(item["PosY"])) < 1e-5
            and row["layer"] == {"top": "F.Cu", "bottom": "B.Cu"}[item["Side"]]
            and row["value"] == item["Val"]):
            matched += 1
        else:
            missing.append(item["Ref"])
    return dict(matched=matched, unmatched=missing)


def measure(folder):
    docs, paths, observed, pairs = {}, {}, {}, {}
    for key, source in json.loads(Path("data/extension.json").read_text()).items():
        path = folder / (key+".kicad_pcb")
        if not path.exists():
            path.write_bytes(urllib.request.urlopen(source["url"], timeout=45).read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Source mismatch: "+key)
        paths[key] = str(path)
        pos = path.with_suffix(".pos.csv")
        cmd("kicad-cli","pcb","export","pos","--units","mm","--format","csv","-o",pos,path)
        with pos.open() as f:
            positions = list(csv.DictReader(f))
        observed[key] = dict(exported=len(positions))
        try:
            docs[key] = native(path.read_text(),"pcb")["objects"]
        except ValueError as e:
            observed[key].update(error=str(e))
            continue
        rows = docs[key]
        observed[key].update(footprints=len(rows), **placement(rows,positions))
    js = json.loads(cmd("node","--input-type=module","-e","""
import {readFileSync} from 'node:fs'
import {parseBoard,compareBoards} from './web/board.mjs'
const docs={},pairs={}
for(const [key,path] of Object.entries(JSON.parse(process.argv[1]))){
 try{docs[key]=parseBoard(readFileSync(path,'utf8'))}catch{docs[key]=null}
}
for(const prefix of ['Microcontroller','C1','Hierarchy']){
 const a=docs[prefix+1],b=docs[prefix+0]
 if(a&&b)pairs[prefix]=compareBoards(a,b)
}
console.log(JSON.stringify({pairs,docs}))
""", json.dumps(paths)))
    for key in paths:
        if key not in docs:
            assert js["docs"][key] is None
            continue
        expected=[{k:v for k,v in row.items() if k not in ("atLine","end")} for row in docs[key]]
        assert expected == js["docs"][key], key
    for prefix in ["Microcontroller","C1","Hierarchy"]:
        old,new = prefix+"1",prefix+"0"
        if old not in docs or new not in docs:
            pairs[prefix]=dict(status="rejected")
            continue
        report=compare_uploads(docs[old],docs[new])
        assert report == js["pairs"][prefix], prefix
        assert report["matches_full"]
        pairs[prefix] = dict(status=report["coverage"], counts=report["counts"],
                             excluded_positions=len(report["unlinked"]),
                             changes=[[r["ref"],r["change"]] for r in report["rows"] if r["change"]!="unchanged"])
    return dict(kicad=cmd("kicad-cli","version"), files=observed, pairs=pairs)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(measure(Path(tmp)),indent=2))
