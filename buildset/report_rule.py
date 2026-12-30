"""검사별 판정에서 설계 검토 범위의 종합 결과를 구한다."""
from typing import Literal

Verdict = Literal["pass", "fail", "unknown"]


def summarize_verdicts(verdicts: tuple[Verdict, ...]) -> Verdict:
    """마지막 줄을 판정 코드로 교체하세요.

    입력은 이미 검증된 판정들의 튜플입니다. 순서와 중복은 결과에 영향을 주지 않습니다.
    - fail이 하나라도 있으면 fail
    - fail이 없고 unknown이 하나라도 있으면 unknown
    - 비어 있으면 unknown
    - 한 건 이상이고 모두 pass이면 pass
    """
    # 1. 위반이 하나라도 확정됐다면 다른 근거가 부족해도 결론은 같다.
    if "fail" in verdicts:
        return "fail"

    # 2. pass는 근거가 모두 갖춰졌을 때만 반환한다.
    #    all(())은 True다. 비어 있는지 먼저 보지 않으면 검사 0건이 통과가 된다.
    if verdicts and all(verdict == "pass" for verdict in verdicts):
        return "pass"

    # 3. 검사한 항목이 없거나 unknown이 남아 있다.
    return "unknown"
