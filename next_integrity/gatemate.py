"""python -m next_integrity.gatemate 로 예시를 확인한다."""
import json
from pathlib import Path

from buildset.connections import footprint_connections
from buildset.identity import make_scope
from buildset.integrity_inputs import prepare_terminal_checks
from buildset.ontology import Pad, Net
from experiment_batch_registration import part_bundles, signal_of


def gatemate_inputs(*, conflict=False, stale=False, facts=None):
    """시뮬레이션은 메모리에서만 실행한다. U5 17번을 중심으로 관측을 바꾼다."""
    if facts is None:
        facts = json.loads((Path(__file__).resolve().parents[1] / "web/facts.json").read_text(encoding="utf-8"))
    if conflict:
        from copy import deepcopy
        facts = deepcopy(facts)
        rows = facts["parts"]["U5"]["board"]["pads"]
        rows.append(dict(next(p for p in rows if p["pin"] == "17"), net="/UEXT_SDA"))
    nodes = {}
    edges = []
    scope = make_scope("workspace-test", "GateMateA1-EVB", "Rev-A")
    for ref, bundle in part_bundles(facts, scope).items():
        fp = bundle[0]
        pads = [p for p in bundle if type(p) is Pad]
        nets = {n.name: n for n in bundle if type(n) is Net}
        rows = facts["parts"][ref]["board"]["pads"]
        links = {pad.id: nets[signal_of(row)] for pad, row in zip(pads, rows, strict=True)}
        result = footprint_connections(footprint=fp, pads=pads, net_by_pad=links)
        nodes.update((n.id, n) for n in [fp, *pads, *nets.values(), *result.terminals])
        edges.extend(result.edges)
        if ref == "U5":
            target = next(t for t in result.terminals if t.pin == "17")
            if stale:
                if not conflict:
                    raise ValueError("stale requires conflict")
                edges.append((target.id, "connected_to", nets["/UEXT_SCL"].id))
    return list(nodes.values()), tuple(edges), target.id


def gatemate(*, conflict=False, stale=False):
    nodes, edges, target_id = gatemate_inputs(conflict=conflict, stale=stale)
    return prepare_terminal_checks(nodes, edges), target_id


if __name__ == "__main__":
    for conflict, stale in [(False, False), (True, False), (True, True)]:
        checks, tid = gatemate(conflict=conflict, stale=stale)
        case = next(c for c in checks if c.terminal.id == tid)
        print("U5.17", case.terminal.status, "패드", len(case.pads),
              "저장된 관계", [r for _, r, _ in case.edges])
