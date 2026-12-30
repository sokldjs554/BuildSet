"""E-3-3-C-3. python experiment_batch_registration.py

web/facts.json의 실제 설계 자료(GateMate 여섯 부품)로 Footprint, Pad, Terminal, Net을
만들어 GraphBuilder.add_nodes()에 넣어 본다. 결과를 저장하지는 않는다.

    A. 전체 일괄 등록
    B. 동일 묶음 재등록
    C. 부품별 분할 등록
    D. 같은 ID에 다른 내용 (E-1의 R26/R28 문제)
    E. 설계 판본 두 개와 실패한 판본의 폐기

Net은 일부러 중복을 없애지 않고 신호가 있는 패드마다 하나씩 만든다. 같은 신호의
Net 객체는 ID와 내용이 같다. 이 반복을 Builder가 어떻게 세는지 본다.

관계는 아직 없다. Pad와 Terminal의 ID, 소유 부품은 여기서 확인하지 않는다.
graph.py와 adapters.py는 쓰지 않는다.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

from buildset.builder import (
    BatchRegistrationError,
    GraphBuilder,
    NodeIdConflictError,
    NodeIdMismatchError,
)
from buildset.identity import make_net_id, make_scope, make_terminal_id
from buildset.ontology import Footprint, Net, Pad, Terminal

# 앞 단계 실험의 Footprint, Pad 생성 방식을 그대로 쓴다.
from experiment_expected_pad_ids import build_design

ROOT = Path(__file__).resolve().parent

# 부품별 묶음을 등록하는 순서
PART_ORDER = ("U5", "R26", "R27", "UEXT1", "U6", "R5")

# 논리적 단자 판정 규칙. D단계의 logical_terminals()와 같은 규칙이다.
TERMINAL_RULE = "logical_terminals/1"
NO_NET = ""

failures = []


def check(label, actual, expected):
    """실제 값과 기대값을 한 줄로 보여 주고, 다르면 기록한다."""
    mark = "일치" if actual == expected else "불일치"
    if actual != expected:
        failures.append(label)
    print(f"  {label:<34} {actual!s:<22} (기대 {expected}) {mark}")


# ------------------------------------------------------------ 생성 경로


def signal_of(source_pad):
    """원본 패드의 신호 이름. 없으면 NO_NET이다. 이름은 고치지 않는다."""
    net = source_pad.get("net")
    if not isinstance(net, str) or not net.strip():
        return NO_NET
    return net


def terminal_models(scope, footprint_uuid, source_pads):
    """같은 부품의 같은 핀 번호를 하나의 Terminal로 묶는다.

    핀 번호가 없는 패드는 어느 단자인지 말할 수 없으므로 제외한다.
    상태는 그 핀의 패드들이 주장하는 신호의 집합으로 정한다.
        신호 없음만 있다       unconnected
        신호가 하나다          ok
        그 밖 (서로 모순됨)    conflict
    """
    signals_by_pin = {}

    for source in source_pads:
        pin = source.get("pin")
        if pin is None or not str(pin).strip():
            continue
        signals_by_pin.setdefault(str(pin), set()).add(signal_of(source))

    terminals = []

    for pin, signals in signals_by_pin.items():
        if signals == {NO_NET}:
            status = "unconnected"
        elif len(signals) == 1:
            status = "ok"
        else:
            status = "conflict"

        terminals.append(
            Terminal(
                id=make_terminal_id(
                    scope=scope,
                    footprint_uuid=footprint_uuid,
                    pin=pin,
                ),
                type="Terminal",
                scope=scope,
                pin=pin,
                status=status,
                rule=TERMINAL_RULE,
            )
        )

    return terminals


def net_models(scope, source_pads):
    """신호가 있는 패드마다 Net을 하나씩 만든다. 중복을 없애지 않는다."""
    nets = []

    for source in source_pads:
        name = signal_of(source)
        if name == NO_NET:
            continue

        nets.append(
            Net(
                id=make_net_id(scope=scope, name=name),
                type="Net",
                scope=scope,
                name=name,
            )
        )

    return nets


def part_bundles(facts, scope):
    """부품 이름 → 그 부품의 Footprint, Pad, Terminal, Net 목록."""
    design = build_design(facts, scope)
    bundles = {}

    for ref in PART_ORDER:
        board = facts["parts"][ref]["board"]
        footprint, pads = design[ref]

        bundles[ref] = [
            footprint,
            *pads,
            *terminal_models(scope, board["uuid"], board["pads"]),
            *net_models(scope, board["pads"]),
        ]

    return bundles


def all_nodes(bundles):
    """부품별 묶음을 등록 순서대로 이어 붙인 전체 입력."""
    return [node for ref in PART_ORDER for node in bundles[ref]]


def contents_of(nodes):
    return [node.model_dump() for node in nodes]


def describe(summary):
    return (
        summary.received,
        summary.created,
        summary.existing,
        summary.repeated_in_batch,
    )


def show_input(nodes):
    print("입력 — GateMate 여섯 부품")
    expected = {
        Footprint: (6, 6),
        Pad: (56, 56),
        Terminal: (56, 56),
        Net: (56, 37),
    }

    for node_class, counts in expected.items():
        same_type = [node for node in nodes if type(node) is node_class]
        distinct = len({node.id for node in same_type})
        check(
            f"{node_class.__name__} (객체, 서로 다른 ID)",
            (len(same_type), distinct),
            counts,
        )

    check("합계 (객체, 서로 다른 ID)", (len(nodes), len({node.id for node in nodes})), (174, 155))

    statuses = Counter(node.status for node in nodes if type(node) is Terminal)
    check("Terminal 상태", dict(statuses), {"ok": 56})

    # 같은 신호의 Net 객체는 ID도 내용도 같다.
    nets = [node for node in nodes if type(node) is Net]
    by_id = {}
    for net in nets:
        by_id.setdefault(net.id, []).append(net)
    unequal = sum(
        1
        for same_id in by_id.values()
        for net in same_id
        if net != same_id[0]
    )
    check("ID가 같은데 내용이 다른 Net", unequal, 0)

    scl = [net for net in nets if net.name == "/UEXT_SCL"]
    check("/UEXT_SCL의 Net 객체 수", len(scl), 3)
    check("/UEXT_SCL의 서로 다른 ID 수", len({net.id for net in scl}), 1)
    check("/UEXT_SCL의 별도 객체 수", len({id(net) for net in scl}), 3)
    print()


# -------------------------------------------------------------- 실험


def experiment_a(nodes, facts, original_facts):
    print("실험 A — 전체 일괄 등록")
    before = contents_of(nodes)

    builder = GraphBuilder()
    errors = 0

    try:
        summary = builder.add_nodes(nodes)
    except Exception as error:  # 실험 보고용. 어떤 예외든 건수로 센다.
        errors += 1
        print(f"  예외 발생: {type(error).__name__}")
        summary = None

    check("예외", errors, 0)

    if summary is not None:
        check("received", summary.received, 174)
        check("created", summary.created, 155)
        check("existing", summary.existing, 0)
        check("repeated_in_batch", summary.repeated_in_batch, 19)

    check("len(builder)", len(builder), 155)

    changed = sum(a != b for a, b in zip(before, contents_of(nodes), strict=True))
    changed += facts != original_facts
    check("입력 변경", changed, 0)
    print("  (반복 19 = Net 객체 56개 - 서로 다른 신호 37개)")
    print()

    return builder


def experiment_b(builder, nodes, facts, scope):
    print("실험 B — 동일 묶음 재등록")

    summary = builder.add_nodes(nodes)
    print("  같은 객체 174개")
    check("received", summary.received, 174)
    check("created", summary.created, 0)
    check("existing", summary.existing, 155)
    check("repeated_in_batch", summary.repeated_in_batch, 19)
    check("len(builder)", len(builder), 155)

    # 원본 자료에서 다시 만든, 내용이 같은 별도 객체
    copies = all_nodes(part_bundles(facts, scope))
    shared = sum(a is b for a, b in zip(nodes, copies, strict=True))
    equal = sum(a == b for a, b in zip(nodes, copies, strict=True))

    print("  내용이 같은 별도 객체 174개")
    check("앞의 입력과 같은 객체", shared, 0)
    check("앞의 입력과 내용이 같은 객체", equal, 174)

    summary = builder.add_nodes(copies)
    check("received", summary.received, 174)
    check("created", summary.created, 0)
    check("existing", summary.existing, 155)
    check("repeated_in_batch", summary.repeated_in_batch, 19)
    check("len(builder)", len(builder), 155)
    print()


def experiment_c(bundles):
    print("실험 C — 부품별 분할 등록")
    expected = {
        "U5": (61, 60, 0, 1),
        "R26": (7, 5, 2, 0),
        "R27": (7, 5, 2, 0),
        "UEXT1": (31, 21, 10, 0),
        "U6": (61, 57, 3, 1),
        "R5": (7, 7, 0, 0),
    }

    builder = GraphBuilder()
    totals = [0, 0, 0, 0]

    # 신호 이름 → 그 신호를 처음 등록한 부품
    first_part = {}
    notes = []

    print("  (received, created, existing, repeated_in_batch)")

    for ref in PART_ORDER:
        bundle = bundles[ref]
        summary = builder.add_nodes(bundle)
        check(ref, describe(summary), expected[ref])

        for position, value in enumerate(describe(summary)):
            totals[position] += value

        names = [node.name for node in bundle if type(node) is Net]
        twice = sorted(name for name, count in Counter(names).items() if count > 1)
        already = sorted({name for name in names if name in first_part})

        if twice:
            notes.append(f"{ref} 안에서 두 번 등장하는 신호: {twice}")
        if already:
            origin = Counter(first_part[name] for name in already)
            detail = ", ".join(f"{name}←{first_part[name]}" for name in already)
            notes.append(
                f"{ref}의 기존 신호 {len(already)}개 "
                f"(처음 등록한 부품별 {dict(origin)}): {detail}"
            )

        for name in names:
            first_part.setdefault(name, ref)

    check("합계", tuple(totals), (174, 155, 17, 2))
    check("len(builder)", len(builder), 155)

    print("  전체 등록과 비교: created 155 = 155, existing 0 → 17, repeated 19 → 2")
    check("existing + repeated (분할)", totals[2] + totals[3], 19)

    for note in notes:
        print(f"  {note}")
    print()


def experiment_d(nodes):
    print("실험 D — 같은 ID에 다른 내용 (R26/R28)")

    r26 = next(
        node
        for node in nodes
        if type(node) is Footprint and node.ref == "R26"
    )

    # 같은 scope, 같은 UUID, 같은 ID. ref만 다르다.
    r28 = Footprint(**{**r26.model_dump(), "ref": "R28"})

    check("scope가 같음", r28.scope == r26.scope, True)
    check("UUID가 같음", r28.uuid == r26.uuid, True)
    check("ID가 같음", r28.id == r26.id, True)
    check("ref", (r26.ref, r28.ref), ("R26", "R28"))

    conflicting = [*nodes, r28]
    check("전체 입력", len(conflicting), 175)

    builder = GraphBuilder()
    error = None

    try:
        builder.add_nodes(conflicting)
    except BatchRegistrationError as caught:
        error = caught

    check("예외", type(error).__name__, "BatchRegistrationError")

    if error is not None:
        check("index", error.index, 174)
        check("node_type", error.node_type, "Footprint")
        check("kind", error.kind, "id_conflict")
        check("원인 예외", type(error.__cause__).__name__, NodeIdConflictError.__name__)
        check("메시지에 R26, R28이 없음", "R26" not in str(error) and "R28" not in str(error), True)

    check("최종 노드 수", len(builder), 0)

    # 실패 뒤 정상 입력을 다시 등록한다.
    summary = builder.add_nodes(nodes)
    check("정상 입력 재등록 created", summary.created, 155)
    check("len(builder)", len(builder), 155)

    # 먼저 등록된 R26이 남아 있고, R28은 여전히 거부된다.
    check("R26 단일 재등록", builder.add_node(r26), False)

    try:
        builder.add_node(r28)
        rejected = False
    except NodeIdConflictError:
        rejected = True

    check("R28 단일 등록 거부", rejected, True)
    check("len(builder)", len(builder), 155)
    print("  (E-1에서는 나중에 온 R28이 R26을 덮어썼다. 지금은 묶음 전체가 취소된다.)")
    print()


def experiment_e(facts, scope_a, scope_b):
    print("실험 E — 설계 판본의 공개 원자성")
    bundles_a = part_bundles(facts, scope_a)
    bundles_b = part_bundles(facts, scope_b)
    nodes_a = all_nodes(bundles_a)
    nodes_b = all_nodes(bundles_b)

    check("두 판본의 scope가 다름", scope_a != scope_b, True)

    ids_a = {node.id for node in nodes_a}
    ids_b = {node.id for node in nodes_b}
    check("판본별 서로 다른 ID 수", (len(ids_a), len(ids_b)), (155, 155))
    check("두 판본의 ID 교집합", len(ids_a & ids_b), 0)

    revision_a = GraphBuilder()
    revision_b = GraphBuilder()

    def state():
        return (len(revision_a), len(revision_b))

    # 1. Rev A에 정상 입력 전체 등록
    revision_a.add_nodes(nodes_a)
    check("Rev A 등록 완료", state(), (155, 0))

    # 2. Rev B에 앞의 부품 다섯 묶음 등록
    for ref in PART_ORDER[:5]:
        revision_b.add_nodes(bundles_b[ref])
    check("Rev B 앞의 다섯 부품 등록", state(), (155, 148))

    # 3. 마지막 R5 묶음에 잘못된 ID를 가진 Net 추가
    #    형식은 맞지만 다른 신호 이름으로 계산한 ID다.
    wrong_id_net = Net(
        id=make_net_id(scope=scope_b, name="/SOME_OTHER_NET"),
        type="Net",
        scope=scope_b,
        name="/WRONG_ID_NET",
    )
    last_bundle = [*bundles_b["R5"], wrong_id_net]

    # 4. 등록 실패 확인
    error = None

    try:
        revision_b.add_nodes(last_bundle)
    except BatchRegistrationError as caught:
        error = caught

    check("마지막 묶음 예외", type(error).__name__, "BatchRegistrationError")

    if error is not None:
        check("index", error.index, len(bundles_b["R5"]))
        check("kind", error.kind, "id_mismatch")
        check("원인 예외", type(error.__cause__).__name__, NodeIdMismatchError.__name__)

    # 5~6. 두 판본의 상태 확인
    check("Rev B 마지막 묶음 실패", state(), (155, 148))
    print("  (Rev B는 148개가 남은 반쪽 판본이다. 묶음 단위의 원자성은 판본을 지켜 주지 않는다.)")

    # 7. 실패한 Rev B 폐기
    # 8. 새로운 Builder로 Rev B 정상 생성
    revision_b = GraphBuilder()
    summary = revision_b.add_nodes(nodes_b)
    check("Rev B 재생성 created", summary.created, 155)
    check("Rev B 재생성 완료", state(), (155, 155))

    # Rev A는 처음부터 끝까지 그대로다.
    summary = revision_a.add_nodes(nodes_a)
    check("Rev A 재등록 (created, existing)", (summary.created, summary.existing), (0, 155))

    # 한 Builder에는 한 판본만 담는다. 다른 판본의 노드가 섞여 있지 않다.
    summary = GraphBuilder().add_nodes([*nodes_a, *nodes_b])
    check("두 판본을 한데 넣으면 created", summary.created, 310)
    print()


def main():
    facts = json.loads((ROOT / "web" / "facts.json").read_text(encoding="utf-8"))
    original_facts = deepcopy(facts)

    scope_a = make_scope("workspace-test", "GateMateA1-EVB", "Rev-A")
    scope_b = make_scope("workspace-test", "GateMateA1-EVB", "Rev-B")

    bundles = part_bundles(facts, scope_a)
    nodes = all_nodes(bundles)

    show_input(nodes)
    builder = experiment_a(nodes, facts, original_facts)
    experiment_b(builder, nodes, facts, scope_a)
    experiment_c(bundles)
    experiment_d(nodes)
    experiment_e(facts, scope_a, scope_b)

    check("원본 자료 변경", facts != original_facts, False)
    print()

    if failures:
        print(f"기대값과 다른 항목 {len(failures)}개: {failures}")
        return 1
    print("모든 항목이 기대값과 같습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
