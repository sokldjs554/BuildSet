"""Pack the unmodified, pinned OLIMEX PCB and schematic in the offline workspace."""
import base64
import gzip
import json
from pathlib import Path

from scripts.prepare import raw, manifest

if __name__ == "__main__":
    target = Path("web/draw.json")
    doc = json.loads(target.read_text())
    data = raw("gateAkicad_pcb")
    doc["pcb"] = dict(sha256=manifest["gateAkicad_pcb"]["sha256"],
                      gzip=base64.b64encode(gzip.compress(data, mtime=0)).decode())
    key = "gateAkicad_sch"
    source = manifest[key]
    doc["sch"] = dict(project=Path(source["url"]).stem, sha256=source["sha256"],
                      gzip=base64.b64encode(gzip.compress(raw(key), mtime=0)).decode())
    doc.pop("tracks", None)
    doc["assets"] = {k: v for k, v in doc["assets"].items()
                     if k.endswith("_Silkscreen")}
    target.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
