"""Single-fault DC analysis for small passive networks with two supply contacts.
Nodes are probe positions on the DUT side of each removable contact.
"""

import re
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, product

import numpy as np

from .pull_inputs import ResistorBranch, resistor_branches
from .traversal import build_adjacency, shortest_rail_path


@dataclass(frozen=True)
class Circuit:
    # (ref, first net, second net, resistance in ohms)
    edges: tuple[tuple[str, str, str, float], ...]
    high: str = "A1"
    low: str = "A2"
    volts: float = 5.0
    tolerance: float = 0.05

    def __post_init__(self):
        if not (1 <= len(self.edges) <= 6 and self.high != self.low):
            raise ValueError("invalid size or rails")
        if not (0 < self.volts <= 12 and 0 <= self.tolerance <= 0.2):
            raise ValueError("invalid electrical parameters")
        seen = set()
        for ref, a, b, r in self.edges:
            if not re.fullmatch(r"R[0-9]{1,4}", ref) or ref in seen:
                raise ValueError("invalid or repeated resistor")
            if a == b or type(r) not in (int, float) or not 1 <= r <= 1e7:
                raise ValueError("invalid resistor")
            seen.add(ref)
        if not {self.high, self.low} <= set(self.nodes):
            raise ValueError("missing contact")
        if not all(re.fullmatch(r"A[0-9]|N[0-9]{1,3}", n) for n in self.nodes):
            raise ValueError("use local probe aliases")

    @property
    def nodes(self):
        return tuple(sorted({n for _, a, b, _ in self.edges for n in (a, b)}))

    @classmethod
    def from_graph(cls, graph, resistor_ids, aliases, **options):
        """Extract only an explicitly selected, independently scoped passive subgraph."""
        if len(set(aliases.values())) != len(aliases):
            raise ValueError("aliased nets must remain distinct")
        rows = []
        for part in resistor_branches(graph, resistor_ids):
            if part.dnp:
                continue
            if part.ohms is None or any(
                n is None or n not in aliases for n in part.ends
            ):
                raise ValueError("incomplete branch")
            a, b = part.ends
            rows.append(
                (
                    graph.get_node(part.footprint_id).ref,
                    aliases[a],
                    aliases[b],
                    float(part.ohms),
                )
            )
        return cls(tuple(rows), **options)


CIRCUITS = {
    "uno": Circuit((("R1", "A1", "A0", 10000), ("R2", "A0", "A2", 1000))),
    "parallel": Circuit(
        (("R1", "A1", "A0", 3300), ("R2", "A0", "A2", 4700), ("R3", "A0", "A2", 10000))
    ),
    "ladder": Circuit(
        (("R1", "A1", "A0", 1000), ("R2", "A0", "A3", 2200), ("R3", "A3", "A2", 4700))
    ),
    "bridge": Circuit(
        (
            ("R1", "A1", "A0", 1000),
            ("R2", "A0", "A2", 3300),
            ("R3", "A1", "A3", 2200),
            ("R4", "A3", "A2", 1000),
            ("R5", "A0", "A3", 4700),
        )
    ),
    "loaded": Circuit(
        (
            ("R1", "A1", "A0", 2200),
            ("R2", "A0", "A2", 6800),
            ("R3", "A0", "A3", 4700),
            ("R4", "A3", "A2", 1200),
        )
    ),
}


@dataclass(frozen=True)
class Case:
    key: str
    label: str
    edges: tuple
    fixed: tuple


def cases(c, expanded=False):
    fixed = ((c.high, c.volts), (c.low, 0.0))
    yield Case("normal", "기준 회로", c.edges, fixed)
    yield Case("supply_open", "전원 점퍼선 단선", c.edges, fixed[1:])
    yield Case("ground_open", "GND 점퍼선 단선", c.edges, fixed[:1])
    for i, (ref, a, b, r) in enumerate(c.edges):
        yield Case(
            ref + "_open", ref + " 경로 단선", c.edges[:i] + c.edges[i + 1 :], fixed
        )
        if expanded:
            for factor, tag in ((0.5, "half"), (2, "double")):
                edges = list(c.edges)
                edges[i] = (ref, a, b, r * factor)
                yield Case(
                    ref + "_" + tag, f"{ref} 저항값 {factor:g}배", tuple(edges), fixed
                )
    if len(c.edges) == 2 and c.edges[0][3] != c.edges[1][3]:
        x, y = c.edges
        yield Case("swap", "두 저항 위치 교환", ((*x[:3], y[3]), (*y[:3], x[3])), fixed)


def adjacency(case):
    return build_adjacency(
        tuple(
            ResistorBranch(ref, (a, b), Fraction(r), False)
            for ref, a, b, r in case.edges
        )
    )


def solve(c, case):
    """Batched nodal analysis. Row 0 nominal, then all tolerance-box vertices.
    The voltage at any node is fractional linear in each individual conductance
    (rank-one update). Its extrema on a passive network occur at box vertices.
    """
    adj = adjacency(case)
    fixed = dict(case.fixed)
    paths = {}
    for n in c.nodes:
        if n in fixed:
            paths[n] = [n]
            continue
        route = shortest_rail_path(adj, start=n, rails=frozenset(fixed))
        if route:
            paths[n] = [
                x for pair in zip(route.nets, route.resistors) for x in pair
            ] + [route.nets[-1]]
    names = tuple(paths)
    pos = {n: i for i, n in enumerate(names)}
    edges = [e for e in case.edges if e[1] in pos]
    incidence = np.zeros((len(edges), len(names)))
    for i, (_, a, b, _) in enumerate(edges):
        incidence[i, pos[a]] = 1
        incidence[i, pos[b]] = -1
    r = np.array([e[3] for e in edges], dtype=float)
    factors = np.array(
        [
            (1.0,) * len(edges),
            *product((1 - c.tolerance, 1 + c.tolerance), repeat=len(edges)),
        ]
    )
    g = 1 / (factors * r)
    laplacian = incidence.T @ (g[:, :, None] * incidence)
    out = np.zeros((len(g), len(names)))
    free = [pos[n] for n in names if n not in fixed]
    for n, v in fixed.items():
        out[:, pos[n]] = v
    if free:
        rhs = -(laplacian[:, free, :] @ out[:, :, None])
        out[:, free] = np.linalg.solve(laplacian[:, free, :][:, :, free], rhs)[:, :, 0]
    if not np.isfinite(out).all() or out.min() < -1e-7 or out.max() > c.volts + 1e-7:
        raise ValueError("unreliable DC solution")
    points = {}
    for n, i in pos.items():
        ratios = np.clip(out[:, i] / c.volts, 0, 1) + 0.0
        points[n] = dict(
            v=round(float(out[0, i]) + 0.0, 9),
            adc=round(float(ratios[0] * 1023), 7),
            lo=max(0.0, round(float(ratios.min() * 1023) - 4, 7)),
            hi=min(1023.0, round(float(ratios.max() * 1023) + 4, 7)),
            path=paths[n],
        )
    return dict(
        key=case.key,
        label=case.label,
        points=points,
        floating=sorted(set(c.nodes) - set(names)),
    )


@lru_cache(maxsize=32)
def dictionary(c, expanded=False):
    return tuple(solve(c, x) for x in cases(c, expanded))


def recommend(c, observed, matched):
    """Prioritize an unmeasured net separating the most pairs despite tolerance."""
    best = None
    for n in c.nodes:
        if n in observed:
            continue
        gaps = []
        for x, y in combinations(matched, 2):
            p, q = x["points"].get(n), y["points"].get(n)
            if p and q:
                gap = max(p["lo"] - q["hi"], q["lo"] - p["hi"])
                if gap > 0:
                    gaps.append(gap)
        if gaps:
            rank = (len(gaps), min(gaps))
            if best is None or rank > best[0]:
                best = (rank, n)
    if not best:
        return None
    (count, gap), node = best
    return dict(node=node, separated_pairs=count, gap_adc=round(gap, 3))


def diagnose(c, readings, expanded=False):
    if not readings or not set(readings) <= set(c.nodes):
        raise ValueError("unknown probe")
    stats = {}
    for n, values in readings.items():
        if not 6 <= len(values) <= 300 or any(
            type(v) not in (int, float) or not 0 <= v <= 1023 for v in values
        ):
            raise ValueError("invalid ADC")
        stats[n] = dict(
            mean=round(sum(values) / len(values), 6),
            min=min(values),
            max=max(values),
            count=len(values),
        )
    if len({x["count"] for x in stats.values()}) != 1:
        raise ValueError("unaligned probes")
    ranked = []
    for model in dictionary(c, expanded):
        pts = model["points"]
        # A floating probe provides no constraint, even when its reading looks stable.
        known = set(pts) & set(stats)
        gap = max(
            [
                max(0, pts[n]["lo"] - stats[n]["min"], stats[n]["max"] - pts[n]["hi"])
                for n in known
            ],
            default=0.0,
        )
        error = sum((pts[n]["adc"] - stats[n]["mean"]) ** 2 for n in sorted(known))
        rms = round((error / len(known)) ** 0.5, 5) if known else None
        ranked.append(dict(**model, gap=round(gap, 7), rms=rms, compatible=gap <= 1e-8))
    ranked.sort(
        key=lambda m: (
            not m["compatible"],
            m["gap"],
            m["rms"] if m["rms"] is not None else 1024,
            m["key"],
        )
    )
    stable = all(s["max"] - s["min"] <= 6 for s in stats.values())
    matched = [m for m in ranked if m["compatible"]] if stable else []
    keys = [m["key"] for m in matched]
    if not stable:
        status = "unstable"
    elif not matched:
        status = "outside_model"
    elif any(set(m["floating"]) & set(stats) for m in matched):
        status = "floating"
    elif len(keys) > 1:
        status = "ambiguous"
    else:
        status = "model_match"
    return dict(
        status=status,
        observations=stats,
        ranked=ranked,
        candidates=keys,
        next_probe=recommend(c, stats, matched),
        expanded=expanded,
    )
