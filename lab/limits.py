"""07 AltLimit · 부품 대체 / 전자회로·공차"""

from fractions import Fraction


def check_limits(case: dict):
    """주어진 정격별 최악의 전압 여유를 V 단위로 반환한다.

    tolerance는 상대 공차이며 0.05는 ±5%를 뜻한다.
    같은 kind의 정격은 모두 적용되는 조건으로 보고 최솟값을 반환한다.
    소수점 6자리 반올림으로 음수 여유가 0이 되면 -0.000001로 표시한다.
    """
    def number(value, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a finite number")
        try:
            return Fraction(str(value))
        except ValueError as exc:
            raise ValueError(f"{name} must be a finite number") from exc

    volts = number(case.get("volts"), "volts")
    tolerance = number(case.get("tolerance"), "tolerance")
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")

    delta = abs(volts) * tolerance
    voltage_low = volts - delta
    voltage_high = volts + delta

    margins = {}
    for rating in case["ratings"]:
        if rating.get("unit") != "V":
            raise ValueError("rating unit must be V")

        kind = rating.get("kind")
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("rating kind is required")

        low = number(rating.get("low"), "rating low")
        high = number(rating.get("high"), "rating high")
        if low > high:
            raise ValueError("rating low must not exceed high")

        margin = min(voltage_low - low, high - voltage_high)
        margins[kind] = min(margins.get(kind, margin), margin)

    result = {}
    for kind in sorted(margins):
        margin = margins[kind]
        rounded = round(margin, 6)
        if margin < 0 and rounded == 0:
            rounded = Fraction(-1, 10**6)
        result[kind] = float(rounded)
    return result
