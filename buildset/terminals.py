"""PCB 물리적 패드와 논리적 단자 관계 구성."""

NO_NET = ""


def logical_terminals(pads: list[dict]) -> dict:
    """원본 패드를 보존하면서 논리적 단자를 구성한다.

    같은 핀 번호의 패드는 하나의 단자로 묶고, 그 핀의 레코드들이 주장하는
    Net 값의 집합으로 상태를 정한다. 원본 리스트는 읽기만 하며, 각 단자는
    자신을 이루는 패드의 원본 인덱스를 `sources`에 보존한다.

    핀 번호가 없는 패드는 식별할 단자가 없으므로 결과에 포함하지 않는다.
    """

    # 1. 핀별 정보를 저장할 자료구조 생성
    groups = {}

    for index, pad in enumerate(pads):
        pin = pad.get("pin")
        if pin is None or not str(pin).strip():
            continue

        net = pad.get("net")
        if not isinstance(net, str) or not net.strip():
            net = NO_NET

        group = groups.setdefault(str(pin), {"nets": set(), "sources": []})

        # 2. 패드를 순회하면서 핀 번호와 Net 수집
        group["nets"].add(net)

        # 3. 원본 패드의 인덱스 보존
        group["sources"].append(index)

    terminals = {}

    for pin, group in groups.items():
        nets = sorted(group["nets"])

        # 4. 핀별 Net 충돌 및 미연결 상태 판정
        if nets == [NO_NET]:
            status = "unconnected"
        elif len(nets) == 1:
            status = "ok"
        else:
            status = "conflict"

        # 5. 결정론적인 결과 구조 생성
        terminals[pin] = {
            "status": status,
            "net": nets[0] if status == "ok" else None,
            "nets": nets,
            "sources": group["sources"],
        }

    # 6. 결과 반환
    return terminals

def index_terminals_by_net(
    terminals: dict,
    excluded_nets: set[str],
) -> dict[str, list[str]]:
    """검증 가능한 논리적 단자를 Net별로 색인한다."""

    # 1. 색인을 저장할 자료구조 생성
    index = {}

    # 2. 논리적 단자 순회
    for pin, terminal in terminals.items():
        # 3. 정상 상태가 아닌 단자 제외
        if terminal["status"] != "ok":
            continue

        # 4. 제외 대상 Net 검사
        net = terminal["net"]
        if net in excluded_nets:
            continue

        # 5. 동일 Net에 속하는 핀 번호 누적
        index.setdefault(net, []).append(pin)

    # 6. 결과 반환
    return index
