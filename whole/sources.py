"""Reference extraction for the pinned OLIMEX Rev A snapshot, with isolated KiCad configuration."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import os
import json
import subprocess
import urllib.request
import shutil
from .board import parse_board

STEM="GateMateA1-EVB_Rev_A"
BASE="https://raw.githubusercontent.com/OLIMEX/GateMateA1-EVB/a2b3e4132a7db64adb5faff1b7263e4c48e14bc7/HARDWARE/GateMateA1-EVB-Rev.A/"
HASHES={
    STEM+".kicad_pcb":"79feb3c5916ac97b1dcf257f249fd78ac277d7b08f50caf9388cf4b7393bce2d",
    STEM+".kicad_sch":"c34ad051dc8b465271584b1298de8dc7a4bb5311a3adba4e9b325945253fd73c",
    STEM+".kicad_pro":"206dca7a84d2315ea9dea0f9421d319a355dad81075a89ac8a321c3cb9019579",
    "IMPORTANT-NOTE.txt":"5cfaaa458df4b0e83bed3120dc564d9ab6406154bbd4aecbc3dc82634d93f7b4",
}

def store(path,d):
    path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

def load(path):
    return json.loads(path.read_text(encoding="utf8"))

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def check(path):
    for name,h in load(path/"manifest.json")["artifacts"].items():
        if digest(path/name)!=h:
            raise ValueError("evidence file changed: "+name)

def capture(out,raw=None,native_python="/usr/bin/python3"):
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as temp:
        root=Path(temp)
        home=root/"config"
        home.mkdir()
        env={**os.environ,"HOME":str(home),"LC_ALL":"C.UTF-8"}
        for var in ("XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME","KICAD_CONFIG_HOME"):
            env.pop(var,None)
        for name,h in HASHES.items():
            path=root/name
            if raw:
                shutil.copyfile(raw/name,path)
            else:
                with urllib.request.urlopen(BASE+name,timeout=60) as response:
                    path.write_bytes(response.read())
            if digest(path)!=h:
                raise ValueError("incorrect source revision: "+name)
        pcb=root/(STEM+".kicad_pcb")
        sch=root/(STEM+".kicad_sch")
        def call(*args):
            return subprocess.run(args,cwd=root,env=env,check=True,stdout=subprocess.PIPE,
                                  encoding="utf8",timeout=180).stdout.strip()
        def k(*args):
            return call("kicad-cli",*args)
        version=k("version")
        board=parse_board(pcb)
        store(out/"board.json",board)
        pro=load(root/(STEM+".kicad_pro"))
        store(out/"settings.json",dict(erc_exclusions=pro["erc"]["erc_exclusions"],
              drc_exclusions=pro["board"]["design_settings"]["drc_exclusions"],
              severities=pro["board"]["design_settings"]["rule_severities"]))
        call(native_python,Path(__file__).with_name("native_pads.py").resolve(),pcb,out/"native.json")
        k("sch","export","netlist","--format","kicadxml","-o",out/"net.xml",sch.name)
        k("sch","export","bom","--keep-tabs","--keep-line-breaks","--include-excluded-from-bom",
          "--sort-asc","-o",out/"design-bom.csv",sch.name)
        shutil.copyfile(root/"IMPORTANT-NOTE.txt",out/"IMPORTANT-NOTE.txt")
        # Keep the export, removing ephemeral working-directory paths only.
        xml=(out/"net.xml").read_text(encoding="utf8").replace(str(root)+"/","")
        (out/"net.xml").write_text(xml,encoding="utf8")
        k("sch","erc","--format","json","--severity-all","-o",out/"erc.json",sch.name)
        def drc(name,*options):
            k("pcb","drc","--format","json","--schematic-parity",*options,"-o",out/name,pcb.name)
        drc("default.json")
        drc("drc.json","--all-track-errors","--severity-all")
        # Fault on a disposable PCB, with unchanged schematic. No rewriting of XML.
        lines=pcb.read_text(encoding="utf8").splitlines(keepends=True)
        p,=(x for x in board["parts"]["U5"]["pads"] if x["pin"]=="17")
        idx=p["line"]-1
        if lines[idx].count('(net 258 "/UEXT_SCL")')!=1:
            raise ValueError("unexpected source")
        lines[idx]=lines[idx].replace('(net 258 "/UEXT_SCL")','(net 259 "/UEXT_SDA")')
        pcb.write_text("".join(lines),encoding="utf8")
        drc("fault.json")
        new=parse_board(pcb)
        changed=next(x for x in new["parts"]["U5"]["pads"] if x["uuid"]==p["uuid"])
        store(out/"fault-pad.json",changed)
        files=["design-bom.csv","IMPORTANT-NOTE.txt","xy.json","board.json","settings.json","native.json","net.xml","erc.json","default.json",
               "drc.json","fault.json","fault-pad.json"]
        store(out/"manifest.json",dict(base=BASE,originals=HASHES,kicad=version,
              modified_pcb_sha256=digest(pcb),artifacts={name:digest(out/name) for name in files}))
