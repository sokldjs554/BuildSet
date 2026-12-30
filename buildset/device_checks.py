"""Evidence-backed screens. All voltage intervals are in volts at the specified pins."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from .pull_inputs import parse_ohms

SOURCES = json.loads(
    (Path(__file__).resolve().parents[1] / "evidence/rule_sources.json").read_text()
)
# Exact assembly markings, compatible land patterns, source, pages, and supply-pin windows.
PROFILES = [
    (
        "BME280",
        ("BME280",),
        ("BME280", "BME280_LGA"),
        "bosch",
        [8, 38],
        {"8": (1.71, 3.6), "6": (1.2, 3.6)},
    ),
    (
        "LIS3DH",
        ("LIS3DH", "LIS3DHTR"),
        ("LGA16_3X3MM",),
        "st",
        [9, 12],
        {"14": (1.71, 3.6), "1": (1.71, 3.7)},
    ),
    ("MCP9808", ("MCP9808-E/MS",), ("MSOP8_0.65MM",), "micro", [3], {"8": (2.7, 5.5)}),
    (
        "ADXL362",
        ("ADXL362",),
        ("ADXL362-1:1",),
        "adxl362",
        [4, 7],
        {"14": (1.6, 3.5), "1": (1.6, 3.5)},
    ),
    ("ADS1015", ("ADS1015",), ("MSOP10",), "ads1015", [4, 6], {"8": (2, 5.5)}),
    (
        "SN74LVC1G32",
        ("SN74LVC1G32DCKR",),
        ("SOT353",),
        "sn74lvc1g32",
        [6],
        {"5": (1.65, 5.5)},
    ),
    (
        "STM32F405",
        ("STM32F405R", "STM32F405RGT6"),
        ("TQFP64", "LQFP-64_10x10mm_P0.5mm"),
        "stm",
        [25, 49, 61],
        dict.fromkeys(("19", "32", "48", "64", "13"), (1.8, 3.6)),
    ),
    (
        "ESP32-PICO-MINI-02",
        ("ESP32-PICO-MINI-02MINI", "ESP32-PICO-MINI-02"),
        ("ESP32-PICO-MINI",),
        "espmini",
        [11, 28],
        {"3": (3, 3.6)},
    ),
    (
        "AP2112K-3.3",
        ("AP2112K-3.3", "AP2112-3.3", "AP2112K-3.3V"),
        ("SOT23-5", "SOT-23-5"),
        "ap2",
        [5, 11],
        {"1": (2.5, 6)},
    ),
    (
        "TPS62065",
        ("TPS62065",),
        ("WSON-8-PAD",),
        "tps",
        [3, 4],
        {"7": (2.9, 6), "8": (2.9, 6)},
    ),
    (
        "TXB0108",
        ("TXB0108PWR(TSSOP-20)", "TXB0108PWR", "TXB0108"),
        ("TSSOP20_Pitch-0.65mm_6.6x4.5x1.2mm", "TSSOP-20_4.4x6.5mm_P0.65mm"),
        "txb",
        [4, 5],
        {"2": (1.2, 3.6), "19": (1.65, 5.5)},
    ),
    (
        "TXB0108",
        ("TXB0108",),
        ("UFDFN-20",),
        "txb",
        [4, 5],
        {"5": (1.2, 3.6), "16": (1.65, 5.5)},
    ),
    (
        "CCGM1A1",
        ("CCGM1A1(FBGA-324)",),
        ("FBGA-324_P0.8mm_Pad0.4mm_Ball0.45mm_Dim15.00x15.00x1.20mm",),
        "fpga",
        [168],
        {},
    ),
    ("BSS138", ("BSS138",), ("SOT23-WIDE", "SOT-23"), "bss2", [1, 2], {}),
    ("WP7113ID", ("WP7113ID",), ("LED_D5.0mm", "LED5MM"), "led", [2], {}),
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


class Bus(Strict):
    sda: str
    scl: str
    capacitance_pf: FiniteFloat = Field(gt=0, le=1e6)
    mode: Literal["standard", "fast", "fast_plus"] = "fast"
    sink_ma: FiniteFloat = Field(gt=0, le=1000)
    vol: FiniteFloat = Field(ge=0, le=10)
    addresses: dict[str, Annotated[int, Field(ge=0, le=127)]] = Field(
        default_factory=dict
    )


Bounded = Annotated[FiniteFloat, Field(ge=-1000, le=1000)]


class Conditions(Strict):
    rails: dict[str, list[Bounded]] = Field(default_factory=dict)
    buses: list[Bus] = Field(default_factory=list, max_length=64)
    fpga_mode: Literal["low", "economy", "speed"] | None = None
    load_ma: dict[str, Annotated[FiniteFloat, Field(ge=0, le=10000)]] = Field(
        default_factory=dict
    )
    led_vf: dict[str, Annotated[FiniteFloat, Field(gt=0, le=10)]] = Field(
        default_factory=dict
    )
    boot_flash: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_ranges(self):
        if any(len(v) != 2 or v[0] > v[1] for v in self.rails.values()):
            raise ValueError("invalid voltage interval")
        return self


def voltage(name, cond):
    if name in cond.rails:
        return tuple(cond.rails[name])
    if name in ("GND", "0V"):
        return (0.0, 0.0)
    m = re.fullmatch(r"\+?(\d{1,2})(?:V(\d{1,3})|(?:\.(\d{1,3}))?V)", name or "")
    if not m:
        return None
    v = float(m[1] + "." + (m[2] or m[3] or "0"))
    return v, v


def window(x, lo, hi):
    if x is None:
        return "unknown"
    if x[0] >= lo and x[1] <= hi:
        return "pass"
    if x[1] < lo or x[0] > hi:
        return "fail"
    return "unknown"


def evaluate_devices(board, logical, cond):
    refs = board["parts"]
    nets = set(board["nets"])
    if (
        set(cond.rails) - nets
        or (set(cond.load_ma) | set(cond.boot_flash) | set(cond.led_vf)) - refs.keys()
    ):
        raise ValueError("unknown condition target")
    pins = defaultdict(dict)
    incident = defaultdict(list)
    for (ref, pin), net in logical.items():
        pins[ref][pin] = net
    for ref, part in refs.items():
        if (
            part["dnp_flag"]
            or part["value"].upper() in ("DNP", "DNI")
            or part["value"].startswith("NA(")
            or len(pins[ref]) != 2
        ):
            continue
        a, b = pins[ref].values()
        if not a or not b or a == b:
            continue
        for x, y in ((a, b), (b, a)):
            incident[x].append((ref, y))

    def neighbors(net, kind):
        return [
            (key, n) for key, n in incident[net] if re.fullmatch(kind + r"\d+", key)
        ]

    def pulls(net):
        out = []
        for ref, end in neighbors(net, "R"):
            if voltage(end, cond) is None and end not in ("VCC", "VSYS", "VDD"):
                continue
            v = parse_ohms(refs[ref]["value"])
            out.append((ref, end, float(v) if v is not None else None))
        return out

    rows = []
    skipped = []
    applied = {}

    def add(rule, status, **data):
        rows.append(
            dict(
                ref=ref,
                model=model,
                rule=rule,
                status=status,
                source=src,
                pages=data.pop("pages", pages),
                **data,
            )
        )

    for ref, part in sorted(refs.items()):
        if part["dnp_flag"]:
            continue
        key = part["value"]
        pkg = (
            part["package"]
            if part["uuid"].startswith("eagle:")
            else part["package"].split(":", 1)[-1]
        )
        profile = next((p for p in PROFILES if key in p[1] and pkg in p[2]), None)
        if not profile:
            if re.match(r"^(U\d|IC\d|Q\d|MCU)", ref) or any(
                key in p[1] for p in PROFILES
            ):
                skipped.append({"ref": ref, "value": key, "package": pkg})
            continue
        model, _, _, src, pages, limits = profile
        applied[ref] = model

        def net_at(pin, ref=ref):
            return pins[ref].get(pin, pins[ref].get("P$" + pin))

        def v(pin):
            return voltage(net_at(pin), cond)

        for pin, (lo, hi) in limits.items():
            net = net_at(pin)
            val = v(pin)
            add(
                "supply",
                window(val, lo, hi),
                pin=pin,
                net=net,
                volts=val,
                allowed=[lo, hi],
                basis="provided"
                if net in cond.rails
                else "label"
                if val
                else "unresolved",
            )
        if src == "bosch":
            strap = net_at("5")
            io = net_at("6")
            cs = net_at("2")
            address = (
                0x76 if strap == "GND" else 0x77 if strap and strap == io else None
            )
            add(
                "i2c_strap",
                "pass" if address and io and cs == io else "unknown",
                address=address if io and cs == io else None,
                cs=cs,
                sdo=strap,
                pages=[32, 33, 38],
            )
        if src in ("adxl362", "st", "txb"):
            a, b = list(limits) if src == "txb" else ["1", "14"]
            offset = 0.1 if src == "st" else 0
            x, y = v(a), v(b)
            status = "unknown"
            if x and y:
                if net_at(a) == net_at(b) or x[1] <= y[0] + offset:
                    status = "pass"
                elif x[0] > y[1] + offset:
                    status = "fail"
            add(
                "rail_order",
                status,
                pins=[a, b],
                nets=[net_at(a), net_at(b)],
                max_delta_v=offset,
            )
        if src == "txb":
            excluded = (
                {"2", "19", "10", "11"} if "2" in limits else {"5", "16", "6", "15"}
            )
            for pin, net in pins[ref].items():
                if (
                    pin in excluded
                    or not net
                    or not pin.isdigit()
                    or not (1 <= int(pin) <= 20)
                ):
                    continue
                for resistor, rail, r in pulls(net):
                    add(
                        "external_pull_recommendation",
                        "unknown" if not r else "pass" if r > 50000 else "fail",
                        pages=[3, 17],
                        pin=pin,
                        net=net,
                        resistor=resistor,
                        rail=rail,
                        ohms=r,
                        strict_min=50000,
                    )
        elif src == "fpga":
            bounds = {
                "low": (0.85, 0.95),
                "economy": (0.95, 1.05),
                "speed": (1.05, 1.15),
            }.get(cond.fpga_mode)
            add(
                "pll_supply",
                window(v("P16"), *bounds) if bounds else "unknown",
                pin="P16",
                net=net_at("P16"),
                mode=cond.fpga_mode,
                allowed=bounds,
                volts=v("P16"),
            )
        elif src == "ap2":
            ma = cond.load_ma.get(ref)
            vin = v("1")
            drop = {300: 0.2, 600: 0.4}.get(ma)
            add(
                "ldo_headroom",
                "unknown" if not vin or drop is None else window(vin, 3.3 + drop, 1000),
                input_v=vin,
                dropout_v=drop,
                load_ma=ma,
                pages=[11],
            )
            capacitors = [r for r, n in neighbors(net_at("5"), "C") if n == "GND"]
            add(
                "output_capacitor_present",
                "pass" if capacitors else "unknown",
                capacitors=capacitors,
                pages=[11, 17],
            )
        elif src == "stm":
            if ref in cond.boot_flash:
                paths = pulls(net_at("60"))
                add(
                    "boot0_low",
                    "pass"
                    if net_at("60") == "GND"
                    else "fail"
                    if v("60") and v("60")[0] >= 1.8
                    else "unknown",
                    pin="60",
                    net=net_at("60"),
                    pulls=paths,
                    pages=[25, 60],
                )
            caps = [r for r, n in neighbors(net_at("19"), "C") if n == "GND"]
            add(
                "shared_supply_capacitors",
                "pass" if caps else "unknown",
                capacitors=caps,
            )
        elif src == "tps":
            fb = net_at("4")
            sw = net_at("2")
            outputs = {n for r, n in neighbors(sw, "L")}
            pairs = [
                (r, n, parse_ohms(refs[r]["value"])) for r, n in neighbors(fb, "R")
            ]
            upper = [x for x in pairs if x[1] in outputs]
            lower = [x for x in pairs if x[1] == "GND"]
            est = target = None
            if (
                len(upper) == len(lower) == 1
                and len(pairs) == 2
                and all(vv and vv > 0 for _, _, vv in pairs)
            ):
                est = round(0.6 * (1 + float(upper[0][2] / lower[0][2])), 9)
                target = voltage(upper[0][1], cond)
            add(
                "feedback_nominal",
                window((est, est), *target)
                if est is not None and target
                else "unknown",
                pages=[3, 12],
                predicted_v=est,
                target=target,
                feedback=fb,
                resistors=[r for r, _, _ in pairs],
            )
            add(
                "avin_pvin_tie",
                "pass" if net_at("7") and net_at("7") == net_at("8") else "unknown",
                pages=[3],
            )
        elif src == "bss2":
            for pin, lo, hi in [("1", -20, 20), ("3", 0, 50)]:
                x, y = v(pin), v("2")
                delta = (x[0] - y[1], x[1] - y[0]) if x and y else None
                if pin == "1":
                    add(
                        "gate_drive_characterized",
                        "pass" if delta in ((4.5, 4.5), (10.0, 10.0)) else "unknown",
                        volts=delta,
                        pages=[2],
                        test_ma=220,
                    )
                add(
                    "vgs_limit" if pin == "1" else "vds_limit",
                    window(delta, lo, hi)
                    if delta and (pin == "1" or delta[0] >= 0)
                    else "unknown",
                    volts=delta,
                    pins=[pin, "2"],
                    allowed=[lo, hi],
                )
        elif src == "led":
            vf = cond.led_vf.get(ref)
            currents = []
            led_paths = pulls(net_at("2"))
            for r, n, ohms in led_paths:
                if (
                    ohms
                    and vf
                    and net_at("1") == "GND"
                    and (supply := voltage(n, cond))
                ):
                    currents.append([max(0, x - vf) * 1000 / ohms for x in supply])
            current = (
                [sum(t) for t in zip(*currents)]
                if currents and len(currents) == len(led_paths)
                else None
            )
            add(
                "led_dc_limit",
                window(current, 0, 30),
                ma=current,
                vf=vf,
                max_ma_at_25c=30,
            )
    for targets, model_name in (
        (cond.boot_flash, "STM32F405"),
        (cond.led_vf, "WP7113ID"),
        (cond.load_ma, "AP2112K-3.3"),
    ):
        if any(applied.get(r) != model_name for r in targets):
            raise ValueError("condition target has incompatible model")
    if cond.fpga_mode and "CCGM1A1" not in applied.values():
        raise ValueError("unknown FPGA mode target")
    for bus in cond.buses:
        model = "I2C"
        src = "i2c"
        pages = [2, 3]
        if bus.sda == bus.scl or not {bus.sda, bus.scl} <= nets:
            raise ValueError("unknown I2C nets")
        grouped = defaultdict(list)
        for ref, address in bus.addresses.items():
            if (
                ref not in refs
                or refs[ref]["dnp_flag"]
                or not {bus.sda, bus.scl} <= set(pins[ref].values())
            ):
                raise ValueError("device is not on bus")
            grouped[address].append(ref)
        for addr, items in sorted(grouped.items()):
            ref = items[0]
            add(
                "address_collision",
                "fail" if len(items) > 1 else "pass",
                address=addr,
                devices=items,
                source_note="declared active devices",
                sda=bus.sda,
                scl=bus.scl,
            )
        for net in (bus.sda, bus.scl):
            ref = net
            paths = pulls(net)
            upper = {"standard": 1000, "fast": 300, "fast_plus": 120}[bus.mode]
            rp = rise = sink = None
            status = "unknown"
            if paths and len({p[1] for p in paths}) == 1 and all(p[2] for p in paths):
                supply = voltage(paths[0][1], cond)
                if supply and supply[0] > bus.vol:
                    rp = 1 / sum(1 / p[2] for p in paths)
                    rise = 0.8473 * rp * bus.capacitance_pf / 1000
                    sink = [(x - bus.vol) * 1000 / rp for x in supply]
                    status = "fail" if rise > upper else window(sink, 0, bus.sink_ma)
            add(
                "pull_rc",
                status,
                paths=paths,
                rp=rp,
                rise_ns=rise,
                max_ns=upper,
                sink_ma=sink,
                limit_ma=bus.sink_ma,
            )
    return {
        "checks": rows,
        "counts": dict(Counter(r["status"] for r in rows)),
        "applied": applied,
        "unmapped_candidates": skipped,
    }
