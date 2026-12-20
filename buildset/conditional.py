"""Reachability under explicit bridge assumptions and DC supply bounds."""

from collections import defaultdict, deque
from fractions import Fraction

from lab.limits import check_limits


def enabled(*states):
    if any(s is not None and type(s) is not bool for s in states):
        raise ValueError("expected boolean or unknown")
    if False in states:
        return False
    return None if None in states else True


def route(pads, start, target, links, mount, rails, *, pullup=None):
    """links are (ref, pin1, pin2, enabled). Only modeled channels may conduct.
    A pull-up is the first resistor branch from start; its destination must be
    a listed positive rail. Other rails and grounds always terminate traversal.
    """

    def net(pin):
        names = {p["net"] for p in pads.get(pin[0], []) if str(p["pin"]) == str(pin[1])}
        return next(iter(names)) if len(names) == 1 else None

    def verdict(status, path=()):
        return dict(status=status, path=list(path))

    src, dst = net(start), net(target)
    if not src or not dst:
        return verdict("review")
    if src in rails or (dst in rails if not pullup else rails.get(dst) != "supply"):
        return verdict("blocked")
    state = enabled(mount.get(start[0]), mount.get(target[0]))
    path = [src]
    if pullup:
        pins = pads.get(pullup, [])
        if len(pins) != 2 or len({p["pin"] for p in pins}) != 2:
            return verdict("review")
        ends = {p["net"] for p in pins}
        if src not in ends or len(ends) != 2:
            return verdict("blocked")
        src = (ends - {src}).pop()
        if not src:
            return verdict("review")
        state = enabled(state, mount.get(pullup))
        path.extend([pullup, src])
    if state is False:
        return verdict("blocked")
    adj = defaultdict(list)
    seen_links = set()
    for ref, a, b, on in links:
        key = (ref, tuple(sorted((str(a), str(b)))))
        if key in seen_links or ref == pullup:
            return verdict("review")
        seen_links.add(key)
        left, right = net((ref, a)), net((ref, b))
        if not left or not right:
            return verdict("review")
        gate = enabled(on, mount.get(ref))
        if gate is not False:
            adj[left].append((right, ref, gate))
            adj[right].append((left, ref, gate))
    # Prove a path with known switches first, then ask whether missing
    # information could change a negative result. Never emit an unknown path.
    for possible in (False, True):
        if state is None and not possible:
            continue
        queue = deque([(src, path)])
        seen = {src}
        while queue:
            name, via = queue.popleft()
            if name == dst:
                return verdict("review") if possible else verdict("reachable", via)
            if name in rails:
                continue
            for other, ref, on in adj[name]:
                if (on or possible) and other not in seen:
                    if len(seen) > 4096:
                        return verdict("review")
                    queue.append((other, via + [ref, other]))
                    seen.add(other)
    return verdict("blocked")


def dc_margin(
    main,
    volts,
    tolerance,
    *,
    io_rule=None,
    io=None,
    io_tolerance=None,
    ripple_max_mv=None,
    ripple_mv=None,
):
    """Independent supply corners. Caller supplies reviewed limits, in V and mVpp."""
    if volts is None or tolerance is None:
        return dict(status="review", margins={})

    def number(v):
        if type(v) not in (float, int) or v < 0:
            raise ValueError("invalid DC input")
        return Fraction(str(v))

    v, t = number(volts), number(tolerance)
    if t > 1:
        raise ValueError("invalid tolerance")
    if main["unit"] != "V" or main["kind"] != "operating":
        raise ValueError("operating limits required")
    margins = check_limits(dict(volts=volts, tolerance=tolerance, ratings=[main]))
    unknown = []
    if io_rule is not None:
        if io is None or io_tolerance is None:
            unknown.append("io")
        else:
            voltage, spread = number(io), number(io_tolerance)
            if spread > 1:
                raise ValueError("invalid tolerance")
            margins["io_min_v"] = float(
                voltage * (1 - spread) - number(io_rule["min_v"])
            )
            margins["io_relative_v"] = float(
                v * (1 - t) + number(io_rule["offset_v"]) - voltage * (1 + spread)
            )
    if ripple_max_mv is not None:
        if ripple_mv is None:
            unknown.append("ripple")
        else:
            margins["ripple_mvpp"] = float(number(ripple_max_mv) - number(ripple_mv))
    status = (
        "violated" if min(margins.values()) < 0 else "review" if unknown else "within"
    )
    return dict(status=status, margins=margins, missing=unknown)
