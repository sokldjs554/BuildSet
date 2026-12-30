"""Evidence audit for published boards. Keep revision-specific design, lot and unit claims separate."""

import argparse, hashlib, json, shutil, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from scripts.board_suite import CATALOG, get_case, ROOT
from buildset.board_review import review
from buildset.assembly_audit import table
from buildset.multi_board import kicad, read_schematic
from r5_filter import sample


def audit(cache, fetch=False):
    ref = json.loads((ROOT / "team/catalog.json").read_text())
    results = {}
    for k in ("gma", "gmb", "rail", "vna"):
        # KiCad writes a regenerated XML. Avoid changing the user's cache.
        with tempfile.TemporaryDirectory() as tmp:
            if (cache / k).exists():
                shutil.copytree(cache / k, Path(tmp) / k)
            c = get_case(k, Path(tmp), fetch)
        r = json.loads(json.dumps(review(c)))
        if (
            r["graph_sha256"] != ref[k]["graph_sha256"]
            or r["assembly"] != ref[k]["assembly"]
        ):
            raise ValueError("review differs from E18: " + k)
        b = dict(
            project=c.project,
            revision=c.revision,
            inputs=CATALOG[k]["files"],
            graph=r["graph_sha256"],
            assembly=r["assembly"],
            serial_match=None,
        )
        if k.startswith("gm"):
            board = kicad(c.pcb)
            logical = read_schematic(c.schematic)[0]
            sch = ET.fromstring(c.schematic).findtext(
                './components/comp[@ref="R5"]/value'
            )
            x = board["parts"]["R5"]
            pins = {p["pin"]: p["net"] for p in x["pads"]}
            bom = table(c.bom)[0]["R5"] if c.bom else None
            if (
                sch != x["value"]
                or (bom and (bom["value"] != sch or bom["dnp"]))
                or pins != {"1": "VDD_CORE", "2": "/VDD_PLL"}
                or any(logical["R5", p] != v for p, v in pins.items())
            ):
                raise ValueError("inconsistent R5 evidence")
            b.update(
                R5=dict(
                    pcb=x["value"],
                    schematic=sch,
                    bom=bom,
                    pins=pins,
                    pcb_line=x["line"],
                )
            )
        results[k] = b
    note = ROOT / "evidence/IMPORTANT-NOTE.txt"
    meta = json.loads((ROOT / "evidence/manifest.json").read_text())
    if hashlib.sha256(note.read_bytes()).hexdigest() != meta["originals"][note.name]:
        raise ValueError("notice changed")
    return dict(
        boards=results,
        manufacturer_notice=meta["base"] + note.name,
        followup="https://github.com/OLIMEX/GateMateA1-EVB/issues/4#issuecomment-2540864084",
        fixed_topology_simulation=[
            sample(r, 1e5, current=0.003) for r in (1.3, 4.7, 22)
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    result = audit(a.cache, a.fetch)
    a.out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    for k, b in result["boards"].items():
        print(k, b.get("R5"), (b["assembly"] or {}).get("counts"))
