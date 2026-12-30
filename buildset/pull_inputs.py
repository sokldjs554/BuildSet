"""직접 연결된 두 단자 저항의 관측과 공칭 저항 계산."""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
import re

from .builder import KnowledgeGraph
from .ontology import Footprint
from .voltage_rule import Verdict


@dataclass(frozen=True, slots=True)
class ResistorBranch:
    footprint_id: str
    ends: tuple[str | None, str | None]
    ohms: Fraction | None
    dnp: bool


def resistor_branches(
    graph: KnowledgeGraph, resistor_ids: tuple[str, ...],
) -> tuple[ResistorBranch, ...]:
    """호출자가 저항으로 확인한 부품만 읽는다. 판정 단위는 패드가 아닌 단자다."""
    if type(graph) is not KnowledgeGraph:
        raise TypeError("graph must be KnowledgeGraph")
    if len(set(resistor_ids)) != len(resistor_ids):
        raise ValueError("duplicate resistor ID")
    terms = defaultdict(list)
    nets = {}
    for source, relation, target in graph.iter_edges():
        if relation == "has_terminal":
            terms[source].append(target)
        elif relation == "connected_to":
            nets[source] = target

    branches = []
    for rid in resistor_ids:
        part = graph.get_node(rid)
        if type(part) is not Footprint:
            raise TypeError("resistor must be a Footprint")
        if len(terms[rid]) != 2:
            raise ValueError("expected exactly two resistor terminals")
        a, b = terms[rid]
        branches.append(ResistorBranch(
            rid, (nets.get(a), nets.get(b)), parse_ohms(part.value), part.dnp_flag,
        ))
    return tuple(branches)


def parse_ohms(text: str) -> Fraction | None:
    """지원하는 공칭 표기만 변환한다. 지원하지 않는 표기는 미상으로 둔다."""
    value = text.strip()
    value = re.sub(r"(?:/[0-9]+(?:\.[0-9]+)?%)?/R[0-9]{4}$", "", value)
    value = value.removesuffix("Ω").strip()
    scale = {"":1, "R":1, "r":1, "k":1000, "K":1000, "M":1000000}
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([RrkKM]?)", value)
    if match:
        number, unit = match.groups()
        return Fraction(number) * scale[unit]
    match = re.fullmatch(r"([0-9]*)([RrkKM])([0-9]+)", value)
    if match:
        whole, unit, tail = match.groups()
        return Fraction((whole or "0") + "." + tail) * scale[unit]
    return None


def parallel_ohms(values: tuple[Fraction | None, ...]) -> Fraction | None:
    """같은 두 Net 사이 공칭 저항만 합성한다. 0옴 링크는 따로 처리한다."""
    if any(r is not None and r <= 0 for r in values):
        raise ValueError("parallel branches require positive resistances")
    if not values or None in values:
        return None
    return 1 / sum(Fraction(1, r) for r in values)


def above_minimum(value: Fraction | None, minimum: Fraction) -> Verdict:
    """데이터시트의 엄격한 초과 조건을 공칭값으로 평가한다."""
    if value is None:
        return "unknown"
    return "pass" if value > minimum else "fail"
