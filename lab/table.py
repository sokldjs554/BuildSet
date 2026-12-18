"""01 표 구조 복원 · 단위 상속 / 좌표·행렬"""

import math


class _Table:
    @staticmethod
    def finite_number(value) -> bool:
        if type(value) not in (int, float):
            return False
        try:
            return math.isfinite(value)
        except OverflowError:
            return False

    @staticmethod
    def ordered_rows(case: dict) -> list[dict]:
        rows = case.get("rows")
        boxes = case.get("boxes")
        if not isinstance(rows, (list, tuple)) or not isinstance(boxes, (list, tuple)):
            raise ValueError("rows and boxes must be lists or tuples")
        if len(rows) != len(boxes):
            raise ValueError("rows and boxes must have the same length")

        pairs = list(zip(rows, boxes))
        for row, box in pairs:
            if not isinstance(row, dict):
                raise ValueError("each row must be a mapping")
            kind = row.get("kind")
            if not isinstance(kind, str) or not kind.strip():
                raise ValueError("each row must have an explicit kind")
            if not isinstance(box, (list, tuple)) or len(box) != 4:
                raise ValueError("each box must contain x0, y0, x1 and y1")
            if not all(_Table.finite_number(value) for value in box):
                raise ValueError("box coordinates must be finite numbers")
            x0, y0, x1, y1 = box
            if x0 >= x1 or y0 >= y1:
                raise ValueError("box must have positive width and height")

        return [row for row, _ in sorted(pairs, key=lambda pair: (pair[1][1], pair[1][0]))]


def align_cells(case: dict) -> list[str]:
    """한 페이지의 좌상단 기준 좌표로 위→아래, 왼쪽→오른쪽 순서로 정렬한다.

    rows[i]와 boxes[i]를 함께 이동하며, 이미 주어진 kind를 바꾸지 않는다.
    """
    return [row["kind"] for row in _Table.ordered_rows(case)]


def inherit_headers(case: dict) -> float | None:
    """명시된 정상 동작 VCC 행이 하나일 때 그 행의 V 단위 상한을 반환한다.

    부모 헤더·병합 범위가 없는 입력이므로 누락된 문맥을 다른 표에서
    채우지 않는다. 조건별 행이 여러 개이거나 단위·범위가 불명확하면 None.
    guard의 실제 적용 여부는 이 입력만으로 판단하지 않는다.
    """
    candidates = [
        row
        for row in _Table.ordered_rows(case)
        if row.get("kind") == "operating" and row.get("signal") == "VCC"
    ]
    if len(candidates) != 1:
        return None
    row = candidates[0]
    if row.get("unit") != "V" or not isinstance(row.get("guard"), str):
        return None
    low, high = row.get("low"), row.get("high")
    if not _Table.finite_number(low) or not _Table.finite_number(high) or low > high:
        return None
    return float(high)
