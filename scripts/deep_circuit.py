"""Real routed pins, explicitly conditioned channels and independent-rail tests."""

import json

from buildset.conditional import dc_margin, route
from buildset.supply import supply_range
from lab.limits import check_limits
from lab.paths import trace_path
from scripts.deep_graph import graph
from scripts.deep_inputs import source

# FET states and solder bridges below are counterfactuals, not inferred settings.
channels = [
    ("ada", "U1.4", "JP2.4", "Q3", "2", "3", None),
    ("ada", "U1.3", "JP2.6", "Q4", "2", "3", None),
    ("acc", "U1.4", "JP3.4", "Q2", "1", "6", None),
    ("acc", "U1.6", "JP3.5", "Q2", "4", "3", None),
    ("spark", "U1.P$3", "SJ1.2", "SJ1", "3", "2", "R1"),
    ("spark", "U1.P$4", "SJ1.2", "SJ1", "1", "2", "R2"),
    ("oled", "OLED.19", "I2C.2", "I2C", "3", "2", "R13"),
    ("oled", "OLED.18", "I2C.2", "I2C", "1", "2", "R14"),
]
rails = {k: "supply" for k in ("3.3V", "5.0V", "VDD", "VCC")} | {"GND": "ground"}


def routes():
    boards = {k: graph(k) for k in sorted({c[0] for c in channels})}
    for board, a, b, ref, p, q, pull in channels:
        pads = boards[board].pads
        for on, populated, gold in [
            (True, True, "reachable"),
            (False, True, "blocked"),
            (None, True, "review"),
            (True, False, "blocked"),
            (True, None, "review"),
        ]:
            mount = dict.fromkeys(pads, True)
            mount[pull or ref] = populated
            start, target = a.split("."), b.split(".")
            case = dict(
                pads=pads, start=start, target=target, mount=mount, stop=list(rails)
            )
            previous = trace_path(case)
            baseline = (
                "reachable"
                if (pull in previous["branches"] if pull else previous["path"])
                else "blocked"
            )
            check = route(
                pads, start, target, [(ref, p, q, on)], mount, rails, pullup=pull
            )
            yield dict(
                board=board,
                start=a,
                target=b,
                channel=[ref, p, q],
                pull=pull,
                enabled=on,
                mounted=populated,
                gold=gold,
                base=baseline,
                **check,
            )


def margins():
    # Manually transcribed relative conditions, paired with automatically extracted main ranges.
    for name, page, rule, cases in [
        (
            "st",
            12,
            dict(io_rule=dict(min_v=1.71, offset_v=0.1)),
            [
                (1.8, 0.05, 1.81, 0, "within"),
                (1.8, 0.05, 1.82, 0, "violated"),
                (1.8, 0.05, 1.8, 0.01, "violated"),
                (1.8, 0.05, 1.7, 0, "violated"),
                (1.8, 0.051, 1.8, 0, "violated"),
                (3.3, 0.05, None, None, "review"),
            ],
        ),
        (
            "adi",
            4,
            dict(io_rule=dict(min_v=1.7, offset_v=0)),
            [
                (2.5, 0.1, 2.25, 0, "within"),
                (2.5, 0.1, 2.26, 0, "violated"),
                (2.5, 0.1, 1.7, 0.01, "violated"),
                (3.6, 0.01, 1.8, 0.01, "violated"),
                (3.3, 0.05, None, None, "review"),
            ],
        ),
        (
            "bosch",
            8,
            dict(ripple_max_mv=50),
            [
                (3.3, 0.05, 50, None, "within"),
                (3.3, 0.05, 50.1, None, "violated"),
                (3.3, 0.05, None, None, "review"),
            ],
        ),
    ]:
        obs = supply_range(source(name + ".pdf").read_bytes(), page)
        main = dict(
            kind="operating", unit="V", low=float(obs["low"]), high=float(obs["high"])
        )
        for volts, tol, other, spread, gold in cases:
            args = dict(rule)
            if "io_rule" in rule:
                args.update(io=other, io_tolerance=spread)
            else:
                args.update(ripple_mv=other)
            base = check_limits(dict(volts=volts, tolerance=tol, ratings=[main]))
            check = dc_margin(main, volts, tol, **args)
            yield dict(
                doc=name,
                page=page,
                main=main,
                volts=volts,
                tolerance=tol,
                conditions=args,
                gold=gold,
                base="violated" if base["operating"] < 0 else "within",
                **check,
            )


if __name__ == "__main__":
    print(json.dumps(dict(routes=list(routes()), limits=list(margins())), indent=2))
