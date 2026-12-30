"""지정한 신호의 직접 저항 경로를 전원과 접지별로 나눠 검토한다."""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from buildset.builder import KnowledgeGraph
from buildset.ontology import Net
from buildset.pull_inputs import above_minimum, parallel_ohms, resistor_branches
from buildset.voltage_rule import Verdict
from .pull_rule import PullKind, classify_pull_path


@dataclass(frozen=True, slots=True)
class PullGroup:
    kind: PullKind
    rail_id: str
    resistor_ids: tuple[str, ...]
    ohms: Fraction | None
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class PullReview:
    signal_id: str
    groups: tuple[PullGroup, ...]
    excluded_dnp: tuple[str, ...]
    links: tuple[str, ...]
    unresolved: tuple[str, ...]


def review_pulls(
    graph: KnowledgeGraph, *, resistor_ids: tuple[str, ...], signal_id: str,
    supply_ids: frozenset[str], ground_ids: frozenset[str], minimum: Fraction,
) -> PullReview:
    """그룹별 공칭값 비교만 한다. 미확정 경로와 링크는 별도 검토한다."""
    if type(graph) is not KnowledgeGraph:
        raise TypeError("graph must be KnowledgeGraph")
    if supply_ids & ground_ids or signal_id in supply_ids | ground_ids:
        raise ValueError("signal and rail roles must be disjoint")
    signal = graph.get_node(signal_id)
    if type(signal) is not Net:
        raise TypeError("signal must be a Net")
    for rid in supply_ids | ground_ids:
        rail = graph.get_node(rid)
        if type(rail) is not Net or rail.scope != signal.scope:
            raise ValueError("rail must be a Net in the same scope")
    grouped = defaultdict(list)
    dnp, links, unresolved = [], [], []
    for branch in resistor_branches(graph, resistor_ids):
        if signal_id not in branch.ends:
            continue
        if branch.dnp:
            dnp.append(branch.footprint_id)
            continue
        if branch.ohms == 0:
            links.append(branch.footprint_id)
            continue
        kind = classify_pull_path(signal_id=signal_id, ends=branch.ends,
            supply_ids=supply_ids, ground_ids=ground_ids)
        if kind == "unknown":
            unresolved.append(branch.footprint_id)
        elif kind in ("pull_up", "pull_down"):
            left, right = branch.ends
            rail_id = right if left == signal_id else left
            grouped[kind, rail_id].append(branch)
        elif kind != "other":
            raise ValueError("unsupported pull kind")
    groups = []
    for (kind, rail_id), members in grouped.items():
        ohms = parallel_ohms(tuple(r.ohms for r in members))
        groups.append(PullGroup(kind, rail_id, tuple(r.footprint_id for r in members),
                                ohms, above_minimum(ohms, minimum)))
    return PullReview(signal_id, tuple(groups), tuple(dnp), tuple(links), tuple(unresolved))
