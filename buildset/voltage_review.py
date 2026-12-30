"""명시한 단방향 신호 한 쌍의 연결을 확인하고 정적 전압을 검토한다."""
from dataclasses import dataclass, field

from .builder import KnowledgeGraph
from .ontology import Terminal
from .voltage_rule import VoltageInputs, VoltageResult, check_voltage_compatibility


def _margin(upper: int | None, lower: int | None) -> int | None:
    if upper is None or lower is None:
        return None
    return upper - lower


@dataclass(frozen=True, slots=True, kw_only=True)
class VoltageReview:
    driver_id: str = field(repr=False)
    receiver_id: str = field(repr=False)
    net_id: str = field(repr=False)
    inputs: VoltageInputs = field(repr=False)
    result: VoltageResult

    @property
    def high_margin_mv(self) -> int | None:
        return _margin(self.inputs.voh_min, self.inputs.vih_min)

    @property
    def low_margin_mv(self) -> int | None:
        return _margin(self.inputs.vil_max, self.inputs.vol_max)

    @property
    def upper_margin_mv(self) -> int | None:
        # HIGH 최저 전압만으로 상한 위반을 알더라도 실제 상한 여유는 미상이다.
        return _margin(self.inputs.vin_max, self.inputs.vout_max)


def review_voltage(
    graph: KnowledgeGraph,
    *,
    driver_id: str,
    receiver_id: str,
    inputs: VoltageInputs,
) -> VoltageReview:
    """검증된 그래프에서 같은 신호의 두 단자를 찾는다.

    송수신 방향과 수치가 해당 동작 조건에 맞는지는 호출자가 확인해야 한다.
    핀 이름이나 전원 이름으로 방향과 전압을 추정하지 않는다.
    """
    if type(graph) is not KnowledgeGraph:
        raise TypeError("graph must be KnowledgeGraph")
    if type(inputs) is not VoltageInputs:
        raise TypeError("inputs must be VoltageInputs")
    driver = graph.get_node(driver_id)
    receiver = graph.get_node(receiver_id)
    if type(driver) is not Terminal or type(receiver) is not Terminal:
        raise TypeError("both endpoints must be Terminal nodes")
    if driver.id == receiver.id:
        raise ValueError("driver and receiver must be distinct")
    nets = {}
    for source, relation, target in graph.iter_edges():
        if relation == "connected_to" and source in (driver.id, receiver.id):
            nets[source] = target
            if len(nets) == 2:
                break
    if len(nets) != 2 or nets[driver.id] != nets[receiver.id]:
        raise ValueError("both terminals must have the same confirmed net")
    return VoltageReview(
        driver_id=driver.id, receiver_id=receiver.id, net_id=nets[driver.id],
        inputs=inputs, result=check_voltage_compatibility(inputs),
    )
