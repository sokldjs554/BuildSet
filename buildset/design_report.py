"""설계 검토에 쓰는 판정과 근거. 보고서에 담긴 설계 값은 일반 로그용이 아니다."""
from dataclasses import dataclass

from .builder import KnowledgeGraph
from .signal_review import review_signal_conflicts
from .voltage_rule import Verdict, VoltageInputs
from .voltage_review import review_voltage


@dataclass(frozen=True, slots=True)
class Finding:
    rule: str
    verdict: Verdict
    target: str
    evidence: str
    source: str
    action: str

    def __post_init__(self):
        if self.verdict not in ("pass", "fail", "unknown"):
            raise ValueError("unsupported verdict")


@dataclass(frozen=True, slots=True)
class DesignReport:
    project: str
    scope: str
    items: tuple[Finding, ...]


def terminal_names(graph: KnowledgeGraph):
    return {t: f"{graph.get_node(s).ref}.{graph.get_node(t).pin}"
            for s, r, t in graph.iter_edges() if r == "has_terminal"}


def signal_findings(graph: KnowledgeGraph) -> tuple[Finding, ...]:
    conflicts = review_signal_conflicts(graph)
    n = sum(1 for _ in graph.iter_nodes(node_type="Terminal"))
    if not conflicts:
        return (Finding("signal", "pass" if n else "unknown", "단자별 신호 연결",
                       f"단자 {n}개에서 복수 신호와 부분 연결 충돌을 검사했습니다." if n else "검사할 단자가 없습니다.",
                       "단자별 패드와 신호 연결 기록",
                       "필수 핀의 미연결 여부는 별도 검사 대상입니다."),)
    labels = {"multiple_nets": "복수 신호", "partial_connection": "부분 연결"}
    items = []
    names = terminal_names(graph)
    for conflict in conflicts:
        obs = conflict.observation
        details = [f"패드 순번 {graph.get_node(p).order} → " +
                   (graph.get_node(net).name if net is not None else "미연결")
                   for p, net in obs.pads]
        kinds = " · ".join(labels[k] for k in conflict.kinds)
        items.append(Finding("signal", "fail", names[obs.terminal_id],
                             kinds + " / " + ", ".join(details), "단자별 패드와 신호 연결 기록",
                             "원본 회로도와 PCB에서 같은 핀의 모든 패드 연결을 대조하세요."))
    return tuple(items)


def voltage_finding(graph: KnowledgeGraph, *, driver_id: str, receiver_id: str,
                    inputs: VoltageInputs, source: str) -> Finding:
    """방향을 확인한 단방향 단자 쌍과 해당 조건의 전압 자료가 있을 때 사용한다."""
    v = review_voltage(graph, driver_id=driver_id, receiver_id=receiver_id, inputs=inputs)
    names = terminal_names(graph)
    target = f"{names[driver_id]} → {graph.get_node(v.net_id).name} → {names[receiver_id]}"
    def detail(label, status, margin):
        value = "여유 미상" if margin is None else f"{margin} mV"
        return f"{label} {status} ({value})"
    parts = [detail("HIGH", v.result.high, v.high_margin_mv),
             detail("LOW", v.result.low, v.low_margin_mv),
             detail("상한", v.result.upper, v.upper_margin_mv)]
    if v.result.upper == "fail" and v.upper_margin_mv is None:
        parts.append(f"VOH 최저 {inputs.voh_min} mV > 입력 상한 {inputs.vin_max} mV")
    return Finding("voltage", v.result.overall, target, " · ".join(parts), source,
                   "HIGH, LOW, 입력 상한의 여유를 동일한 동작 조건에서 확인하세요.")
