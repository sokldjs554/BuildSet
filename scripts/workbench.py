"""Build portable source observations. No decision or gold label is shipped."""

import json
from pathlib import Path
from xml.parsers.expat import ParserCreate

from buildset.adapters import bom
from buildset.gates import bindings, pin_references
from buildset.network import facts
from buildset.supply import supply_range
from scripts import transfer
from scripts.deep_circuit import channels, rails
from scripts.deep_inputs import manifest, source


def lines(blob, tag):
    parser = ParserCreate()
    result = {}

    def handle(name, attrs):
        if name == tag:
            result[attrs["name"]] = parser.CurrentLineNumber

    parser.StartElementHandler = handle
    parser.Parse(blob, True)
    return result


def build():
    boards = {}
    for key in ["spark", "oled", "acc", "ada", "temp"] + sorted(
        k[:-4] for k in transfer.manifest if k.endswith(".brd")
    ):
        b, s = [key + "." + e for e in ("brd", "sch")]
        items = transfer.manifest if b in transfer.manifest else manifest
        get = (
            (lambda name: transfer.read(name, False))
            if b in transfer.manifest
            else (lambda name: source(name).read_bytes())
        )
        board, sch = get(b), get(s)
        net, part = facts(board, sch)
        from xml.etree import ElementTree as ET

        pins = {}
        for sig in ET.fromstring(board).findall("./drawing/board/signals/signal"):
            for p in sig.findall("contactref"):
                pins.setdefault(p.get("element"), []).append(
                    dict(net=sig.get("name"), pin=p.get("pad"))
                )
        boards[key] = dict(
            binding=bindings(sch),
            pinrefs=pin_references(sch),
            nets=net,
            parts=part,
            pads=pins,
            netLines=lines(board, "signal"),
            partLines=lines(sch, "part"),
            pcb=items[b],
            sch=items[s],
            name=items[b]["url"]
            .split("/")[4]
            .replace("Adafruit-", "")
            .replace("-PCB", "")
            .replace("_", " ")
            .replace("-", " "),
        )
    specs = []
    for name, title, page, params in [
        ("st", "LIS3DH", 12, dict(io_rule=dict(min_v=1.71, offset_v=0.1))),
        ("adi", "ADXL345", 4, dict(io_rule=dict(min_v=1.7, offset_v=0))),
        ("bosch", "BME280", 8, dict(ripple_max_mv=50)),
    ]:
        k = name + ".pdf"
        row = supply_range(
            source(k).read_bytes(), page, include_interface="io_rule" in params
        )
        if row.get("status") != "candidate":
            raise ValueError(f"{name}: missing main supply evidence")
        if "io_rule" in params:
            interface = row.get("interface")
            if not interface or params["io_rule"] != dict(
                min_v=float(interface["low"]), offset_v=interface["offset_v"]
            ):
                raise ValueError(f"{name}: I/O source and reviewed rule disagree")
        specs.append(
            dict(
                name=title,
                doc=manifest[k],
                source=row,
                params=params,
                main=dict(
                    kind="operating",
                    unit="V",
                    low=float(row["low"]),
                    high=float(row["high"]),
                ),
            )
        )
    releases = {}
    for variant in ("base", "full"):
        releases[variant] = {}
        for rev in ("7378ea3", "95c6056"):
            files = {}
            for suffix in ("bom", "pos"):
                k = f"d{variant}{suffix}_{rev}"
                files[suffix] = dict(
                    source=manifest[k], rows=bom(source(k).read_text())
                )
            releases[variant][rev] = files
    return dict(
        boards=boards, specs=specs, channels=channels, rails=rails, releases=releases
    )


if __name__ == "__main__":
    Path("web/workbench.json").write_text(
        json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n"
    )
