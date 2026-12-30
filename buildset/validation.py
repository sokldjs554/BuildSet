"""BuildSet의 공통 입력 검증.

노드 모델(ontology.py)과 식별자 생성(identity.py)이 같은 규칙을 쓰도록 한 곳에 둔다.
이 파일은 buildset의 다른 모듈을 가져오지 않는다. 그래야 순환 import가 생기지 않는다.

자료형이 틀리면 TypeError, 값이 틀리면 ValueError다. 어느 함수도 값을 고쳐서 돌려주지 않는다.
"""


def validate_utf8_text(
    name: str,
    value: object,
) -> str:
    """문자열 자료형과 UTF-8 인코딩 가능 여부를 검증한다."""

    # 1. 문자열 자료형 검사
    if not isinstance(value, str):
        # 2. 문자열이 아니면 TypeError 발생
        #    정수나 바이트열을 문자열로 바꿔 받지 않는다.
        raise TypeError(f"{name} must be str, not {type(value).__name__}")

    # 3. UTF-8 인코딩 시도
    #    짝 없는 대리 문자는 Python 문자열에는 담기지만 UTF-8로는 적을 수 없다.
    #    그런 값은 해시할 수도, JSON으로 저장할 수도 없다.
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        # 4. UnicodeEncodeError를 ValueError로 변환
        #    원래 예외를 from exc로 보존
        raise ValueError(f"{name} must be valid UTF-8 text") from exc

    # 5. 원본 문자열 반환
    #    빈 문자열과 공백뿐인 문자열은 여기서 막지 않는다.
    return value


def validate_part(
    name: str,
    value: object,
) -> str:
    """비어 있지 않은 유효한 식별 재료를 검증한다."""

    # 1. validate_utf8_text() 호출
    value = validate_utf8_text(name, value)

    # 2. 빈 문자열 또는 공백뿐인 문자열 검사
    #    strip()은 판단에만 쓴다. 잘라낸 값을 쓰지 않는다.
    if not value.strip():
        # 3. 위반 시 ValueError 발생
        raise ValueError(f"{name} must not be empty or whitespace only")

    # 4. 원본 문자열 반환
    return value


def validate_pin(value: object) -> str:
    """번호 없는 물리적 패드를 포함해 핀 번호를 검증한다."""

    # 1. validate_utf8_text() 호출
    value = validate_utf8_text("pin", value)

    # 2. 빈 문자열이면 허용
    #    KiCad는 페이스트 개구부처럼 핀 번호가 없는 패드를 빈 문자열로 적는다.
    if value == "":
        return value

    # 3. 공백뿐인 문자열이면 ValueError 발생
    if not value.strip():
        #    빈 핀은 허용이므로 메시지는 "비어 있다"고 말하지 않는다.
        raise ValueError("pin must not be whitespace only")

    # 4. 원본 문자열 반환
    return value


def validate_layer_names(
    value: object,
) -> tuple[str, ...] | None:
    """물리적 패드의 모든 층 이름을 검증한다."""

    # 1. None이면 그대로 반환
    #    None은 층 정보를 확보하지 못한 경우다. 빈 튜플과 구분한다.
    if value is None:
        return None

    # 2. tuple 자료형 검사
    if not isinstance(value, tuple):
        # 3. tuple이 아니면 TypeError 발생
        raise TypeError(
            f"layers must be tuple or None, not {type(value).__name__}"
        )

    # 4. enumerate()를 사용해 모든 층 순회
    #    정렬에 맡기지 않는다. 원소가 하나면 비교가 일어나지 않는다.
    for index, layer in enumerate(value):
        # 5. validate_part() 호출
        #    오류 메시지에 layers[0] 등 원소 위치 포함
        validate_part(f"layers[{index}]", layer)

    # 6. 원본 튜플 반환
    #    정렬과 중복 제거는 하지 않는다. 그것은 식별 재료를 만들 때만 한다.
    return value
