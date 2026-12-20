"""Relative I/O constraints must be traceable to the right rail and columns."""

import pytest
from buildset.supply import _interface_row
from buildset.workbench import bundle


def line(y, *words):
    return [(word, [x - 2, y, x + 2, y + 6]) for word, x in words]


def locate(expr="VN+0.2", position=220, unit="V", before=(), duplicate=False):
    supply = line(
        10,
        ("VN", 10),
        ("Supply", 40),
        ("voltage", 80),
        ("1.3", 140),
        ("2", 180),
        ("3.2", 220),
        ("V", 260),
    )
    row = line(
        26,
        ("VN_IO", 10),
        ("I/O", 36),
        ("pins", 52),
        ("supply", 76),
        ("voltage", 104),
        ("1.4", 140),
        *before,
        (expr, position),
        (unit, 260),
    )
    main = {
        "quote": "VN Supply voltage 1.3 2 3.2 V",
        "low_cell": supply[3][1],
        "cell": supply[5][1],
    }
    return _interface_row([supply, row] + ([row] if duplicate else []), main, 300, 400)


def test_distinct_rail_name_and_value():
    guard = locate()
    assert guard["offset_v"] == 0.2 and guard["low"] == "1.4"
    assert guard["cell"] == [215, 23, 225, 35]
    assert locate("VN")["offset_v"] == 0


@pytest.mark.parametrize(
    "options",
    [
        dict(expr="VX+0.2"),
        dict(position=180),
        dict(unit="mV"),
        dict(duplicate=True),
        dict(expr="VN", before=[("-", 175)]),
        dict(expr="VN+0.2±"),
    ],
)
def test_ambiguous_columns_or_expression_do_not_supply_evidence(options):
    assert locate(**options) is None


def test_reviewed_limits_match_each_printed_row():
    st, adi, bosch = bundle()["specs"]
    for spec, printed in ((st, "Vdd+0.1"), (adi, "VS")):
        main = spec["source"]
        row = main["interface"]
        assert main["row"][3] < row["row"][1]
        assert row["limit"] == printed and printed in row["quote"]
        assert spec["params"]["io_rule"] == dict(
            min_v=float(row["low"]), offset_v=row["offset_v"]
        )
    assert "interface" not in bosch["source"]
