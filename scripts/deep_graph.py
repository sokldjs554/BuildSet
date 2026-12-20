import json
import time

from buildset.board_graph import BoardGraph
from scripts.deep_inputs import manifest, source

cases = {
    "spark": [
        ("SDI/SDA", "R1", "4.7K"),
        ("SCK/SCL", "R2", "4.7K"),
        ("!CS", "R3", "4.7K"),
    ],
    "ada": [
        ("SCK_3V", "R2", "10K"),
        ("SDI_3V", "R1", "10K"),
        ("SCK/SCL_5V", "R7", "10K"),
        ("SDI/SDA_5V", "R8", "10K"),
    ],
    "acc": [
        ("SDA", "R3", "10K"),
        ("SCL", "R3", "10K"),
        ("SDA_3V", "R3", "10K"),
        ("SCL_3V", "R3", "10K"),
    ],
    "temp": [("SDA", "R3", "10K"), ("SCL", "R3", "10K"), ("A0", "R2", "10K")],
    "oled": [("SDA", "R13", "2.2k"), ("SCL", "R14", "2.2k"), ("IREF", "R1", "390k")],
}


def graph(k):
    brd, sch = [k + ext for ext in (".brd", ".sch")]
    a, b = [manifest[key]["url"].split("/")[3:6] for key in [brd, sch]]
    if a != b:
        raise ValueError("mixed source revisions")
    return BoardGraph("/".join(a), source(brd).read_bytes(), source(sch).read_bytes())


def measure():
    rows = []
    for k, trials in cases.items():
        g = graph(k)
        negative = {
            "spark": "GND",
            "acc": "INT1",
            "ada": "CS_3V",
            "temp": "ALERT",
            "oled": "VDD",
        }[k]
        assert "net:" + negative in g.index.docs
        for signal, ref, value in trials + [
            (negative, None, None),
            ("unknown", None, None),
            (trials[0][0], None, None),
        ]:
            scope = g.scope if ref or signal in ("unknown", negative) else "unbound"
            row = dict(
                board=k, scope=scope, net=signal, gold=[ref, value] if ref else None
            )
            for method in ["hybrid", "anchor", "two_pass", "graph"]:
                start = time.perf_counter()
                result = g.ask(scope, signal, method)
                row[method] = dict(
                    **result,
                    exact=result["answer"] == row["gold"],
                    ms=round((time.perf_counter() - start) * 1000, 3),
                )
            rows.append(row)
    return rows


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
