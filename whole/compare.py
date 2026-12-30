"""Compare both classes of edges to independent Eeschema net assignments.
Keep the original PCBNet spelling, and require unambiguous KiCad slash escaping.
"""
from collections import defaultdict
from xml.etree import ElementTree as ET
from .board import graph_data


def schematic(path):
    xml=ET.parse(path)
    parts={}
    pins={}
    for x in xml.findall("./components/comp"):
        ref=x.get("ref")
        if ref in parts:
            raise ValueError("duplicate schematic reference")
        parts[ref]=dict(value=x.findtext("value"),package=x.findtext("footprint"),
                        ids=x.findtext("tstamps").split(),symbol=x.find("libsource").get("part"),
                        lib=x.find("libsource").get("lib"))
    for net in xml.findall("./nets/net"):
        for node in net.findall("node"):
            k=(node.get("ref"),node.get("pin"))
            if k in pins:
                raise ValueError("ambiguous pin")
            pins[k]=dict(net=net.get("name"),function=node.get("pinfunction"),kind=node.get("pintype"))
    return parts,pins


def canonical(net):
    return None if net is None else net.replace("{slash}","/")


def compare(board,g,sch,native):
    logical,physical,summary=graph_data(g)
    parts,pins=sch
    if len(set(map(canonical,board["nets"])))!=len(board["nets"]):
        raise ValueError("ambiguous slash escape")
    partrows=[]
    for ref in sorted(parts.keys()|board["parts"].keys()):
        a=board["parts"].get(ref)
        b=parts.get(ref)
        if a is None:
            state="missing_pcb"
        elif b is None:
            state="graphic" if not a["pads"] and not a["path"] and ref.startswith(("Logo_","Sign_")) else "missing_sch"
        else:
            state="match" if (a["path"].lstrip("/") in b["ids"] and a["value"]==b["value"]
                              and a["package"]==b["package"]) else "different"
        partrows.append(dict(ref=ref,pcb_value=a and a["value"],sch_value=b and b["value"],
                             pcb_line=a and a["line"],result=state))
    lines={p["uuid"]:p["line"] for a in board["parts"].values() for p in a["pads"]}
    group=defaultdict(list)
    pads=[]
    for uid in sorted(native.keys()|physical.keys()):
        actual=physical.get(uid)
        ref,pin,net=actual or native[uid]
        if actual and pin:
            group[ref,pin].append((net,lines[uid]))
        expected=native.get(uid)
        pads.append(dict(ref=ref,pin=pin,pad_uuid=uid,line=lines.get(uid),pcb=expected and expected[2],
                         graph=actual and actual[2],match=expected is not None and tuple(expected)==actual))
    rows=[]
    for ref,pin in sorted(pins.keys()|logical.keys()|group.keys()):
        key=ref,pin
        src=pins.get(key)
        observed=group[key]
        graph_net=logical.get(key)
        sch_net=src and src["net"]
        if not src:
            status="local_fiducial" if (ref=="U1" and pin in ("L-FID1","L-FID2","L-FID3")
                and key in logical and graph_net is None and len(observed)==1 and observed[0][0] is None) else "missing_sch"
        elif not observed or key not in logical:
            status="missing_pcb"
        elif canonical(graph_net)!=sch_net or any(canonical(n)!=sch_net for n,_ in observed):
            status="mismatch"
        else:
            status="match" if graph_net==sch_net and all(n==sch_net for n,_ in observed) else "escaped"
        rows.append(dict(ref=ref,pin=pin,schematic=sch_net,logical=graph_net,
                         physical=[n for n,_ in observed],lines=[i for _,i in observed],status=status))
    return dict(summary=summary,parts=partrows,pads=pads,pins=rows)
