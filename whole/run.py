from collections import Counter
from copy import deepcopy
import csv
import json
from .board import make_graph, graph_data
from .compare import compare, schematic
from .sources import check, load, store
from .electric import analyze


def table(path,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as fh:
        w=csv.writer(fh)
        if rows:
            w.writerow(rows[0].keys())
        for row in rows:
            def field(x):
                if isinstance(x,(list,dict)):
                    return json.dumps(x,ensure_ascii=False)
                return x
            w.writerow([field(v) for v in row.values()])


def execute(source,out):
    check(source)
    out.mkdir(exist_ok=True,parents=True)
    board=load(source/"board.json")
    sch=schematic(source/"net.xml")
    native=load(source/"native.json")
    graph=make_graph(board)
    report=compare(board,graph,sch,native)
    xy=load(source/"xy.json")
    for row in report["pads"]:
        row["x_mm"],row["y_mm"]=xy.get(row["pad_uuid"],[None,None])
    logical,_,_=graph_data(graph)
    elec=analyze(graph,board,logical,sch)
    bad=deepcopy(board)
    mod=load(source/"fault-pad.json")
    old=bad["parts"]["U5"]["pads"][mod["order"]]
    if {**old,"net":"/UEXT_SDA"}!=mod or old["net"]!="/UEXT_SCL":
        raise ValueError("unexpected fault")
    bad["parts"]["U5"]["pads"][mod["order"]]=mod
    diff=compare(bad,make_graph(bad),sch,native)
    witness=load(source/"fault.json")
    trial=dict(internal_conflicts=diff["summary"]["conflicts"],
               pins=[x for x in diff["pins"] if x["status"]=="mismatch"],
               pads=[x for x in diff["pads"] if not x["match"]],
               parity=witness["schematic_parity"],opens=witness["unconnected_items"])
    settings=load(source/"settings.json")
    erc=[v for s in load(source/"erc.json")["sheets"] for v in s["violations"]]
    drc=load(source/"drc.json")
    default=load(source/"default.json")["violations"]
    active=[v for v in drc["violations"] if not v.get("excluded")]
    excluded=[v for v in drc["violations"] if v.get("excluded")]
    errors=[]
    for origin,vs in (("DRC",active),("ERC",erc)):
        for v in vs:
            if v["severity"]!="error":
                continue
            waiver=any(s.startswith(v["type"]+"|") and any("|"+i["uuid"]+"|" in s for i in v["items"])
                       for s in settings["erc_exclusions"]) if origin=="ERC" else False
            errors.append(dict(origin=origin,kind=v["type"],description=v["description"],
                               project_erc_exclusion=waiver,items=v["items"]))
    def counts(vs):
        return dict(Counter(v["type"] for v in vs))
    kicad=dict(default=counts(default),expanded=counts(active),excluded=counts(excluded),
               erc=counts(erc),opens=len(drc["unconnected_items"]),parity=len(drc["schematic_parity"]),
               errors=errors,ignored=[k for k,v in settings["severities"].items() if v=="ignore"])
    for key in ("pins","pads","parts"):
        table(out/(key+".csv"),report[key])
    table(out/"errors.csv",errors)
    for key in ("resistors","signals","paths"):
        table(out/(key+".csv"),elec[key])
    summary=dict(report["summary"],layout=board["layout"],
                 pins=dict(Counter(x["status"] for x in report["pins"])),
                 parts=dict(Counter(x["result"] for x in report["parts"])),
                 pad_mismatches=sum(not x["match"] for x in report["pads"]),
                 single_nc=sum(n.startswith("unconnected-") for n in board["nets"]))
    data=dict(summary=summary,kicad=kicad,trial=trial,electrical=elec,reference=report,
              sources=load(source/"manifest.json"))
    store(out/"analysis.json",data)
    return data
