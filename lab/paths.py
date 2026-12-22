"""06 BusReach · PCB 경로 / BFS·회로"""


def trace_path(case: dict):
    """같은 신호 Net의 주경로와 실장된 풀업 저항 분기를 반환한다."""
    pads = case["pads"]
    mount = case.get("mount", {})
    stop = set(case["stop"])
    empty = {"path": [], "branches": []}

    def pin_net(endpoint):
        ref, pin = endpoint
        if not mount.get(ref, True):
            return None

        nets = {
            pad.get("net")
            for pad in pads.get(ref, [])
            if str(pad.get("pin")) == str(pin)
        }
        if len(nets) != 1:
            return None

        net = next(iter(nets))
        if not isinstance(net, str) or not net.strip() or net in stop:
            return None
        return net

    def terminal_nets(component_pads):
        """핀 번호별 Net 집합. 같은 핀의 중복 패드는 하나의 단자로 센다."""
        terminals = {}
        for pad in component_pads:
            pin = pad.get("pin")
            if pin is None or not str(pin).strip():
                continue
            terminals.setdefault(str(pin), set()).add(pad.get("net"))
        return terminals

    start = case["start"]
    target = case["target"]
    signal_net = pin_net(start)
    if signal_net is None or signal_net != pin_net(target):
        return empty

    # 이 입력의 stop은 전원/GND 목록이다. GND 분기는 풀업에서 제외한다.
    ground_names = {"GND", "AGND", "DGND", "PGND", "VSS"}
    ground_nets = ground_names | {
        pad["net"]
        for component_pads in pads.values()
        for pad in component_pads
        if pad.get("role", "").upper() in ground_names
    }
    supply_nets = stop - ground_nets

    branches = []
    for ref, component_pads in pads.items():
        # 부품 종류가 없는 입력이므로 R + 숫자 Reference 규칙을 사용한다.
        if not (ref.startswith("R") and ref[1:].isdigit()):
            continue
        # 패드 레코드가 아니라 단자를 센다. 한 핀의 Net이 엇갈리면 분기로 쓰지 않는다.
        terminals = terminal_nets(component_pads)
        if not mount.get(ref, True) or len(terminals) != 2:
            continue
        if any(len(pin_nets) != 1 for pin_nets in terminals.values()):
            continue

        nets = {net for pin_nets in terminals.values() for net in pin_nets}
        if len(nets) == 2 and signal_net in nets and nets & supply_nets:
            branches.append(ref)

    return {
        "path": [f"{start[0]}.{start[1]}", signal_net, f"{target[0]}.{target[1]}"],
        "branches": sorted(branches),
    }
