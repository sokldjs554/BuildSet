"""Rebuild the optional mesh archive using KiCad 9, Node 22 and npm ci."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.parse
import urllib.request

from scripts.prepare import raw

repo = Path.cwd()
here = Path(__file__).resolve().parent
manifest = json.loads(Path("data/assembly.json").read_text())
base = ("https://raw.githubusercontent.com/OLIMEX/KiCad/" + manifest["revision"]
        + "/KiCAD_Footprints/OLIMEX_3Dmodels/")


def build(tmp):
    data = raw("gateAkicad_pcb")
    (tmp / "gate.kicad_pcb").write_bytes(data)
    source = data.decode()
    names = set(re.findall(r'\(model "\$\{KISYS3DMOD\}/([^"]+)"', source))
    if names != set(manifest["sha256"]):
        raise ValueError("model manifest differs from board")
    models = tmp / "models"
    models.mkdir()
    for name, digest in manifest["sha256"].items():
        if Path(name).name != name:
            raise ValueError(name)
        if "MODEL_DIR" in os.environ:
            blob = (Path(os.environ["MODEL_DIR"]) / name).read_bytes()
        else:
            blob = urllib.request.urlopen(base + urllib.parse.quote(name), timeout=90).read()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError("3D model changed " + name)
        (models / name).write_bytes(blob)
    (tmp / "resolved.kicad_pcb").write_text(source.replace("${KISYS3DMOD}/", "./models/"))
    subprocess.run(["kicad-cli", "pcb", "export", "vrml", "--units", "mm",
                    "--user-origin", "0x0mm", "--models-dir", "vrmodels", "--models-relative",
                    "-o", "gate.wrl", "resolved.kicad_pcb"],
                   check=True, cwd=tmp, env={**os.environ, "HOME": str(tmp)})
    subprocess.run(["node", here / "pack.mjs", tmp, repo / "web/assembly.json"], check=True)
    subprocess.run([here / "node_modules/.bin/esbuild", "vendor.mjs", "--bundle",
                    "--format=esm", "--minify", "--legal-comments=none",
                    "--outfile=" + str(repo / "web/three.mjs")], cwd=here, check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        build(Path(directory))
