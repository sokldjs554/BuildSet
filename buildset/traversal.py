"""E-3-7. 아래 A, B, C 세 함수의 본문을 작성한다. 표준 라이브러리만 사용한다."""
from collections import deque
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from buildset.pull_inputs import ResistorBranch

# ResistorBranch(footprint_id, ends, ohms, dnp)
# ends는 양쪽 Net ID의 튜플. 연결이 확정되지 않은 쪽은 None이다.
Step = tuple[str, str]  # (다음 Net ID, 거쳐 갈 저항의 Footprint ID)
Adjacency = Mapping[str, tuple[Step, ...]]


@dataclass(frozen=True, slots=True)
class Route:
    """nets[i]와 nets[i+1] 사이에 resistors[i]가 있다."""
    nets: tuple[str, ...]
    resistors: tuple[str, ...]


def build_adjacency(branches: tuple[ResistorBranch, ...]) -> dict[str, tuple[Step, ...]]:
    """A. 두 단자 저항 관측을 양방향 인접 리스트로 바꾼다.

    1. DNP, 양단 중 하나라도 None, 양단이 같은 Net이면 제외한다.
    2. 0 Ω 또는 값 미상도 양단이 확인됐다면 경로 후보에 넣는다.
    3. 같은 Net 쌍에 저항이 여러 개면 각각 유지한다. 입력에서 저항 ID는 유일하다.
    4. 각 이웃 목록을 (다음 Net ID, 저항 ID) 순으로 정렬해 tuple로 고정한다.
       사용 가능한 간선이 없는 Net은 결과에 키를 만들지 않는다.
    """
    # 이웃은 (다음 Net ID, 저항 ID)의 목록이다. 다음 Net을 키로 하는 사전을 쓰면
    # 병렬 저항이 서로 덮어쓴다.
    neighbors: dict[str, list[Step]] = {}

    for branch in branches:
        first, second = branch.ends

        # 1. 미실장, 연결 미확정, 양단이 같은 Net인 저항은 제외한다.
        if branch.dnp or first is None or second is None or first == second:
            continue

        # 2. 저항값은 보지 않는다. 0 Ω과 미상도 연결 관측으로 남긴다.
        # 3. 저항에는 방향이 없으므로 양쪽에 한 건씩 기록한다.
        neighbors.setdefault(first, []).append((second, branch.footprint_id))
        neighbors.setdefault(second, []).append((first, branch.footprint_id))

    # 4. 입력 순서와 무관하게 (다음 Net ID, 저항 ID) 순으로 고정한다.
    return {net: tuple(sorted(steps)) for net, steps in neighbors.items()}


def shortest_rail_path(
    adjacency: Adjacency, *, start: str, rails: frozenset[str],
) -> Route | None:
    """B. BFS로 저항을 가장 적게 거쳐 도달하는 전원·접지 경로 하나를 찾는다.

    start는 rails에 속하지 않는다. 처음 도달한 rail에서 멈춘다.
    길이가 같으면 이웃 순서에 따라 먼저 발견한 경로를 택한다.
    경로가 없으면 None. 전역 방문 기록과 부모 정보를 사용해 경로를 복원한다.
    입력을 변경하지 않는다. start가 adjacency에 없을 수 있다.
    """
    # 발견한 Net마다 (이전 Net ID, 거쳐 온 저항 ID)를 남긴다. 출발점은 None이다.
    # 키가 있으면 이미 발견한 Net이므로 방문 기록을 겸한다.
    parents: dict[str, Step | None] = {start: None}
    queue = deque([start])

    while queue:
        current = queue.popleft()

        # 간선이 없는 Net은 adjacency에 키가 없다.
        for neighbor, resistor in adjacency.get(current, ()):
            # 1. 방문 표시는 큐에 넣을 때 한다. 최초로 발견한 부모를 유지한다.
            if neighbor in parents:
                continue
            parents[neighbor] = (current, resistor)

            # 2. FIFO라서 가까운 Net부터 발견한다. 처음 만난 rail이 가장 가깝다.
            if neighbor in rails:
                return _restore_route(parents, neighbor)

            queue.append(neighbor)

    # 3. 도달할 수 있는 Net을 모두 봤지만 rail이 없다.
    return None


def _restore_route(parents: Mapping[str, Step | None], end: str) -> Route:
    """부모 정보를 도착점에서 거꾸로 따라간 뒤 출발점부터의 순서로 뒤집는다."""
    nets = [end]
    resistors: list[str] = []

    while (step := parents[nets[-1]]) is not None:
        previous, resistor = step
        nets.append(previous)
        resistors.append(resistor)

    return Route(tuple(reversed(nets)), tuple(reversed(resistors)))


def iter_rail_paths(
    adjacency: Adjacency, *, start: str, rails: frozenset[str], max_hops: int,
) -> Iterator[Route]:
    """C. DFS로 max_hops개 이하의 저항을 지나는 단순 경로를 하나씩 yield한다.

    start는 rails에 속하지 않는다. max_hops는 0 이상의 정수다.
    한 경로에서 같은 Net을 두 번 지나지 않는다. 다른 경로에서는 재사용할 수 있다.
    각 분기는 첫 rail에 도달하면 끝낸다. 이웃 순서를 지키고 병렬 저항을 구분한다.
    경로가 없으면 아무것도 내놓지 않는다. 입력은 변경하지 않는다.
    """
    # 저항을 하나도 지날 수 없으면 rail에 닿을 수 없다.
    if max_hops < 1:
        return

    # 현재 경로. visited는 nets와 같은 내용이고, 포함 여부를 빨리 보려고 둔다.
    nets = [start]
    resistors: list[str] = []
    visited = {start}

    # 재귀 대신 명시적 스택을 쓴다. nets의 각 Net에서 아직 보지 않은 이웃이다.
    stack = [iter(adjacency.get(start, ()))]

    while stack:
        step = next(stack[-1], None)

        # 1. 이 Net의 이웃을 모두 봤다. 들어올 때 더한 상태를 되돌린다.
        if step is None:
            stack.pop()
            visited.remove(nets.pop())
            if resistors:  # 출발점에는 거쳐 온 저항이 없다.
                resistors.pop()
            continue

        neighbor, resistor = step

        # 2. 현재 경로에 있는 Net은 다시 지나지 않는다.
        if neighbor in visited:
            continue

        # 3. rail에 도달하면 분기를 끝낸다. 현재 경로에는 넣지 않으므로 되돌릴 것도 없다.
        #    새 튜플로 복사해 이후 탐색이 이미 내놓은 경로를 바꾸지 못하게 한다.
        if neighbor in rails:
            yield Route((*nets, neighbor), (*resistors, resistor))
            continue

        # 4. 이 Net에 들어간 뒤에도 저항을 하나 더 지날 수 있을 때만 들어간다.
        if len(resistors) + 1 < max_hops:
            nets.append(neighbor)
            resistors.append(resistor)
            visited.add(neighbor)
            stack.append(iter(adjacency.get(neighbor, ())))
