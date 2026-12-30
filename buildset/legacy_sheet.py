"""Flat Eeschema v4 with the shipped cache library. Derive pin groups from wire geometry."""

import re
from collections import defaultdict

from .multi_board import put


def legacy_sheet(sheet, library):
    sheet = sheet.replace("\r\n", "\n")
    library = library.replace("\r\n", "\n")
    if (
        not sheet.startswith("EESchema Schematic File Version 4")
        or "$Sheet" in sheet
        or "Wire Bus" in sheet
    ):
        raise ValueError("expected flat legacy schematic")
    symbols = {}
    for block in re.findall(r"^DEF (.+?)^ENDDEF", library, re.MULTILINE | re.DOTALL):
        pins = []
        for line in block.splitlines():
            if line.startswith("X "):
                _, _name, num, x, y, *rest = line.split()
                if rest[4] not in ("0", "1"):
                    raise ValueError("multi-unit symbol")
                pins.append((num, int(x), int(y)))
        put(symbols, block.split()[0], pins)
    parent = {}
    points = {}
    labels = []
    refs = set()
    wires = []

    def find(k):
        parent.setdefault(k, k)
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def join(a, b):
        parent[find(a)] = find(b)

    for block in re.findall(
        r"^\$Comp\n(.*?)^\$EndComp", sheet, re.DOTALL | re.MULTILINE
    ):
        lines = block.strip().splitlines()
        _, lib, ref = lines[0].split()
        (position,) = [v for v in lines if v.startswith("P ")]
        ox, oy = map(int, position.split()[1:])
        a, b, c, d = map(int, lines[-1].split())
        key = lib.replace(":", "_")
        if key not in symbols:
            raise ValueError("missing cached symbol")
        for pin, x, y in symbols[key]:
            pos = ox + a * x + b * y, oy + c * x + d * y
            find(pos)
            if ref.startswith("#"):
                if lib != "power:PWR_FLAG":
                    labels.append((pos, lib.split(":")[-1]))
            else:
                refs.add(ref)
                join(pos, points.setdefault((ref, pin), pos))
    lines = sheet.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("Wire Wire Line"):
            x, y, z, t = map(int, lines[i + 1].split())
            wires.append((x, y, z, t))
            join((x, y), (z, t))
        elif line.startswith("Connection ~"):
            find(tuple(map(int, line.split()[2:])))
        elif line.startswith(("Text Label", "Text GLabel")):
            pos = tuple(map(int, line.split()[2:4]))
            find(pos)
            labels.append((pos, "/" + lines[i + 1]))
    # Join T junctions and explicitly marked crossings. An unmarked X is not a node.
    if len(parent) * len(wires) > 10000000:
        raise ValueError("legacy sheet too large")
    for x, y, z, t in wires:
        for u, v in parent:
            if (
                min(x, z) <= u <= max(x, z)
                and min(y, t) <= v <= max(y, t)
                and (u - x) * (t - y) == (v - y) * (z - x)
            ):
                join((u, v), (x, y))
    known = {}
    for pos, label in labels:
        join(pos, known.setdefault(label, pos))
    groups = defaultdict(list)
    for k, pos in points.items():
        groups[find(pos)].append(k)
    choices = defaultdict(set)
    for pos, label in labels:
        choices[find(pos)].add(label)
    names = {
        pos: min(values, key=lambda s: (s.startswith("/"), s))
        for pos, values in choices.items()
    }
    pins = {}
    for pos, keys in groups.items():
        if len(keys) == 1 and pos not in names:
            continue
        for k in keys:
            pins[k] = names.get(pos, "Net-" + str(pos))
    if not pins:
        raise ValueError("empty legacy netlist")
    return pins, refs, [], [sorted(v) for v in choices.values() if len(v) > 1]


def manufacturer_numbers(sheet):
    """Read only the explicit, named manufacturer/number field, preserving line numbers."""
    numbers = {}
    for i, line in enumerate(sheet.splitlines(), 1):
        if line.startswith("L "):
            ref = line.split()[-1]
        if line.startswith("F ") and line.endswith('"MFG,MFG#"'):
            match = re.match(r'F \d+ "([^"]+)"', line)
            if match and "," in match[1]:
                number = match[1].split(",", 1)[1].strip()
                if number:
                    put(numbers, ref, (number, i))
    return numbers
