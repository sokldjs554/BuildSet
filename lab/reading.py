"""03 OCR·VLM 검증 · 오독 방지 / 문자 정렬"""


def reconcile_readings(case: dict) -> str:
    """필수 native·ocr와 제공된 vlm 판독이 모두 일치할 때만 accept한다.

    앞뒤 공백만 제거하고 숫자·소수점·부호·단위를 그대로 비교한다.
    빈 값이나 비문자열, 하나라도 다른 판독은 다수결 없이 review로 보낸다.
    accept는 문자열 일치이며 원문 정답이나 근거 독립성을 보장하지 않는다.
    boxes에는 판독별 영역 대응 정보가 없어 동일 셀인지 추정하지 않는다.
    """
    readings = [case.get("native"), case.get("ocr")]
    if "vlm" in case:
        readings.append(case["vlm"])
    if any(not isinstance(value, str) or not value.strip() for value in readings):
        return "review"

    normalized = {value.strip() for value in readings}
    return "accept" if len(normalized) == 1 else "review"
