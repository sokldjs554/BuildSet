"""GateMate Rev A single sheet. Read all PCB footprints (including non-electrical pads).
The schematic is never consulted while constructing the graph.
"""
import json
import re
from collections import Counter
from buildset.builder import GraphBuilder
from buildset.identity import (make_scope, make_net_id, make_footprint_id, make_pad_id,
                               classify_pad_identities)
from buildset.ontology import Footprint, Net, Pad
from buildset.connections import footprint_connections
from buildset.signal_review import review_signal_conflicts


class Form(list):
    pass


def forms(lines):
    # Only the net and footprint sections of this pinned KiCad 7 format.
    token = re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+')
    stack=[]
    for num,line in enumerate(lines,1):
        if not stack and not line.startswith(('  (footprint ', '  (net ')):
            continue
        for m in token.finditer(line):
            t=m[0]
            if t=='(':
                f=Form()
                f.line=num
                if stack:
                    stack[-1].append(f)
                stack.append(f)
            elif t==')':
                f=stack.pop()
                if not stack:
                    yield f
            else:
                stack[-1].append(json.loads(t,strict=False) if t.startswith('"') else t)
    if stack:
        raise ValueError("unterminated footprint")


def children(f,k):
    return [i for i in f if isinstance(i,Form) and i[0]==k]


def one(f,k,default=None):
    values=children(f,k)
    if not values:
        return default
    v,=values
    return v


def coords(f):
    at=one(f,'at')
    xyz=[float(n) for n in at[1:] if n!='unlocked']
    if len(xyz)==2:
        xyz.append(0.)
    return xyz


def parse_board(path):
    parts={}
    nets={}
    lines=path.read_text(encoding="utf8").splitlines()
    for f in forms(lines):
        if f[0]=="net":
            if f[1] in nets:
                raise ValueError("duplicate net code")
            nets[f[1]]=f[2]
            continue
        texts={x[1]:x[2] for x in children(f,"fp_text") if x[1] in ("reference","value")}
        ref=texts["reference"]
        if ref in parts:
            raise ValueError("duplicate PCB reference")
        pads=[]
        for i,p in enumerate(children(f,"pad")):
            n=one(p,"net")
            if n and nets[n[1]]!=n[2]:
                raise ValueError("pad net code disagrees with name")
            pads.append(dict(pin=p[1], order=i, at=coords(p), uuid=one(p,"tstamp")[1],
                             role=one(p,"pinfunction",[None,None])[1],pad_type=p[2],layers=one(p,"layers")[1:],
                             net=n[2] if n else None, line=n.line if n else p.line))
        parts[ref]=dict(uuid=one(f,'tstamp')[1],ref=ref,value=texts["value"],at=coords(f),
                        package=f[1],layer=one(f,"layer")[1],line=f.line,pads=pads,
                        path=one(f,"path",["",""])[1],dnp_flag="dnp" in one(f,"attr",[]))
    return dict(parts=parts,nets=[v for v in nets.values() if v],
                layout={k:sum(line.startswith('  ('+k+' ') for line in lines)
                        for k in ('segment','via','arc','zone')})


def make_graph(board, *, scope=None):
    if scope is None:
        scope=make_scope("olimex","GateMateA1-EVB","Rev-A")
    nets={name:Net(id=make_net_id(scope=scope,name=name),scope=scope,type="Net",name=name)
          for name in board["nets"]}
    if len(nets)!=len(board["nets"]):
        raise ValueError("duplicate net")
    nodes=list(nets.values())
    edges=[]
    for record in board["parts"].values():
        fp=Footprint(id=make_footprint_id(scope=scope,uuid=record["uuid"]),scope=scope,
                     type="Footprint",at=tuple(record["at"]),
                     **{k:record[k] for k in ("uuid","ref","value","package","layer","dnp_flag")})
        ps=record["pads"]
        pads=[]
        links={}
        for p,ident in zip(ps,classify_pad_identities(ps),strict=True):
            pad=Pad(id=make_pad_id(scope=scope,footprint_uuid=fp.uuid,identity=ident),scope=scope,
                    type="Pad",uuid=p["uuid"],identity_basis=ident.identity_basis,pin=p["pin"],
                    role=p["role"],at=tuple(p["at"]),order=p["order"],pad_type=p["pad_type"],
                    layers=tuple(p["layers"]))
            pads.append(pad)
            links[pad.id]=None if p["net"] is None else nets[p["net"]]
        result=footprint_connections(footprint=fp,pads=pads,net_by_pad=links)
        nodes.extend([fp,*pads,*result.terminals])
        edges.extend(result.edges)
    builder=GraphBuilder()
    summary=builder.add_nodes(nodes)
    if summary.created!=len(nodes):
        raise ValueError("node ID reused")
    return builder.build(edges=tuple(edges))


def graph_data(g):
    parts={p.id:p.ref for p in g.iter_nodes(node_type="Footprint")}
    nets={n.id:n.name for n in g.iter_nodes(node_type="Net")}
    connections={}
    owners={}
    for a,r,b in g.iter_edges():
        if r in ("on_net","connected_to"):
            connections[a]=nets[b]
        if r in ("has_pad","has_terminal"):
            owners[b]=parts[a]
    logical={(owners[t.id],t.pin):connections.get(t.id) for t in g.iter_nodes(node_type="Terminal")}
    physical={p.uuid:(owners[p.id],p.pin,connections.get(p.id)) for p in g.iter_nodes(node_type="Pad")}
    summary=dict(nodes=dict(Counter(x.type for x in g.iter_nodes())),
                 edges=dict(Counter(r for _,r,_ in g.iter_edges())),
                 conflicts=len(review_signal_conflicts(g)))
    return logical,physical,summary
