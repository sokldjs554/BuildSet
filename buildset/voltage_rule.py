"""디지털 단방향 신호의 정적 전압 호환성. 맨 아래 함수 본문만 작성하세요."""
from dataclasses import dataclass, fields
from typing import Literal

Verdict = Literal["pass", "fail", "unknown"]


@dataclass(frozen=True, slots=True, kw_only=True)
class VoltageInputs:
    """같은 기준 전위와 동작 조건에서 비교 가능한 값. 단위 mV. 자료가 없으면 None."""

    voh_min: int | None = None   # 송신 측이 보장하는 HIGH 최저 전압
    vih_min: int | None = None   # 수신 측이 HIGH로 인식하는 최저 전압
    vol_max: int | None = None   # 송신 측이 보장하는 LOW 최고 전압
    vil_max: int | None = None   # 수신 측이 LOW로 인식하는 최고 전압
    vout_max: int | None = None  # 수신 핀에 도달할 수 있는 최대 신호 전압
    vin_max: int | None = None   # 수신 핀의 허용 입력 전압 상한 (정상 동작 기준)

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if value is not None and type(value) is not int:
                raise TypeError(f"{field.name} must be integer mV or None")
        if self.voh_min is not None and self.vout_max is not None and self.voh_min > self.vout_max:
            raise ValueError("voh_min exceeds vout_max")
        if self.vil_max is not None and self.vih_min is not None and self.vil_max > self.vih_min:
            raise ValueError("vil_max exceeds vih_min")


@dataclass(frozen=True, slots=True, kw_only=True)
class VoltageResult:
    high: Verdict
    low: Verdict
    upper: Verdict

    def __post_init__(self) -> None:
        for value in (self.high, self.low, self.upper):
            if value not in ("pass", "fail", "unknown"):
                raise ValueError("unsupported voltage verdict")

    @property
    def overall(self) -> Verdict:
        results = (self.high, self.low, self.upper)
        if "fail" in results:
            return "fail"
        return "unknown" if "unknown" in results else "pass"


def check_voltage_compatibility(v: VoltageInputs) -> VoltageResult:
    """아래 판정 세 가지를 독립적으로 계산하세요.

    1. high  ⟶ voh_min >= vih_min 이면 pass
    2. low   ⟶ vol_max <= vil_max 이면 pass
    3. upper ⟶ vout_max <= vin_max 이면 pass

    비교한 조건이 거짓이면 fail, 근거가 부족하면 해당 항목만 unknown입니다.
    예외가 하나 있습니다. vout_max가 없어도 voh_min이 vin_max보다 높으면
    HIGH 최저 전압부터 상한을 넘으므로 upper는 fail입니다.
    voh_min이 상한 이하인 것만으로 upper를 pass로 판정할 수는 없습니다.

    0 mV는 유효한 값입니다. 누락 여부는 is None으로 확인하세요.
    반환 형태는 VoltageResult(high=high, low=low, upper=upper)입니다.
    """
    # 세 검사는 서로의 결과를 보지 않는다. 한쪽의 자료가 없어도 나머지는 판정한다.
    # 누락은 is None으로 본다. 참·거짓으로 보면 0 mV가 자료 없음이 된다.
    high: Verdict
    low: Verdict
    upper: Verdict

    # 1. HIGH 호환성
    if v.voh_min is None or v.vih_min is None:
        high = "unknown"
    else:
        high = "pass" if v.voh_min >= v.vih_min else "fail"

    # 2. LOW 호환성
    if v.vol_max is None or v.vil_max is None:
        low = "unknown"
    else:
        low = "pass" if v.vol_max <= v.vil_max else "fail"

    # 3. 과전압 검사
    if v.vin_max is None:
        # 상한을 모르면 어떤 출력 전압도 비교할 수 없다.
        upper = "unknown"
    elif v.vout_max is not None:
        upper = "pass" if v.vout_max <= v.vin_max else "fail"
    elif v.voh_min is not None and v.voh_min > v.vin_max:
        # 최대 전압은 모르지만 HIGH의 최저 전압부터 상한을 넘는다.
        upper = "fail"
    else:
        # voh_min이 상한 이하여도 pass가 아니다. 실제 HIGH는 그보다 높을 수 있다.
        upper = "unknown"

    return VoltageResult(high=high, low=low, upper=upper)
