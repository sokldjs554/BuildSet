"""Join measured channels, simulated fault graphs and verified local generation."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictFloat

from .dc import CIRCUITS, adjacency, cases, diagnose
from .graphrag import Claim, complete, render_claims
from .traversal import iter_rail_paths

router = APIRouter()


class DCRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    circuit: Literal["uno", "parallel", "ladder", "bridge", "loaded"] = "uno"
    readings: dict[str, list[StrictFloat]] = Field(min_length=1, max_length=6)
    expanded: bool = False
    focus: Literal["diagnosis", "next_probe", "connection"] = "diagnosis"


def retrieve(c, report, focus):
    """Retrieval roots are observed probes, or the distinguishing probe.
    Follow compatible scenarios only, across resistor edges up to a clamped rail.
    """
    obs = report["observations"]
    matched = {
        r["key"]: r for r in report["ranked"] if r["key"] in report["candidates"]
    }
    target = report["next_probe"]
    roots = sorted(obs)
    if target:
        roots.append(target["node"])
    explanations = {}
    for fault in cases(c, report["expanded"]):
        if fault.key not in matched:
            continue
        network = adjacency(fault)
        active = dict(fault.fixed)
        paths = {}
        for probe in roots:
            if probe in active:
                paths[probe] = [[probe, "V+" if active[probe] else "GND"]]
                continue
            paths[probe] = []
            for path in iter_rail_paths(
                network, start=probe, rails=frozenset(active), max_hops=len(c.nodes) - 1
            ):
                nodes = [v for pair in zip(path.nets, path.resistors) for v in pair]
                end = path.nets[-1]
                paths[probe].append(nodes + [end, "V+" if active[end] else "GND"])
        explanations[fault.key] = dict(
            paths=paths,
            branches=fault.edges,
            contacts=active,
            estimates={n: matched[fault.key]["points"][n] for n in roots},
        )
    summary = " / ".join(f"{n} {obs[n]['mean']:.3f}" for n in sorted(obs))
    labels = " 또는 ".join(row["label"] for row in matched.values())
    claims = [
        Claim("관측 ADC 평균", summary, "OBS"),
        Claim("모델 내 후보", labels, "DC"),
    ]
    links = dict(OBS=obs, DC=explanations)
    if target and focus != "connection":
        n = target["node"]
        values = " / ".join(
            f"{row['label']} {row['points'][n]['adc']:.1f}"
            for row in matched.values()
            if n in row["points"]
        )
        claims.append(Claim(f"추가 측정 {n} 예상 ADC 값", values, "NEXT"))
        links["NEXT"] = target
    elif focus == "next_probe":
        claims.append(Claim("추가로 후보를 구별하는 지점", "없음", "DC"))
    elif len(matched) == 1:
        record = next(iter(explanations.values()))
        n = min(obs, key=lambda v: (v in record["contacts"], v))
        paths = record["paths"][n]
        if paths:
            claims.append(
                Claim(
                    f"{n} 연결 경로",
                    " / ".join(" → ".join(p) for p in paths[:2]),
                    "PATH",
                )
            )
            links["PATH"] = paths
    else:
        claims.append(Claim("원인 판정", "복수 후보로 보류", "DC"))
    return claims, links


def review(req, generate=complete):
    c = CIRCUITS[req.circuit]
    report = diagnose(c, req.readings, req.expanded)
    report.update(
        circuit=req.circuit, edges=c.edges, volts=c.volts, tolerance=c.tolerance
    )
    if report["status"] not in ("ambiguous", "model_match"):
        report["rag"] = dict(
            status="abstained",
            generated=False,
            answer="안정된 측정값과 회로 연결을 확인해 주세요.",
            citations={},
        )
        return report
    claims, links = retrieve(c, report, req.focus)
    question = {
        "diagnosis": "측정값으로 설명할 수 있는 결함 후보는 무엇인가요?",
        "next_probe": "어느 지점에서 후보가 구별되나요?",
        "connection": "측정 지점에서 전원까지의 경로는 무엇인가요?",
    }[req.focus]
    status, ok, answer = render_claims(question, claims, generate)
    report["rag"] = dict(
        status=status, generated=ok, answer=answer, citations=links, question=question
    )
    return report


@router.post("/api/dc/diagnose")
def analyze_dc(req: DCRequest):
    try:
        return review(req)
    except ValueError:
        raise HTTPException(422, "invalid DC observations") from None


@router.get("/api/dc/circuits")
def circuits():
    return {
        name: dict(nodes=c.nodes, edges=c.edges, volts=c.volts, high=c.high, low=c.low)
        for name, c in CIRCUITS.items()
    }
