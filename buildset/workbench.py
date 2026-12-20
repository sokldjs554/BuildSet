"""Workstation queries on named snapshots and local-only user observations."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .conditional import dc_margin, route
from .gates import inspect_channel
from .import_fields import fitted, resistor_value
from .network import CircuitIndex
from .production import compare_pair


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    kind: Literal["channel", "dc", "signal", "release", "fields"]
    index: int = Field(default=0, ge=0)
    board: str = ""
    swap_ref: str | None = Field(default=None, pattern=r"^R[0-9]+$", max_length=32)
    signal: str = Field(default="", max_length=256)
    enabled: bool | None = None
    mounted: bool | None = None
    volts: float | None = Field(default=None, ge=0, le=100)
    tolerance: float = Field(default=0, ge=0, le=1)
    io: float | None = Field(default=None, ge=0, le=100)
    io_tolerance: float = Field(default=0, ge=0, le=1)
    ripple_mv: float | None = Field(default=None, ge=0, le=10000)
    variant: str = ""
    bom_rev: str = ""
    pos_rev: str = ""
    notation: str = Field(default="", max_length=128)
    flags: dict[str, str] = Field(default_factory=dict, max_length=10)


@lru_cache(maxsize=1)
def bundle():
    return json.loads(
        (Path(__file__).resolve().parents[1] / "web/workbench.json").read_text()
    )


@lru_cache(maxsize=20)
def network(key):
    b = bundle()["boards"][key]
    return CircuitIndex(b["nets"], b["parts"])


def run(q):
    d = bundle()
    if q.swap_ref and q.kind != "signal":
        raise ValueError("pin swap requires a signal query")
    if q.kind == "signal":
        rows = network(q.board).lookup(q.signal, "graph")
        refs = [r[0] for r in rows or []]
        if q.swap_ref and q.swap_ref not in refs:
            raise ValueError("unrelated reference")
        paths, checks = {}, {}
        for ref in refs:
            paths[ref], checks[ref] = inspect_channel(
                d["boards"][q.board], q.signal, ref, q.swap_ref == ref
            )
        return dict(rows=rows, channels=paths, audit=checks)
    if q.kind == "channel":
        board, a, b, ref, x, y, pull = d["channels"][q.index]
        pads = d["boards"][board]["pads"]
        mount = dict.fromkeys(pads, True)
        mount[pull or ref] = q.mounted
        return route(
            pads,
            a.split("."),
            b.split("."),
            [(ref, x, y, q.enabled)],
            mount,
            d["rails"],
            pullup=pull,
        )
    if q.kind == "dc":
        spec = d["specs"][q.index]
        return dc_margin(
            spec["main"],
            q.volts,
            q.tolerance,
            io=q.io,
            io_tolerance=q.io_tolerance,
            ripple_mv=q.ripple_mv,
            **spec["params"],
        )
    if q.kind == "fields":
        return dict(fitted=fitted(q.flags), ohms=resistor_value(q.notation))
    v = d["releases"][q.variant]
    report = compare_pair(
        v[q.bom_rev]["bom"]["rows"],
        v[q.pos_rev]["pos"]["rows"],
        dict(bom="head", placement="head"),
    )
    return dict(mixed=q.bom_rev != q.pos_rev, issues=report["issues"])
