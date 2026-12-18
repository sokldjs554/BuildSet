"""05 Ontology · 선언된 문서 생성 관계와 원천 그룹을 검증한다."""

from collections import deque


def validate_edges(case: dict) -> bool:
    """문서 → 원천 관계가 유효하고 모든 부분 그래프에 순환이 없으면 True.

    origins 자체도 생성 관계의 선언이다. edges에는 그 일부만 있어도 되지만,
    알려진 ID와 선언된 방향을 따라야 한다. 중복 간선은 한 번만 계산한다.
    잘못된 구조나 모순은 False로 반환하며 입력은 변경하지 않는다.
    """
    if not isinstance(case, dict):
        return False

    origins = case.get("origins")
    edges = case.get("edges")
    if not isinstance(origins, dict) or not isinstance(edges, (list, tuple)):
        return False
    if any(
        not isinstance(node, str) or not node.strip()
        for relation in origins.items()
        for node in relation
    ):
        return False

    nodes = set(origins) | set(origins.values())
    relations = set(origins.items())
    for edge in edges:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            return False
        document, origin = edge
        if any(not isinstance(node, str) or not node.strip() for node in edge):
            return False
        if document not in nodes or origin not in nodes:
            return False
        if origins.get(document) != origin:
            return False
        relations.add((document, origin))

    successors = {node: [] for node in nodes}
    indegrees = dict.fromkeys(nodes, 0)
    for document, origin in relations:
        if document == origin:
            return False
        successors[document].append(origin)
        indegrees[origin] += 1

    ready = deque(node for node in nodes if indegrees[node] == 0)
    visited = 0
    while ready:
        document = ready.popleft()
        visited += 1
        for origin in successors[document]:
            indegrees[origin] -= 1
            if indegrees[origin] == 0:
                ready.append(origin)
    return visited == len(nodes)


def group_lineage(case: dict) -> int | None:
    """유효한 origins에 명시된 고유 원천 수를 반환하고, 잘못된 입력은 보류한다.

    빈 그래프는 0, 유효하지 않은 그래프는 None이다. 상위 조상을 추정하거나
    문서를 삭제하지 않으며, 원천 수가 통계적 독립성을 보장하지는 않는다.
    """
    if not validate_edges(case):
        return None
    return len(set(case["origins"].values()))
