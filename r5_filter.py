"""GateMate Rev A, local VDD_CORE to /VDD_PLL ideal RC experiment.
Run in the submission with python r5_filter.py. No board files are modified.
"""
import csv
import json
import math
from pathlib import Path

from whole.board import make_graph, graph_data
from whole.compare import schematic
from whole.sources import check, load

ROOT = Path(__file__).resolve().parent
R5 = ROOT / "r5"
CAPS = {"C39": 2.2e-6, "C40": 100e-9, "C41": 1e-9}
C = sum(CAPS.values())
RS = (1.3, 22)
PLL = "/VDD_PLL"
VALUES = {"R5":"1.3R/1%/R0402", "C39":"2.2uF/6.3V/20%/X5R/C0402",
          "C40":"100nF/10V/20%/X5R/C0402", "C41":"1nF/50V/10%/X7R/C0402",
          "U1":"CCGM1A1(FBGA-324)"}
NET = {("R5","1"):"VDD_CORE", ("R5","2"):PLL, ("U1","P16"):PLL}
for ref in CAPS:
    NET[ref,"1"]="GND"
    NET[ref,"2"]=PLL

def topology(board, sch):
    parts, pins = sch
    logical, physical, summary = graph_data(make_graph(board))
    for ref,value in VALUES.items():
        p = board["parts"][ref]
        if p["dnp_flag"] or p["value"] != value or parts[ref]["value"] != value:
            raise ValueError(f"{ref} value or population differs")
    expected = {k for k,v in NET.items() if v == PLL}
    if ({k for k,v in pins.items() if v["net"] == PLL} != expected or
        {k for k,v in logical.items() if v == PLL} != expected or
        sorted((r,i) for r,i,v in physical.values() if v == PLL) != sorted(expected)):
        raise ValueError("PLL topology changed")
    links = []
    for (ref,pin),net in NET.items():
        pad, = [p for p in board["parts"][ref]["pads"] if p["pin"] == pin]
        if not (net == pins[ref,pin]["net"] == pad["net"] == logical[ref,pin]
                and physical[pad["uuid"]] == (ref,pin,net)):
            raise ValueError(f"{ref}.{pin} net differs")
        links.append(dict(ref=ref,pin=pin,net=net,pcb_line=pad["line"]))
    return dict(graph=summary,links=links,values=VALUES)

def source():
    ev = ROOT / "evidence"
    check(ev)
    return topology(load(ev/"board.json"), schematic(ev/"net.xml"))

def gain(r,f,c=C):
    return 1/math.hypot(1,2*math.pi*f*r*c)

def step(r,t,c=C):
    """Ohms. Response to a unit load-current step, positive means droop."""
    return -r*math.expm1(-max(t,0)/(r*c))

def sample(r,f,c=C,vin=1,current=.001,pp=.020,vmin=.95):
    g = gain(r,f,c)
    dc = vin-r*current
    return dict(R_ohm=r, C_uF=c*1e6, f_Hz=f, tau_us=1e6*r*c,
        fc_Hz=1/(2*math.pi*r*c), gain=g, gain_dB=20*math.log10(g),
        phase_deg=-math.degrees(math.atan(2*math.pi*f*r*c)), Zout_ohm=r*g,
        vin_V=vin, load_mA=current*1000, in_mVpp=pp*1000, out_mVpp=pp*g*1000,
        dc_V=dc, trough_V=dc-pp*g/2, peak_V=dc+pp*g/2,
        lower_margin_mV=(dc-pp*g/2-vmin)*1000,
        limit_by_vmin_mA=(vin-vmin-pp*g/2)*1000/r,
        droop_10us_mV_per_mA=step(r,10e-6), droop_100us_mV_per_mA=step(r,100e-6))

def spice_results():
    def data(name):
        return [tuple(map(float,line.split())) for line in
                (R5/(name+".dat")).read_text().splitlines() if line.strip()]
    ac, op, trans = map(data, ("ac","op","load"))
    if len(op)!=1 or len(ac)!=201 or len(trans)<1000 or trans[-1][0]<149e-6:
        raise ValueError("missing SPICE data")
    # Exact convolution for the 1 ns linear edges of the load pulse.
    def ramp(r,t):
        dt=1e-9
        if t<=0: return 0
        if t<=dt: return r*(t-r*C*step(r,t)/r)/dt
        return r*(1-math.exp(-(t-dt)/(r*C))*step(r,dt)*C/dt)
    metrics = []
    for j,r in enumerate(RS,1):
        dc = 1-.001*r
        def voltage(t):
            return dc-.001*(ramp(r,t-1e-6)-ramp(r,t-101.001e-6))
        errors = dict(R_ohm=r, abs_dc_V=abs(op[0][j]-dc),
            max_abs_ac_gain=max(abs(row[j]-gain(r,row[0])) for row in ac),
            max_abs_tran_V=max(abs(row[j]-voltage(row[0])) for row in trans))
        if not (errors["abs_dc_V"]<1e-9 and errors["max_abs_ac_gain"]<1e-8 and
                errors["max_abs_tran_V"]<1e-6):
            raise ValueError(errors)
        metrics.append(errors)
    return dict(frequencies=len(ac), transient_points=len(trans), errors=metrics)

def main():
    report = dict(evidence=source(), spice=spice_results(),
                  example=[sample(r,100000) for r in RS])
    rows = [sample(r,f,c,current=i) for c in (C,.8*C,1.2*C)
            for i in (.001,.003) for f in (100,1000,10000,50000,100000,500000,1000000)
            for r in RS]
    with (R5/"R5-analysis.csv").open("w",newline="",encoding="utf-8-sig") as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (R5/"results.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(report["spice"])
    for r in RS:
        print(sample(r,100000))
        print([round(sample(r,f)["out_mVpp"],5) for f in (1000,10000,100000,1000000)])

if __name__ == "__main__":
    main()
