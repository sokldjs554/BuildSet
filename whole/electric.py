"""Board-specific hypotheses. A rail endpoint alone does not establish a resistor's function."""
from collections import Counter
from fractions import Fraction
from buildset.pull_inputs import ResistorBranch, resistor_branches, parse_ohms
from buildset.pull_rule import classify_pull_path
from buildset.traversal import build_adjacency, shortest_rail_path
from buildset.constraint_rule import PullObservation
from buildset.trace_rule import trace_pull_constraint
from next_datasheet.gatemate import load_rule

SUPPLY=frozenset(("+1V2","+1V8","+2V5","+3V3","+5V_USB","/+1V1","VDD_CORE","VDD_EB",
                  "VDD_NA","VDD_NB","/VDD_PLL","/VDD_SER","/VDD_SER_PLL"))
GND=frozenset(["GND"])
RAILS=SUPPLY|GND
VOLT={"+2V5":2500,"+3V3":3300,"+1V2":1200,"+1V8":1800,"+5V_USB":5000}
ARRAY="RA1206_(4x0603)_4B8_Smashed"


def analyze(g,board,logical,sch):
    parts,pins=sch
    rule=load_rule()
    fps={f.ref:f for f in g.iter_nodes(node_type="Footprint")}
    refs={f.id:f.ref for f in fps.values()}
    ids=tuple(fps[r].id for r,c in parts.items() if c["lib"]=="OLIMEX_RCL" and c["symbol"] in ("R","R_Small"))
    branches=[]
    for b in resistor_branches(g,ids):
        ref=refs[b.footprint_id]
        branches.append((ref,ref,b.ohms,tuple(g.get_node(e).name if e else None for e in b.ends)))
    for ref,c in parts.items():
        if c["lib"]=="OLIMEX_RCL" and c["symbol"]==ARRAY:
            for unit in range(1,5):
                ends=tuple(logical[ref,f"{unit}.{x}"] for x in (1,2))
                branches.append((ref,f"{ref}.{unit}",parse_ohms(fps[ref].value.split("_")[-1]),ends))
    rows=[]
    active=[]
    for ref,name,ohms,ends in sorted(branches):
        fp=fps[ref]
        na=fp.value.startswith("NA(")
        disabled=na or fp.dnp_flag
        kind="other"
        if disabled:
            kind="option"
        elif ohms==0:
            kind="link"
        elif None in ends or ohms is None:
            kind="unknown"
        elif all(x in RAILS for x in ends):
            kind="rail_pair"
        else:
            signal=next(x for x in ends if x not in RAILS)
            kind=classify_pull_path(signal_id=signal,ends=ends,supply_ids=SUPPLY,ground_ids=GND)
        rows.append(dict(ref=name,a=ends[0],b=ends[1],value=fp.value,ohms=float(ohms) if ohms is not None else None,
                         kind=kind,line=board["parts"][ref]["line"]))
        if not disabled:
            active.append(ResistorBranch(name,ends,ohms,False))
    adj=build_adjacency(tuple(active))
    paths=[]
    for net in sorted(set(board["nets"])-RAILS):
        p=shortest_rail_path(adj,start=net,rails=RAILS)
        paths.append(dict(signal=net,rails=p.nets[-1] if p else None,
                          hops=len(p.resistors) if p else None,via=list(p.resistors) if p else []))
    # TI SCES643L, PW (TSSOP-20), Table 4-1 and recommended conditions §5.3.
    pw={**dict(zip(("1","3","4","5","6","7","8","9"),("A1","A2","A3","A4","A5","A6","A7","A8"))),
        **dict(zip(("20","18","17","16","15","14","13","12"),("B1","B2","B3","B4","B5","B6","B7","B8")))}
    supplies=[]
    signals=[]
    for ref in ("U5","U6"):
        fp=fps[ref]
        if fp.value!="TXB0108PWR(TSSOP-20)" or parts[ref]["symbol"]!=fp.value:
            raise ValueError("unverified TXB0108 mapping")
        sources={p["pin"]:p for p in board["parts"][ref]["pads"]}
        a,b=[VOLT.get(logical[ref,p]) for p in ("2","19")]
        vpass=(1200<=a<=3600 and 1650<=b<=5500 and a<=b) if a is not None and b is not None else None
        supplies.append(dict(ref=ref,vcca_mv=a,vccb_mv=b,nominal_ok=vpass,
                             operating_bounds="unknown",signal_levels="unknown"))
        for pin,role in pw.items():
            net=logical[ref,pin]
            if pins[ref,pin]["function"]!=role or sources[pin]["role"]!=role:
                raise ValueError("TXB0108 pin map mismatch")
            direct=[]
            for other,res in adj.get(net,()):
                if other not in RAILS:
                    continue
                branch=next(x for x in active if x.footprint_id==res)
                direction=classify_pull_path(signal_id=net,ends=branch.ends,supply_ids=SUPPLY,ground_ids=GND)
                trace=trace_pull_constraint(rule,PullObservation(device=rule.device,pin_role="data_io",
                                            direction=direction,bounds_ohms=None))
                direct.append(dict(resistor=res,rail=other,nominal=float(branch.ohms) if branch.ohms is not None else None,
                                   threshold_ohms=float(rule.limit_ohms),verdict=trace.verdict,
                                   reasons=list(trace.reasons)))
            signals.append(dict(ref=ref,pin=pin,role=role,net=net,line=sources[pin]["line"],direct=direct))
    affected=next(x for x in rows if x["ref"]=="R5")
    return dict(resistors=rows,kinds=dict(Counter(x["kind"] for x in rows)),paths=paths,
                supplies=supplies,signals=signals,rail_names=sorted(RAILS),
                advisory=dict(r5=affected, matches_early_design=affected["ohms"]==1.3 and
                              set((affected["a"],affected["b"]))=={"VDD_CORE","/VDD_PLL"},
                              fix_ohms=22,affected_unit="unknown"))
