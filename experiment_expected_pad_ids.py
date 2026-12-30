"""E-3-2-C-3. python experiment_expected_pad_ids.py

web/facts.json의 실제 설계 자료로 Pad 모델을 만든 뒤, expected_pad_ids()로 기대 ID와
식별 근거를 다시 계산해 저장된 값과 대조한다.
graph.py와 adapters.py는 쓰지 않는다. 결과를 저장하지도 않는다.

저장된 값과의 비교(compare)는 이 실험 안에만 있다. 운영 코드의 검증 함수가 아니다.
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import random
import sys
import time
import tracemalloc
from unittest.mock import patch

from buildset import identity
from buildset.identity import (
    classify_pad_identities,
    expected_pad_ids,
    make_footprint_id,
    make_pad_id,
    make_scope,
)
from buildset.ontology import Footprint, Pad

ROOT = Path(__file__).resolve().parent
FOOTPRINTS = ("U5", "U6", "R26", "R27", "R5", "UEXT1")

failures = []


def check(label, actual, expected):
    """실제 값과 기대값을 한 줄로 보여 주고, 다르면 기록한다."""
    mark = "일치" if actual == expected else "불일치"
    if actual != expected:
        failures.append(label)
    print(f"  {label:<30} {actual!s:<10} (기대 {expected}) {mark}")


# ------------------------------------------------------------ 생성 경로


def footprint_model(scope, board):
    """원본 부품 기록으로 Footprint 모델을 만든다."""
    return Footprint(
        id=make_footprint_id(scope=scope, uuid=board["uuid"]),
        type="Footprint",
        scope=scope,
        uuid=board["uuid"],
        ref=board["ref"],
        value=board["value"],
        mpn=board["mpn"] or None,
        package=board["package"],
        layer=board["layer"],
        at=tuple(float(value) for value in board["at"]),
        dnp_flag=board["dnp_flag"],
    )


def pad_models(scope, footprint_uuid, source_pads):
    """원본 패드 목록 → 분류 → Pad ID → Pad 모델. 원본은 고치지 않는다.

    order는 현재 목록의 인덱스다. 이 실험에서만 쓰는 값이고, 실제 어댑터는
    원본 파일에서의 위치를 넣어야 한다.
    """
    records = [
        {
            "uuid": source.get("uuid"),
            "pin": source["pin"],
            "at": tuple(float(value) for value in source["at"]),
            "layers": None if source.get("layers") is None else tuple(source["layers"]),
            "order": index,
        }
        for index, source in enumerate(source_pads)
    ]

    identities = classify_pad_identities(records)

    return [
        Pad(
            id=make_pad_id(
                scope=scope,
                footprint_uuid=footprint_uuid,
                identity=found,
            ),
            type="Pad",
            scope=scope,
            uuid=record["uuid"],
            identity_basis=found.identity_basis,
            pin=record["pin"],
            role=source.get("role") or None,
            at=record["at"],
            order=record["order"],
            pad_type=None,
            layers=record["layers"],
        )
        for source, record, found in zip(source_pads, records, identities, strict=True)
    ]


def build_design(facts, scope):
    """여섯 부품의 (Footprint, Pad 목록)을 부품 이름별로 모은다."""
    design = {}
    for ref in FOOTPRINTS:
        board = facts["parts"][ref]["board"]
        design[ref] = (
            footprint_model(scope, board),
            pad_models(scope, board["uuid"], board["pads"]),
        )
    return design


# ---------------------------------------------------------- 재검증 경로


def compare(footprint, pads):
    """패드마다 (패드, 기대 결과, ID 일치, 근거 일치)를 돌려준다."""
    expected = expected_pad_ids(footprint=footprint, pads=pads)
    return [
        (
            pad,
            item,
            pad.id == item.expected_id,
            pad.identity_basis == item.identity.identity_basis,
        )
        for pad, item in zip(pads, expected, strict=True)
    ]


def tally(design):
    """설계 전체의 대조 결과를 센다. 불일치한 패드는 따로 모은다."""
    counts = Counter()
    mismatches = []
    for ref, (footprint, pads) in design.items():
        for pad, item, id_match, basis_match in compare(footprint, pads):
            counts["기대 ID 계산"] += 1
            counts["ID 일치" if id_match else "ID 불일치"] += 1
            counts["근거 일치" if basis_match else "근거 불일치"] += 1
            if not (id_match and basis_match):
                mismatches.append((ref, pad, item, id_match, basis_match))
    return counts, mismatches


def describe(ref, pad, item, id_match, basis_match):
    print(
        f"    {ref} pin {pad.pin} (order {pad.order}): "
        f"ID {'일치' if id_match else '불일치'}, 근거 {'일치' if basis_match else '불일치'}"
    )
    print(f"      저장된 근거 {pad.identity_basis:<9} ID {pad.id}")
    print(f"      기대 근거   {item.identity.identity_basis:<9} ID {item.expected_id}")


def replace_pad(design, ref, pin, **changes):
    """한 패드의 저장된 값만 바꾼 새 설계를 만든다. 받은 설계는 고치지 않는다."""
    footprint, pads = design[ref]
    index = next(i for i, pad in enumerate(pads) if pad.pin == pin)

    data = pads[index].model_dump()
    data.update(changes)
    changed = Pad.model_validate(data)

    new_pads = list(pads)
    new_pads[index] = changed
    return {**design, ref: (footprint, new_pads)}


# ---------------------------------------------------------------- 실험


def experiment_a(design):
    print("실험 A. GateMate 전체 패드 재계산")
    before = {
        ref: (footprint.model_dump(), [pad.model_dump() for pad in pads])
        for ref, (footprint, pads) in design.items()
    }

    counts, mismatches = tally(design)

    after = {
        ref: (footprint.model_dump(), [pad.model_dump() for pad in pads])
        for ref, (footprint, pads) in design.items()
    }
    changed = sum(before[ref] != after[ref] for ref in design)

    check("Footprint", len(design), 6)
    check("Pad", sum(len(pads) for _, pads in design.values()), 56)
    check("기대 ID 계산", counts["기대 ID 계산"], 56)
    check("ID 일치", counts["ID 일치"], 56)
    check("식별 근거 일치", counts["근거 일치"], 56)
    check("ID 불일치", counts["ID 불일치"], 0)
    check("근거 불일치", counts["근거 불일치"], 0)
    check("입력 변경", changed, 0)
    print()


def experiment_b(design):
    print("실험 B. 저장된 ID 손상 (U5 pin 17의 id를 '0' 64자로)")
    damaged = replace_pad(design, "U5", "17", id="0" * 64)

    counts, mismatches = tally(damaged)

    check("전체 기대 ID 계산", counts["기대 ID 계산"], 56)
    check("ID 일치", counts["ID 일치"], 55)
    check("ID 불일치", counts["ID 불일치"], 1)
    check("근거 불일치", counts["근거 불일치"], 0)
    for found in mismatches:
        describe(*found)
    check("불일치한 패드", [(ref, pad.pin) for ref, pad, *_ in mismatches], [("U5", "17")])
    print()


def experiment_c(design):
    print("실험 C. 저장된 식별 근거 손상 (U5 pin 17의 identity_basis를 ordinal로)")
    original = next(pad for pad in design["U5"][1] if pad.pin == "17")
    damaged = replace_pad(design, "U5", "17", identity_basis="ordinal")
    changed = next(pad for pad in damaged["U5"][1] if pad.pin == "17")

    # 전제: 바꾼 패드는 개별 모델 검증을 통과했고, 저장된 ID는 그대로다.
    check("바꾸기 전 저장된 근거", original.identity_basis, "geometry")
    check("바꾼 뒤 저장된 근거", changed.identity_basis, "ordinal")
    check("저장된 ID 유지", changed.id == original.id, True)

    counts, mismatches = tally(damaged)

    check("ID 일치", counts["ID 일치"], 56)
    check("ID 불일치", counts["ID 불일치"], 0)
    check("근거 일치", counts["근거 일치"], 55)
    check("근거 불일치", counts["근거 불일치"], 1)
    for found in mismatches:
        describe(*found)
    print("  → ID만 비교하면 56개가 모두 통과한다. 다시 결정한 근거가 있어야 드러난다.")
    print()


def experiment_d(facts, scope):
    print("실험 D. 중복 geometry 패드 삭제 (R26에 pin 2를 하나 더한 뒤 그 패드만 제거)")
    board = facts["parts"]["R26"]["board"]
    second = next(pad for pad in board["pads"] if pad["pin"] == "2")
    three_sources = [*board["pads"], deepcopy(second)]

    footprint = footprint_model(scope, board)
    p1, p2, p3 = pad_models(scope, board["uuid"], three_sources)

    # 전제: 세 패드는 정상 생성됐다.
    check("생성 시 근거 (P1, P2, P3)", [p.identity_basis for p in (p1, p2, p3)], ["geometry", "ordinal", "ordinal"])
    full = compare(footprint, [p1, p2, p3])
    check("세 패드 모두 일치", all(i and b for _, _, i, b in full), True)

    # P3만 제거한다. P1과 P2의 저장된 정보는 그대로다.
    rows = compare(footprint, [p1, p2])
    (_, e1, id1, basis1), (_, e2, id2, basis2) = rows

    check("P1 저장된 근거", p1.identity_basis, "geometry")
    check("P1 기대 근거", e1.identity.identity_basis, "geometry")
    check("P1 ID 일치", id1, True)
    check("P1 근거 일치", basis1, True)
    check("P2 저장된 근거", p2.identity_basis, "ordinal")
    check("P2 기대 근거", e2.identity.identity_basis, "geometry")
    check("P2 ID 일치", id2, False)
    check("P2 근거 일치", basis2, False)
    print(f"    P2 저장된 ID {p2.id}")
    print(f"    P2 기대 ID   {e2.expected_id}")
    print()


def experiment_e(facts, scope):
    print("실험 E. 입력 순서 변경 (U5의 20개에 중복 패드 3개 추가, 100회 섞기)")
    board = facts["parts"]["U5"]["board"]
    by_pin = {pad["pin"]: pad for pad in board["pads"]}
    sources = [
        *board["pads"],
        deepcopy(by_pin["1"]),
        deepcopy(by_pin["1"]),
        deepcopy(by_pin["2"]),
    ]

    footprint = footprint_model(scope, board)
    pads = pad_models(scope, board["uuid"], sources)

    def by_order(rows):
        return {
            pad.order: (item.expected_id, item.identity.identity_basis, item.identity.ordinal)
            for pad, item, _, _ in rows
        }

    baseline = by_order(compare(footprint, pads))
    check("패드", len(pads), 23)
    check("근거 구성", dict(sorted(Counter(v[1] for v in baseline.values()).items())), {"geometry": 18, "ordinal": 5})

    shuffler = random.Random(20261229)
    changed = Counter()
    moved = 0
    for _ in range(100):
        shuffled = list(pads)
        shuffler.shuffle(shuffled)
        moved += shuffled != pads

        result = by_order(compare(footprint, shuffled))
        for order, (pad_id, basis, ordinal) in result.items():
            changed["ID"] += pad_id != baseline[order][0]
            changed["근거"] += basis != baseline[order][1]
            changed["ordinal"] += ordinal != baseline[order][2]

    check("순서가 실제로 바뀐 횟수", moved, 100)
    check("ID 변경", changed["ID"], 0)
    check("식별 근거 변경", changed["근거"], 0)
    check("ordinal 변경", changed["ordinal"], 0)
    print()


def large_pads(scope):
    """UUID 60,000 + 유일한 geometry 20,000 + 같은 geometry 두 개씩 10,000묶음."""
    pads = []
    for i in range(60_000):
        pads.append(Pad(
            id=f"stored-{i}", type="Pad", scope=scope, uuid=f"uuid-{i}",
            identity_basis="source_uuid", pin=str(i), at=(float(i), 0.0),
            order=None, layers=("F.Cu",),
        ))
    for i in range(20_000):
        pads.append(Pad(
            id=f"stored-{60_000 + i}", type="Pad", scope=scope, uuid=None,
            identity_basis="geometry", pin=str(i), at=(float(i), 1.0),
            order=None, layers=("F.Cu",),
        ))
    for group in range(10_000):
        for member in range(2):
            pads.append(Pad(
                id=f"stored-{80_000 + 2 * group + member}", type="Pad", scope=scope, uuid=None,
                identity_basis="ordinal", pin=str(group), at=(float(group), 2.0),
                order=2 * group + member, layers=("F.Cu",),
            ))
    random.Random(7).shuffle(pads)
    return pads


def experiment_f(facts, scope):
    print("실험 F. 대규모 처리 (패드 100,000개)")
    footprint = footprint_model(scope, facts["parts"]["U5"]["board"])
    pads = large_pads(scope)

    # 호출 횟수 감시. 시간과 메모리는 감시 없이 따로 잰다.
    with (
        patch.object(identity, "_classify_pad_identities", wraps=identity._classify_pad_identities) as classify,
        patch.object(identity, "make_pad_geometry_key", wraps=identity.make_pad_geometry_key) as make_key,
        patch.object(identity, "make_pad_id", wraps=identity.make_pad_id) as make_id,
    ):
        result = expected_pad_ids(footprint=footprint, pads=pads)

    bases = Counter(item.identity.identity_basis for item in result)
    check("_classify_pad_identities()", classify.call_count, 1)
    check("make_pad_geometry_key()", make_key.call_count, 40_000)
    check("make_pad_id()", make_id.call_count, 100_000)
    check("최종 결과 개수", len(result), 100_000)
    check("서로 다른 기대 ID", len({item.expected_id for item in result}), 100_000)
    check("source_uuid", bases["source_uuid"], 60_000)
    check("geometry", bases["geometry"], 20_000)
    check("ordinal", bases["ordinal"], 20_000)
    del result, classify, make_key, make_id

    times = []
    for _ in range(3):
        started = time.perf_counter()
        expected_pad_ids(footprint=footprint, pads=pads)
        times.append(time.perf_counter() - started)

    tracemalloc.start()
    result = expected_pad_ids(footprint=footprint, pads=pads)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(f"  전체 실행 시간     {min(times) * 1000:.0f} ms (3회 중 최소)")
    print(f"  최대 추가 메모리   {peak / 1e6:.1f} MB (반환 뒤 결과가 차지하는 양 {current / 1e6:.1f} MB)")
    print()


def main():
    facts = json.loads((ROOT / "web" / "facts.json").read_text(encoding="utf-8"))
    original = deepcopy(facts)
    scope = make_scope("workspace-test", "GateMateA1-EVB", "Rev-A")

    design = build_design(facts, scope)

    experiment_a(design)
    experiment_b(design)
    experiment_c(design)
    experiment_d(facts, scope)
    experiment_e(facts, scope)
    experiment_f(facts, scope)

    print("원본 자료 보존")
    check("facts.json 내용 변경", facts != original, False)
    print()

    if failures:
        print(f"기대값과 다른 항목 {len(failures)}개: {failures}")
        return 1
    print("모든 항목이 기대값과 같습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
