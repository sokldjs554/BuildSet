"""여기서 terminal_is_consistent()의 본문만 작성하세요."""
from collections import Counter

from buildset.ontology import Terminal
from buildset.terminal_rule import Edge, terminal_edges


def terminal_is_consistent(
    terminal: Terminal,
    pads: tuple[tuple[str, str | None], ...],
    edges: tuple[Edge, ...],
) -> bool:
    """저장된 단자 상태와 관계가 패드 관측과 모두 일치하면 True.

    pads는 같은 부품과 핀에 속한 (패드 ID, 신호 ID 또는 None) 전체다.
    edges는 저장된 단자의 realized_by와 connected_to 관계다.

    1. 대응하는 패드가 없으면 False.
    2. 앞에서 작성한 terminal_edges()로 기대 상태와 관계를 다시 구한다.
    3. 상태가 맞고, 관계의 순서를 무시하되 개수까지 맞아야 True.
       정확히 기록된 conflict와 unconnected도 무결한 기록이다.
    """
    # 1. 대응하는 패드가 없으면 근거가 없는 단자다.
    #    terminal_edges()는 패드가 하나 이상이라고 전제하므로 부르기 전에 막는다.
    if not pads:
        return False

    # 2. 패드 관측에서 기대 상태와 관계를 다시 계산
    #    저장된 상태는 계산에 쓰지 않는다. 확인할 대상이지 근거가 아니다.
    expected_status, expected_edges = terminal_edges(terminal.id, pads)

    # 3. 저장된 상태 비교
    if terminal.status != expected_status:
        return False

    # 저장된 관계 비교
    #    순서는 무시하고 개수는 확인한다. 집합으로 비교하면 중복 저장을 놓친다.
    return Counter(edges) == Counter(expected_edges)
