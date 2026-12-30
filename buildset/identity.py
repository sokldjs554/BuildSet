"""BuildSet Knowledge Graph의 결정적 식별자 생성."""

import hashlib
import json
import math

from dataclasses import dataclass
from typing import get_args

from .ontology import (
    DeviceType,
    Footprint,
    Net,
    NodeType,
    Pad,
    PadIdentityBasis,
    Terminal,
)
from .validation import (
    validate_layer_names,
    validate_part,
    validate_pin,
)

# 허용하는 노드 유형은 온톨로지의 선언에서 가져온다. 여기에 다시 적지 않는다.
_NODE_TYPES = frozenset(get_args(NodeType))

# 허용하는 패드 식별 근거도 온톨로지의 선언에서 가져온다. 모듈을 불러올 때 한 번 만든다.
_PAD_IDENTITY_BASES = frozenset(
    get_args(PadIdentityBasis)
)


def _digest(parts: list[str]) -> str:
    """검증된 문자열 배열을 결정적인 형식으로 인코딩한다."""

    # 1. json.dumps()로 배열 직렬화
    #    배열로 적으면 값 안에 어떤 문자가 있어도 원소의 경계가 섞이지 않는다.
    text = json.dumps(
        parts,
        # 2. ensure_ascii=False 적용
        ensure_ascii=False,
        # 3. separators=(",", ":") 적용
        separators=(",", ":"),
    )

    # 4. UTF-8 바이트열로 변환
    data = text.encode("utf-8")

    # 5. hashlib.sha256() 적용
    # 6. hexdigest() 결과 반환
    #    내장 hash()는 실행마다 값이 달라지므로 쓰지 않는다.
    return hashlib.sha256(data).hexdigest()


def _make_node_id(
    scope: str,
    node_type: NodeType,
    named_parts: tuple[tuple[str, object], ...],
) -> str:
    """인자 이름을 사용해 식별 재료를 검증하고 노드 ID를 생성한다."""

    # 1. scope 검증
    scope = validate_part("scope", scope)

    # 2. node_type의 자료형과 공백 검증
    node_type = validate_part("node_type", node_type)

    # 3. 허용 노드 유형 검사
    if node_type not in _NODE_TYPES:
        raise ValueError(f"unsupported node_type {node_type!r}")

    # 4. 식별 재료가 하나 이상 있는지 확인
    #    이 경우는 make_node_id()에서만 생기므로 메시지는 그 인자 이름을 쓴다.
    if not named_parts:
        raise ValueError("local_parts must contain at least one part")

    # 5. 이름과 값의 쌍을 순회
    # 6. validate_part(name, value) 실행
    # 7. 검증된 값만 별도 목록에 저장
    #    이름은 오류 메시지에만 쓴다. 해시 재료에는 들어가지 않는다.
    checked = [
        validate_part(name, value)
        for name, value in named_parts
    ]

    # 8. buildset.node.v1 규칙으로 배열 생성
    parts = [
        "buildset.node.v1",
        scope,
        node_type,
        *checked,
    ]

    # 9. _digest() 호출
    # 10. ID 반환
    return _digest(parts)


def make_scope(
    workspace_id: str,
    project_id: str,
    revision_id: str,
) -> str:
    """고객, 프로젝트, 설계 판본을 구분하는 범위를 생성한다."""

    # 1. workspace_id 검증
    workspace_id = validate_part("workspace_id", workspace_id)

    # 2. project_id 검증
    project_id = validate_part("project_id", project_id)

    # 3. revision_id 검증
    revision_id = validate_part("revision_id", revision_id)

    # 4. 정해진 순서로 식별 재료 목록 생성
    parts = [
        # 5. 첫 번째 원소에 범위 생성 규칙 버전 지정
        "buildset.scope.v1",
        workspace_id,
        project_id,
        revision_id,
    ]

    # 6. _digest() 호출
    # 7. 생성된 scope 반환
    return _digest(parts)


def make_node_id(
    scope: str,
    node_type: NodeType,
    *local_parts: str,
) -> str:
    """설계 범위, 노드 유형, 식별 재료로 노드 ID를 생성한다."""

    # 1. enumerate()를 사용해 식별 재료 순회
    # 2. local_parts[0], local_parts[1] 등의 인자 이름 생성
    # 3. 이름과 값의 쌍을 튜플로 구성
    #    여기서는 이름만 붙인다. 검증은 _make_node_id()가 한 번만 한다.
    named_parts = tuple(
        (f"local_parts[{index}]", part)
        for index, part in enumerate(local_parts)
    )

    # 4. _make_node_id() 호출
    # 5. 결과 반환
    return _make_node_id(scope, node_type, named_parts)


def make_footprint_id(
    *,
    scope: str,
    uuid: str,
) -> str:
    """설계 범위와 원본 부품 UUID로 Footprint ID를 생성한다."""

    # 1. uuid의 이름과 값을 식별 재료로 구성
    #    ref, value, at은 바뀌어도 같은 부품이므로 재료가 아니다.
    named_parts = (("uuid", uuid),)

    # 2. 노드 유형 Footprint 지정
    # 3. _make_node_id() 호출 및 결과 반환
    return _make_node_id(scope, "Footprint", named_parts)


def make_net_id(
    *,
    scope: str,
    name: str,
) -> str:
    """설계 범위와 신호 이름으로 Net ID를 생성한다."""

    # 1. name의 이름과 값을 식별 재료로 구성
    named_parts = (("name", name),)

    # 2. 노드 유형 Net 지정
    # 3. _make_node_id() 호출 및 결과 반환
    return _make_node_id(scope, "Net", named_parts)


def make_device_type_id(
    *,
    manufacturer: str,
    mpn: str,
) -> str:
    """제조사와 제조사 부품번호로 DeviceType ID를 생성한다."""

    # 1. manufacturer와 mpn을 순서대로 구성
    named_parts = (
        ("manufacturer", manufacturer),
        ("mpn", mpn),
    )

    # 2. scope를 catalog로 고정
    #    부품 종류는 설계에 속하지 않는다. 호출자가 범위를 정할 수 없게 인자로 받지 않는다.
    # 3. 노드 유형 DeviceType 지정
    # 4. _make_node_id() 호출 및 결과 반환
    return _make_node_id("catalog", "DeviceType", named_parts)


def make_terminal_id(
    *,
    scope: str,
    footprint_uuid: str,
    pin: str,
) -> str:
    """소유 부품 UUID와 핀 번호로 Terminal ID를 생성한다."""

    # 1. footprint_uuid와 pin을 순서대로 구성
    #    status와 rule은 판정 결과이므로 재료가 아니다.
    named_parts = (
        ("footprint_uuid", footprint_uuid),
        ("pin", pin),
    )

    # 2. 노드 유형 Terminal 지정
    # 3. _make_node_id() 호출 및 결과 반환
    return _make_node_id(scope, "Terminal", named_parts)


def make_pad_geometry_key(
    *,
    pin: str,
    at: tuple[float, float] | tuple[float, float, float],
    layers: tuple[str, ...] | None,
) -> str:
    """물리적 패드의 위치 기반 식별 재료를 생성한다."""

    # 1. pin이 문자열인지 검사
    # 2. 빈 문자열이면 그대로 허용
    # 3. 빈 문자열이 아니면 공백뿐인 핀과 UTF-8로 적을 수 없는 핀을 거부
    #    세 단계 모두 validate_pin()이 한다. Pad 모델도 같은 함수를 쓴다.
    pin = validate_pin(pin)

    # 4. at이 튜플인지 검사
    if not isinstance(at, tuple):
        raise TypeError(f"at must be tuple, not {type(at).__name__}")

    # 5. at의 길이가 2 또는 3인지 검사
    if len(at) not in (2, 3):
        raise ValueError(f"at must have 2 or 3 numbers, not {len(at)}")

    # 6. 좌표와 회전각을 순회
    #    회전각은 식별 재료에서 빠지지만 유효성은 X, Y와 똑같이 검사한다.
    numbers = []
    for index, value in enumerate(at):
        # 7. 각 원소가 bool인지 검사하고 거부
        #    bool은 int의 하위 클래스라서 숫자 검사보다 먼저 봐야 한다.
        if isinstance(value, bool):
            raise TypeError(f"at[{index}] must be int or float, not bool")

        # 8. int 또는 float인지 검사
        if not isinstance(value, (int, float)):
            raise TypeError(
                f"at[{index}] must be int or float, not {type(value).__name__}"
            )

        # 9. float로 변환
        #    실수로 옮길 수 없을 만큼 큰 정수는 유한한 좌표가 아니다.
        try:
            number = float(value)
        except OverflowError as exc:
            raise ValueError(f"at[{index}] must be a finite number") from exc

        # 10. math.isfinite()로 유한한 값인지 검사
        if not math.isfinite(number):
            raise ValueError(f"at[{index}] must be a finite number")

        # 11. -0.0과 0.0을 동일하게 표현
        #     abs()는 정상적인 음수 좌표까지 바꾸므로 쓰지 않는다. 반올림도 하지 않는다.
        if number == 0.0:
            number = 0.0

        numbers.append(number)

    # 12. X와 Y만 식별 재료로 선택
    position = numbers[:2]

    # 13. layers가 None이면 그대로 유지
    # 14. None이 아니면 튜플인지 검사
    # 15. 모든 층 이름을 검증
    #     세 단계 모두 validate_layer_names()가 한다. Pad 모델도 같은 함수를 쓴다.
    #     None은 층 정보를 확보하지 못한 경우, ()는 빈 목록을 받은 경우다.
    layers = validate_layer_names(layers)

    if layers is None:
        canonical_layers = None
    else:
        # 16. 중복 제거 및 정렬
        #     층은 집합이다. Python 문자열의 기본 순서로 정렬하고 이름은 바꾸지 않는다.
        canonical_layers = sorted(set(layers))

    # 17. 식별 재료 배열 생성
    #     맨 앞의 표시는 UUID나 순번으로 만든 재료와 겹치지 않게 한다.
    material = [
        "geometry",
        pin,
        position,
        canonical_layers,
    ]

    # 18. json.dumps()로 직렬화
    #     allow_nan=False는 앞의 유한성 검사가 빠졌을 때의 두 번째 보호다.
    # 19. 생성한 문자열 반환
    #     해시는 여기서 하지 않는다. 최종 Pad ID를 만들 때 계산한다.
    return json.dumps(
        material,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PadIdentity:
    """하나의 물리적 패드에 대한 식별 근거."""

    # 네 속성 모두 기본값이 없다. 무엇이 있고 무엇이 없는지 호출하는 쪽이 명시한다.
    identity_basis: PadIdentityBasis
    uuid: str | None
    geometry_key: str | None
    ordinal: int | None

    def __post_init__(self) -> None:
        # dataclass는 자료형 표기를 검사하지 않는다. frozen은 재대입만 막는다.
        # 잘못된 조합은 형식이 멀쩡한 틀린 ID를 만들므로 생성할 때 막는다.
        # assert는 python -O에서 사라지므로 쓰지 않는다.

        # 1. identity_basis 자료형 검사
        if not isinstance(self.identity_basis, str):
            raise TypeError(
                "identity_basis must be str, "
                f"not {type(self.identity_basis).__name__}"
            )

        # 2. 허용된 식별 근거인지 검사
        #    PadIdentityBasis 선언을 재사용
        if self.identity_basis not in _PAD_IDENTITY_BASES:
            raise ValueError(
                f"unsupported identity_basis {self.identity_basis!r}"
            )

        # 3. uuid가 None이 아니면 validate_part() 호출
        #    값은 바꾸지 않는다. 대소문자와 앞뒤 공백을 그대로 둔다.
        if self.uuid is not None:
            validate_part("uuid", self.uuid)

        # 4. geometry_key가 None이 아니면
        #    validate_part() 호출
        #    정해진 JSON 형식인지는 다시 파싱해서 확인하지 않는다.
        if self.geometry_key is not None:
            validate_part("geometry_key", self.geometry_key)

        # 5. ordinal이 None이 아닌 경우 검사 시작
        #    0은 정상 값이다. 참·거짓으로 판단하지 않고 None과 비교한다.
        if self.ordinal is not None:
            # 6. boolean 거부
            #    bool은 int의 하위 클래스이고 True >= 0도 참이다. 먼저 막는다.
            if isinstance(self.ordinal, bool):
                raise TypeError("ordinal must be int, not bool")

            # 7. 정수 자료형 검사
            if not isinstance(self.ordinal, int):
                raise TypeError(
                    f"ordinal must be int, not {type(self.ordinal).__name__}"
                )

            # 8. 음수 거부
            if self.ordinal < 0:
                raise ValueError("ordinal must not be negative")

        has_uuid = self.uuid is not None
        has_key = self.geometry_key is not None
        has_ordinal = self.ordinal is not None

        # 9. source_uuid 조합 검사: 원본 UUID만 가진다.
        if self.identity_basis == "source_uuid":
            if not has_uuid or has_key or has_ordinal:
                raise ValueError(
                    "identity_basis 'source_uuid' requires uuid "
                    "and must not carry geometry_key or ordinal"
                )

        # 10. geometry 조합 검사: Geometry Key만 가진다.
        elif self.identity_basis == "geometry":
            if has_uuid or not has_key or has_ordinal:
                raise ValueError(
                    "identity_basis 'geometry' requires geometry_key "
                    "and must not carry uuid or ordinal"
                )

        # 11. ordinal 조합 검사: Geometry Key와 묶음 안의 순번을 가진다.
        else:
            if has_uuid or not has_key or not has_ordinal:
                raise ValueError(
                    "identity_basis 'ordinal' requires geometry_key and ordinal "
                    "and must not carry uuid"
                )


class DuplicatePadOrderError(ValueError):
    """같은 Footprint의 원본 패드 순서가 중복되었다."""

    def __init__(
        self,
        duplicates: dict[int, tuple[int, ...]],
    ):
        # 1. duplicates의 독립적인 사본 저장
        #    값이 정수 튜플이므로 얕은 복사로 충분하다.
        self.duplicates = dict(duplicates)

        # 2. 중복 order와 입력 인덱스를 포함한
        #    오류 메시지 생성
        #    order 자체가 겹쳤으므로 위치는 입력 목록의 인덱스로 알린다.
        details = "; ".join(
            f"order {order} at input indexes {list(indexes)}"
            for order, indexes in self.duplicates.items()
        )

        # 3. 부모 클래스 초기화
        super().__init__(f"duplicate pad order: {details}")

    def __reduce__(self):
        # 부모에게는 메시지만 넘겼으므로, 기본 복원은 메시지를 duplicates 자리에 넣는다.
        # copy와 pickle이 duplicates로 다시 생성하도록 알려 준다. 생성자가 사본을 만든다.
        return (type(self), (self.duplicates,))


class DuplicatePadUuidError(ValueError):
    """같은 Footprint에서 원본 패드 UUID가 중복되었다."""

    def __init__(
        self,
        duplicates: dict[str, tuple[int, ...]],
    ):
        # 1. duplicates의 독립적인 사본 저장
        self.duplicates = dict(duplicates)

        # 2. 중복 UUID와 원본 order를 포함한
        #    오류 메시지 생성
        details = "; ".join(
            f"uuid {uuid!r} at orders {list(orders)}"
            for uuid, orders in self.duplicates.items()
        )

        # 3. 부모 클래스 초기화
        super().__init__(f"duplicate pad uuid: {details}")

    def __reduce__(self):
        # 부모에게는 메시지만 넘겼으므로, 기본 복원은 메시지를 duplicates 자리에 넣는다.
        # copy와 pickle이 duplicates로 다시 생성하도록 알려 준다. 생성자가 사본을 만든다.
        return (type(self), (self.duplicates,))


class DuplicateGraphPadUuidError(ValueError):
    """외부 그래프의 한 부품에서 중복된 패드 UUID가 발견됐다."""

    # DuplicatePadUuidError와 값의 뜻이 다르므로 그 하위 클래스로 두지 않는다.
    # 외부 그래프의 패드는 order가 없을 수 있어서 위치를 입력 인덱스로 알린다.

    def __init__(
        self,
        duplicates: dict[
            str,
            tuple[tuple[int, int | None], ...],
        ],
    ):
        # 1. 전달받은 사전의 독립적인 사본 생성
        #    UUID → ((입력 인덱스, order 또는 None), ...)
        #    값이 모두 불변 튜플이므로 얕은 복사로 충분하다.
        copied = dict(duplicates)

        # 2. duplicates 속성에 저장
        self.duplicates = copied

        # 3. 중복 UUID 묶음 수 계산
        group_count = len(copied)

        # 4. 실제 UUID를 포함하지 않는 메시지 생성
        #    메시지는 로그에 남는다. UUID는 고객의 설계 자료이므로 수만 알린다.
        #    어느 패드인지는 duplicates의 입력 인덱스로 찾는다.
        message = f"duplicate pad uuid in graph: {group_count} uuid group(s)"

        # 5. ValueError 초기화
        super().__init__(message)

    def __reduce__(self):
        # 6. 예외 클래스와 복원에 필요한 생성 인자 반환
        #    부모에게는 메시지만 넘겼으므로, 기본 복원은 메시지를 duplicates 자리에 넣는다.
        return (type(self), (self.duplicates,))


def _record_position(positions: dict, key, position: int) -> None:
    """key가 나온 위치를 기록한다. 첫 번째는 정수로, 두 번째부터는 목록으로 둔다.

    대부분의 키는 한 번만 나온다. 키마다 목록을 만들면 그 목록이 메모리의 대부분을 차지한다.
    """
    # 위치 0은 거짓으로 읽힌다. 있는지 없는지는 키로 판단한다.
    if key not in positions:
        positions[key] = position
        return

    previous = positions[key]
    if isinstance(previous, list):
        previous.append(position)
    else:
        positions[key] = [previous, position]


def _validate_pad_orders(
    pads: list[dict],
    *,
    require_all_orders: bool,
) -> None:
    """order가 0 이상의 정수이고 서로 다른지 검증한다.

    require_all_orders가 참이면 모든 패드에 order가 있어야 한다.
    거짓이면 order가 없는 패드는 건너뛰고, 있는 값은 같은 규칙으로 검증한다.
    """

    # order별 입력 위치 저장소
    indexes_by_order: dict = {}

    for index, pad in enumerate(pads):
        # order 키 누락 및 None 검사
        # 입력 목록의 위치로 대신하지 않는다. 그러면 ID가 목록 순서에 좌우된다.
        order = pad.get("order")
        if order is None:
            if require_all_orders:
                raise ValueError(f"pads[{index}] order is required")

            # 외부 그래프의 패드다. 순번에 필요한지는 geometry를 묶은 뒤에야 알 수 있다.
            continue

        # bool 거부
        # bool은 int의 하위 클래스이고 True == 1이다. 먼저 막는다.
        if isinstance(order, bool):
            raise TypeError(f"pads[{index}] order must be int, not bool")

        # int 자료형 검사
        if not isinstance(order, int):
            raise TypeError(
                f"pads[{index}] order must be int, not {type(order).__name__}"
            )

        # 음수 거부
        if order < 0:
            raise ValueError(f"pads[{index}] order must not be negative")

        # order별 입력 위치 기록
        # 위치는 order가 있는 패드끼리의 번호가 아니라 입력 목록의 인덱스다.
        _record_position(indexes_by_order, order, index)

    # 중복된 order만 추출
    # 사전은 넣은 순서를 지키므로 항목은 입력에서 처음 나온 순서다.
    duplicates = {
        order: tuple(indexes)
        for order, indexes in indexes_by_order.items()
        if isinstance(indexes, list)
    }

    if duplicates:
        raise DuplicatePadOrderError(duplicates)


def _validate_pad_uuids(
    pads: list[dict],
    *,
    require_all_orders: bool,
) -> None:
    """UUID가 유효한 문자열이고 Footprint 안에서 서로 다른지 검증한다.

    order가 이미 검증된 뒤에 부른다. 어느 예외로 알릴지는 자료가 아니라 경로로 정한다.
    """

    # UUID별 입력 위치 저장소
    indexes_by_uuid: dict = {}

    for index, pad in enumerate(pads):
        # uuid 키 누락 또는 None이면 건너뛰기
        uuid = pad.get("uuid")
        if uuid is None:
            continue

        # validate_part()를 이용해 UUID 검증
        # 빈 UUID를 'UUID 없음'으로 읽지 않는다. PadIdentity에 미루지도 않는다.
        validate_part(f"pads[{index}] uuid", uuid)

        # UUID별 입력 위치 기록
        # 입력 인덱스는 order가 없는 패드에도 있다.
        _record_position(indexes_by_uuid, uuid, index)

    # 중복된 UUID만 추출. 값은 입력 인덱스의 오름차순이다.
    duplicate_indexes = {
        uuid: indexes
        for uuid, indexes in indexes_by_uuid.items()
        if isinstance(indexes, list)
    }

    if not duplicate_indexes:
        return

    if require_all_orders:
        # 원본 경로: 모든 패드에 서로 다른 order가 있다. 위치를 원본 order로 알린다.
        # 각 UUID의 order는 오름차순, 항목은 최소 order의 순서다.
        # 입력 목록의 순서와 무관하게 정해진다.
        duplicates = {
            uuid: tuple(sorted(pads[index]["order"] for index in indexes))
            for uuid, indexes in duplicate_indexes.items()
        }
        duplicates = dict(
            sorted(duplicates.items(), key=lambda item: item[1][0])
        )
        raise DuplicatePadUuidError(duplicates)

    # 외부 그래프 경로: order가 없는 패드가 있을 수 있다. 위치를 입력 인덱스로 알리고
    # order는 있을 때만 곁들인다. 입력 인덱스를 order인 것처럼 섞지 않는다.
    # 항목은 입력에서 처음 나온 순서다. 겹친 패드에 모두 order가 있어도 이 예외를 쓴다.
    raise DuplicateGraphPadUuidError(
        {
            uuid: tuple((index, pads[index].get("order")) for index in indexes)
            for uuid, indexes in duplicate_indexes.items()
        }
    )


def _group_pad_geometries(pads: list[dict]) -> dict:
    """UUID가 없는 패드를 Geometry Key별로 묶는다.

    돌려주는 사전의 값은 입력 인덱스 하나(정수)이거나 둘 이상의 목록이다.
    """

    # Geometry별 그룹 색인
    indexes_by_key: dict = {}

    for index, pad in enumerate(pads):
        # UUID가 있는 패드는 건너뛰기
        # 같은 자리에 있어도 geometry 묶음에 넣지 않고, Key도 계산하지 않는다.
        if pad.get("uuid") is not None:
            continue

        # pin 키 누락 검사
        # KeyError를 그대로 내보내지 않는다.
        if "pin" not in pad:
            raise ValueError(
                f"pads[{index}] pin is required when uuid is missing"
            )

        # at 키 누락 검사
        if "at" not in pad:
            raise ValueError(
                f"pads[{index}] at is required when uuid is missing"
            )

        # layers 가져오기
        # 생략된 경우 None
        layers = pad.get("layers")

        # make_pad_geometry_key() 호출
        # UUID 없는 패드마다 한 번만 계산한다. 값의 검증은 이 함수가 한다.
        # 오류에는 몇 번째 패드인지 덧붙인다. 예외의 종류는 바꾸지 않고
        # 원래 예외는 from으로 보존한다.
        try:
            key = make_pad_geometry_key(
                pin=pad["pin"],
                at=pad["at"],
                layers=layers,
            )
        except TypeError as exc:
            raise TypeError(f"pads[{index}] {exc}") from exc
        except ValueError as exc:
            raise ValueError(f"pads[{index}] {exc}") from exc

        # Geometry Key별 입력 인덱스 기록
        # 첫 번째는 정수
        # 두 번째부터 목록
        _record_position(indexes_by_key, key, index)

    return indexes_by_key


def _classify_pad_identities(
    pads: list[dict],
    *,
    require_all_orders: bool,
) -> list[PadIdentity]:
    """패드 집합에서 각 패드의 식별 근거를 결정한다."""

    # 두 경로가 함께 쓴다. 반환 구조와 식별 규칙은 같고, 입력에 요구하는 조건만 다르다.
    #   require_all_orders=True   원본 PCB에서 만든 패드. 모든 패드에 order가 있어야 한다.
    #   require_all_orders=False  외부 그래프의 패드. 순번을 정하는 데 필요한 패드에만
    #                             order가 있으면 된다.
    # 옵션에는 기본값이 없다. 어느 경로인지는 호출하는 쪽이 매번 밝힌다.

    # 1. 입력 목록 자료형 검사
    if not isinstance(pads, list):
        raise TypeError(f"pads must be list, not {type(pads).__name__}")

    # 2. 빈 목록 처리
    if not pads:
        return []

    # 3. 각 패드의 자료형 검사
    for index, pad in enumerate(pads):
        if not isinstance(pad, dict):
            raise TypeError(
                f"pads[{index}] must be dict, not {type(pad).__name__}"
            )

    # 4. order 검증 함수 호출
    #    require_all_orders 전달
    _validate_pad_orders(pads, require_all_orders=require_all_orders)

    # 5. UUID 검증 함수 호출
    #    require_all_orders 전달
    _validate_pad_uuids(pads, require_all_orders=require_all_orders)

    # 6. UUID 없는 패드의 Geometry Key 계산 및 묶음 생성
    #    목록 전체의 중복 검사가 끝난 뒤에 계산한다. 패드마다 한 번만 계산하고,
    #    order가 필요한지도 여기서 만든 묶음으로 판단한다.
    indexes_by_key = _group_pad_geometries(pads)

    # 7. 결과 저장소 생성
    #    입력과 같은 길이다. 결과는 입력 인덱스의 자리에 넣는다.
    results: list[PadIdentity | None] = [None] * len(pads)

    # 8. UUID가 있는 패드의 PadIdentity 생성
    for index, pad in enumerate(pads):
        uuid = pad.get("uuid")
        if uuid is not None:
            results[index] = PadIdentity(
                identity_basis="source_uuid",
                uuid=uuid,
                geometry_key=None,
                ordinal=None,
            )

    # 9. Geometry Key 묶음 순회
    for key, members in indexes_by_key.items():
        # 10. 유일한 geometry인지 확인
        if not isinstance(members, list):
            # 11. 유일하면 geometry 근거의 PadIdentity 생성
            #     order는 쓰지 않는다. 없어도 된다.
            results[members] = PadIdentity(
                identity_basis="geometry",
                uuid=None,
                geometry_key=key,
                ordinal=None,
            )
            continue

        # 12. 중복이면 각 패드의 order 존재 여부 확인
        #     members는 입력 인덱스의 오름차순이므로 묶음의 첫 누락 위치를 알린다.
        for index in members:
            if pads[index].get("order") is None:
                # 13. 누락된 order가 있으면 위치를 포함한 ValueError 발생
                #     임시 값으로 대신하지 않는다. 그 값이 곧 ID를 정하게 된다.
                #     원본 경로에서는 4단계가 이미 막았으므로 여기에 오지 않는다.
                raise ValueError(
                    f"pads[{index}] order is required for duplicate geometry"
                )

        # 14. 원본 order 기준으로 묶음 정렬
        #     입력 목록이 아니라 묶음의 인덱스만 정렬한다. pads는 건드리지 않는다.
        ranked = sorted(members, key=lambda index: pads[index]["order"])

        # 15. 0부터 ordinal 부여
        for ordinal, index in enumerate(ranked):
            # 16. ordinal 근거의 PadIdentity 생성
            #     묶음의 첫 패드도 순번 근거다. 같은 묶음은 Key 문자열 하나를 함께 쓴다.
            results[index] = PadIdentity(
                identity_basis="ordinal",
                uuid=None,
                geometry_key=key,
                ordinal=ordinal,
            )

    # 17. 모든 패드의 결과가 생성됐는지 확인
    for index, identity in enumerate(results):
        if identity is None:
            # 18. 누락된 결과가 있으면 RuntimeError 발생
            #     이 함수의 오류다. 조용히 걸러 내면 입력과 출력의 위치가 어긋난다.
            raise RuntimeError(f"pads[{index}] was not classified")

    # 19. 입력 순서대로 결과 반환
    return results


def classify_pad_identities(
    pads: list[dict],
) -> list[PadIdentity]:
    """부품 하나의 원본 패드 식별 근거를 결정한다."""

    # 1. 내부 공통 분류 함수 호출
    # 2. require_all_orders=True 전달
    #    원본 PCB에서 만든 패드는 모두 원본에서의 위치(order)를 갖는다.
    identities = _classify_pad_identities(
        pads,
        require_all_orders=True,
    )

    # 3. 결과 그대로 반환
    return identities


def make_pad_id(
    *,
    scope: str,
    footprint_uuid: str,
    identity: PadIdentity,
) -> str:
    """소유 부품과 패드 식별 결과로 최종 Pad ID를 생성한다."""

    # 이 함수는 이미 결정된 식별 재료를 공통 ID 규칙에 넘기기만 한다.
    # Geometry Key를 다시 만들거나 풀지 않고, 분류를 다시 하지 않는다.

    # 1. identity의 정확한 클래스 검사
    #    isinstance가 아니다. 속성만 같은 객체나 하위 클래스는
    #    PadIdentity의 생성 검증을 거쳤다고 볼 수 없다.
    if type(identity) is not PadIdentity:
        # 2. PadIdentity가 아니면 TypeError 발생
        raise TypeError(
            f"identity must be PadIdentity, not {type(identity).__name__}"
        )

    # 3. identity_basis 가져오기
    identity_basis = identity.identity_basis

    # 식별 근거를 재료에 넣는다. 같은 글자가 UUID로 쓰였는지 Geometry Key로
    # 쓰였는지에 따라 다른 패드이기 때문이다. 이름은 오류 메시지에만 쓰인다.

    # 4. source_uuid인 경우
    #    footprint_uuid
    #    identity_basis
    #    uuid
    #    순서로 named_parts 구성
    if identity_basis == "source_uuid":
        named_parts = (
            ("footprint_uuid", footprint_uuid),
            ("identity_basis", identity_basis),
            ("uuid", identity.uuid),
        )

    # 5. geometry인 경우
    #    footprint_uuid
    #    identity_basis
    #    geometry_key
    #    순서로 named_parts 구성
    #    Key는 배열로 풀지 않고 문자열 그대로 넣는다.
    elif identity_basis == "geometry":
        named_parts = (
            ("footprint_uuid", footprint_uuid),
            ("identity_basis", identity_basis),
            ("geometry_key", identity.geometry_key),
        )

    # 6. ordinal인 경우
    #    footprint_uuid
    #    identity_basis
    #    geometry_key
    #    ordinal의 십진 문자열
    #    순서로 named_parts 구성
    #    순번은 부호와 앞자리 0이 없는 십진수다. 0을 채우지 않는다.
    elif identity_basis == "ordinal":
        named_parts = (
            ("footprint_uuid", footprint_uuid),
            ("identity_basis", identity_basis),
            ("geometry_key", identity.geometry_key),
            ("ordinal", str(identity.ordinal)),
        )

    # 7. 정의되지 않은 식별 근거이면
    #    내부 오류 발생
    #    PadIdentity가 막으므로 여기에 오면 이 모듈의 오류다.
    else:
        raise RuntimeError(f"unsupported identity_basis {identity_basis!r}")

    # 8. _make_node_id() 호출
    #    node_type은 "Pad"로 고정
    # 9. 최종 ID 반환
    return _make_node_id(scope, "Pad", named_parts)


def expected_node_id(
    node: DeviceType | Footprint | Net,
) -> str:
    """노드 자체의 식별 재료로 기대 ID를 재계산한다."""

    # 이 함수는 올바른 ID가 무엇인지만 계산한다. node.id는 읽지 않는다.
    # 저장된 ID와 같은지 비교하고 불일치를 알리는 일은 검증 함수의 몫이다.

    # 1. 정확한 노드 클래스 확인
    #    type 문자열이나 isinstance로 분기하지 않는다. 공통 GraphNode도 type="Net"일 수 있고,
    #    하위 클래스는 식별 규칙이 같다고 볼 근거가 없다.
    node_class = type(node)

    # 2. DeviceType인 경우
    #    manufacturer와 mpn 조회
    #    설계 범위는 쓰지 않는다. 부품 종류는 모든 설계가 함께 쓴다.
    if node_class is DeviceType:
        # 3. make_device_type_id() 호출 및 반환
        return make_device_type_id(
            manufacturer=node.manufacturer,
            mpn=node.mpn,
        )

    # 4. Footprint인 경우
    #    scope와 uuid 조회
    if node_class is Footprint:
        # 5. make_footprint_id() 호출 및 반환
        return make_footprint_id(
            scope=node.scope,
            uuid=node.uuid,
        )

    # 6. Net인 경우
    #    scope와 name 조회
    if node_class is Net:
        # 7. make_net_id() 호출 및 반환
        return make_net_id(
            scope=node.scope,
            name=node.name,
        )

    # 8. 지원하지 않는 클래스이면
    #    실제 클래스 이름을 포함한 TypeError 발생
    #    Pad와 Terminal은 소유 부품을 알아야 하므로 노드 하나로는 계산할 수 없다.
    raise TypeError(
        f"node must be DeviceType, Footprint or Net, not {node_class.__name__}"
    )


def expected_terminal_id(
    *,
    terminal: Terminal,
    footprint: Footprint,
) -> str:
    """소유 부품과 논리 단자로 Terminal 기대 ID를 계산한다."""

    # 받은 footprint를 소유자로 가정했을 때의 기대 ID다.
    # 실제 소유 관계가 있는지, 하나뿐인지는 그래프 검증 단계에서 확인한다.
    # terminal.id와 footprint.id는 읽지 않는다. 둘 다 따로 검증할 대상이다.

    # 1. terminal의 정확한 클래스 확인
    terminal_class = type(terminal)

    # 2. Terminal이 아니면
    #    인자 이름과 실제 클래스 이름을 포함한 TypeError
    if terminal_class is not Terminal:
        raise TypeError(
            f"terminal must be Terminal, not {terminal_class.__name__}"
        )

    # 3. footprint의 정확한 클래스 확인
    footprint_class = type(footprint)

    # 4. Footprint가 아니면
    #    인자 이름과 실제 클래스 이름을 포함한 TypeError
    if footprint_class is not Footprint:
        raise TypeError(
            f"footprint must be Footprint, not {footprint_class.__name__}"
        )

    # 5. 두 객체의 scope 비교
    #    make_terminal_id()는 scope를 하나만 받는다. 두 노드가 함께 들어오는 이곳이
    #    불일치를 알 수 있는 첫 지점이다. ID를 계산하기 전에 확인한다.
    scope = footprint.scope

    # 6. scope가 다르면 ValueError 발생
    #    어느 쪽이 맞는지 정할 수 없으므로 한쪽을 골라 계산하지 않는다.
    #    scope 값은 메시지에 넣지 않는다. 호출한 쪽이 두 노드를 이미 갖고 있다.
    if terminal.scope != scope:
        raise ValueError(
            "scope of terminal and footprint must be the same"
        )

    # 7. 기존 make_terminal_id() 호출
    #    scope
    #    footprint_uuid
    #    pin
    #    재료는 소유 부품의 원본 UUID다. 소유 부품의 노드 ID가 아니다.
    terminal_id = make_terminal_id(
        scope=scope,
        footprint_uuid=footprint.uuid,
        pin=terminal.pin,
    )

    # 8. 계산된 기대 ID 반환
    return terminal_id


# 1. frozen, slots, kw_only 설정을 가진
#    데이터클래스 선언
@dataclass(frozen=True, slots=True, kw_only=True)
class ExpectedPadIdentity:
    """패드 집합에서 독립적으로 다시 계산한 식별 결과."""

    # 계산 결과만 담는다. 원본 Pad, 저장된 ID, 일치 여부는 담지 않는다.
    # 저장된 값과의 비교는 검증 계층이 이 결과와 노드를 나란히 놓고 한다.
    # 내부 계산의 결과이므로 따로 검증하지 않는다.

    # 2. 기대 ID 속성 정의
    #    expected_id
    expected_id: str

    # 3. 기대 식별 근거와 재료 정의
    #    identity
    #    분류 함수가 만든 PadIdentity를 복사하지 않고 그대로 가리킨다.
    identity: PadIdentity


def expected_pad_ids(
    *,
    footprint: Footprint,
    pads: list[Pad],
) -> list[ExpectedPadIdentity]:
    """한 부품의 전체 패드에서 기대 ID와 식별 근거를 다시 계산한다."""

    # 받은 footprint를 소유자로, 받은 pads를 그 부품의 패드 전체로 가정한다.
    # 전체를 넘기는 것은 호출하는 쪽의 책임이다. 빠진 패드가 있으면 남은 패드의
    # 근거와 순번이 달라질 수 있다.
    # footprint.id, pad.id, pad.identity_basis는 읽지 않는다. 모두 검증할 대상이다.

    # 1. footprint의 정확한 클래스 확인
    footprint_class = type(footprint)

    # 2. 잘못된 클래스라면 실제 클래스 이름을 포함한
    #    TypeError 발생
    if footprint_class is not Footprint:
        raise TypeError(
            f"footprint must be Footprint, not {footprint_class.__name__}"
        )

    # 3. pads가 목록인지 확인
    #    비어 있는 튜플이나 None을 빈 목록으로 읽지 않는다.
    if not isinstance(pads, list):
        # 4. 목록이 아니라면 TypeError 발생
        raise TypeError(f"pads must be list, not {type(pads).__name__}")

    scope = footprint.scope

    # 5. 전체 패드 목록 순회
    for index, pad in enumerate(pads):
        # 6. 각 원소가 정확히 Pad 클래스인지 확인
        pad_class = type(pad)

        # 7. 잘못된 원소라면 입력 위치와 실제 클래스 이름을
        #    포함한 TypeError 발생
        if pad_class is not Pad:
            raise TypeError(
                f"pads[{index}] must be Pad, not {pad_class.__name__}"
            )

        # 8. 각 패드와 Footprint의 scope 일치 여부 확인
        #    글자 그대로 비교한다. 다듬어서 맞추지 않는다.
        if pad.scope != scope:
            # 9. 다르면 입력 위치를 포함한 ValueError 발생
            #    실제 scope 값은 메시지에 포함하지 않는다.
            raise ValueError(
                f"scope of pads[{index}] and footprint must be the same"
            )

    # 10. 분류용 입력 목록 생성
    # 11. 각 패드에서 uuid, pin, at, layers, order만 추출
    #     원본 값을 변경하지 않는다.
    #     속성을 이름으로 하나씩 읽는다. 저장된 ID와 근거는 분류 함수에 넘어가지 않는다.
    records = [
        {
            "uuid": pad.uuid,
            "pin": pad.pin,
            "at": pad.at,
            "layers": pad.layers,
            "order": pad.order,
        }
        for pad in pads
    ]

    # 12. _classify_pad_identities() 호출
    #     require_all_orders=False
    #     외부 그래프의 패드는 order가 없을 수 있다. 순번에 필요한 패드에만 요구한다.
    #     분류 함수의 예외는 감싸지 않는다. 클래스와 duplicates가 그대로 전달된다.
    # 13. 분류 결과 저장
    #     입력과 같은 길이, 같은 순서다.
    identities = _classify_pad_identities(
        records,
        require_all_orders=False,
    )

    # 14. 최종 결과 목록 생성
    results: list[ExpectedPadIdentity] = []

    # 15. 식별 결과를 입력 순서대로 순회
    for identity in identities:
        # 16. make_pad_id()를 호출하여 기대 ID 계산
        #     재료는 소유 부품의 원본 UUID다. 소유 부품의 노드 ID가 아니다.
        expected_id = make_pad_id(
            scope=scope,
            footprint_uuid=footprint.uuid,
            identity=identity,
        )

        # 17. ExpectedPadIdentity 객체 생성
        expected = ExpectedPadIdentity(
            expected_id=expected_id,
            identity=identity,
        )

        # 18. 결과 목록에 추가
        results.append(expected)

    # 19. 전체 결과 목록 반환
    return results
