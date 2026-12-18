"""02 단위·조건 정규화 · 부호 보존 / 차원·구간"""

import operator
import re
from fractions import Fraction


class _Resistance:
    scales = {"": 1, "R": 1, "r": 1, "k": 1000, "K": 1000, "M": 1000000, "m": Fraction(1, 1000)}
    standard = re.compile(
        r"(?P<number>[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))\s*"
        r"(?P<prefix>[mkKM]?)\s*(?:Ω|(?i:ohms?))"
    )
    code = re.compile(
        r"(?P<sign>[+-]?)(?P<whole>[0-9]*)(?P<prefix>[RrKkM])"
        r"(?P<tail>[0-9]*)(?:\s*(?:Ω|(?i:ohms?)))?"
    )
    condition = re.compile(
        r"(?P<op>higher\s+than|at\s+least|lower\s+than|at\s+most|>=|<=|>|<|≥|≤)"
        r"\s*(?P<quantity>.+)",
        flags=re.IGNORECASE,
    )
    comparisons = {
        "higher than": operator.gt, ">": operator.gt,
        "at least": operator.ge, ">=": operator.ge, "≥": operator.ge,
        "lower than": operator.lt, "<": operator.lt,
        "at most": operator.le, "<=": operator.le, "≤": operator.le,
    }

    @staticmethod
    def read(text: str) -> Fraction | None:
        if not isinstance(text, str):
            return None
        text = text.strip().replace("Ω", "Ω").replace("−", "-")
        standard = _Resistance.standard.fullmatch(text)
        code = _Resistance.code.fullmatch(text) if standard is None else None
        try:
            if standard is not None:
                value = Fraction(standard["number"]) * _Resistance.scales[standard["prefix"]]
            elif code is not None and (code["whole"] or code["tail"]):
                number = f"{code['sign']}{code['whole'] or '0'}.{code['tail'] or '0'}"
                value = Fraction(number) * _Resistance.scales[code["prefix"]]
            else:
                return None
        except (ValueError, OverflowError):
            return None
        return value if value >= 0 else None


def parse_quantity(case: dict) -> int | float | None:
    """저항 표기를 Ω로 변환한다. 단위·저항 표기 문자가 없거나 음수이면 None.

    소수와 R/K/M 표기를 지원하며, 다른 물리량이나 범위·공차는 추정하지 않는다.
    """
    value = _Resistance.read(case.get("notation"))
    if value is None:
        return None
    if value.denominator == 1:
        return value.numerator
    try:
        result = float(value)
    except OverflowError:
        return None
    return result if result != 0 or value == 0 else None


def parse_guard(case: dict) -> bool | None:
    """단일 저항 비교 조건을 판정한다. 해석할 수 없으면 False와 구분해 None.

    비교는 문자열 수치를 정확한 비율로 변환한 뒤 수행해 경계 포함을 보존한다.
    복합 조건·다른 물리량·공차를 일부만 해석하거나 임의로 보완하지 않는다.
    """
    quote = case.get("quote")
    if not isinstance(quote, str):
        return None
    match = _Resistance.condition.fullmatch(quote.strip())
    if match is None:
        return None
    threshold = _Resistance.read(match["quantity"])
    actual = _Resistance.read(case.get("test"))
    if threshold is None or actual is None:
        return None
    op = " ".join(match["op"].lower().split())
    return _Resistance.comparisons[op](actual, threshold)
