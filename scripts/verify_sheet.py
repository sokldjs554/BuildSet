"""Compare independently reconstructed contact groups against a KiCad export."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from xml.etree import ElementTree

from scripts.prepare import raw, manifest

JS = """
import {readFileSync} from 'node:fs'
import {schematic} from './web/schematic.mjs'
const doc=schematic(readFileSync(0,'utf8'),process.argv[1])
console.log(JSON.stringify(doc.groups.filter(g=>g.contacts.length).map(g=>({
 names:[...g.names], pins:g.contacts.map(p=>[p.ref,p.pin])
}))))
"""


def compare():
    key = "gateAkicad_sch"
    data = raw(key)
    project = Path(manifest[key]["url"]).stem
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / (project + ".kicad_sch")
        src.write_bytes(data)
        out = src.with_suffix(".xml")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", out, src], env={**os.environ, "HOME": tmp}, check=True, timeout=90)
        root = ElementTree.parse(out)
    actual = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", JS, project], input=data, timeout=60))
    # Preserve singletons. A pin set must match exactly, even on anonymous nets.
    expected = {}
    for net in root.findall(".//net"):
        pins = tuple(sorted((n.attrib["ref"], n.attrib["pin"]) for n in net.findall("node")))
        if not pins or pins in expected:
            raise ValueError("unexpected KiCad netlist")
        expected[pins] = net.attrib["name"]
    remaining = dict(expected)
    wrong, named, matched = [], 0, 0
    for group in actual:
        pins = tuple(sorted(map(tuple, group["pins"])))
        name = remaining.pop(pins, None)
        if not name or (group["names"] and group["names"] != [name]):
            wrong.append(group)
            continue
        named += bool(group["names"])
        matched += 1
    return dict(sha256=hashlib.sha256(data).hexdigest(), tool=root.findtext("design/tool"),
                expected_nets=len(expected), exported_pins=sum(map(len, expected)),
                exact_pin_groups=matched, explicit_names_matched=named,
                missing=list(remaining.values()), mismatches=wrong)


if __name__ == "__main__":
    result = compare()
    print(json.dumps(result, indent=2))
    if result["missing"] or result["mismatches"]:
        raise SystemExit(1)
