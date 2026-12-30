"""BuildSet Knowledge Graph의 노드 모델."""

# 1. 필요한 모듈 가져오기
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    TypeAdapter,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .validation import (
    validate_layer_names,
    validate_pin,
    validate_utf8_text,
)

# 2. 허용하는 노드 유형 정의
#    이번 단계의 다섯 유형만 둔다. 기존 그래프의 Artifact 등은 전체 온톨로지로 넓힐 때 더한다.
#    대소문자까지 정확히 같아야 한다.
NodeType = Literal[
    "DeviceType",
    "Footprint",
    "Pad",
    "Terminal",
    "Net",
]

# 물리적 패드의 식별 근거
#    Pad 모델과 식별자 생성(identity.py)이 같은 선언을 쓴다. 값을 두 곳에 적지 않는다.
PadIdentityBasis = Literal[
    "source_uuid",
    "geometry",
    "ordinal",
]


def _reject_blank(value: str) -> str:
    """빈 문자열과 공백뿐인 문자열을 거부하고, 정상 값은 원본 그대로 돌려준다.

    strip()은 판단에만 쓴다. 잘라낸 값을 저장하지 않는다.
    """
    if not value.strip():
        raise ValueError("must not be empty or whitespace only")
    return value


# 3. 공통 노드 모델 정의
class GraphNode(BaseModel):
    """BuildSet Knowledge Graph의 공통 노드 모델."""

    # 4. ConfigDict를 사용하여 모델 설정 구성
    #    strict: 선언한 자료형과 같은 값만 받는다. 바이트열을 문자열로 바꾸지 않는다.
    #    extra="forbid": 정의하지 않은 속성을 조용히 버리지 않고 거부한다.
    #    frozen: 생성한 뒤에는 속성을 다시 대입할 수 없다.
    #    revalidate_instances="always": 이미 만들어진 노드를 다시 받을 때도 검증한다.
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
    )

    # 5. 노드 식별자 필드 정의
    id: str

    # 6. 노드 유형 필드 정의
    type: NodeType

    # 7. 설계 범위 필드 정의
    scope: str

    # 8. id와 scope에 공통으로 적용하는 field_validator 작성
    #    기본 방식(after)이므로 자료형 검증을 통과한 문자열만 여기로 온다.
    @field_validator("id", "scope")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        # 9. 빈 문자열과 공백뿐인 문자열 검사
        # 10. 유효하지 않다면 ValueError 발생
        # 11. 정상 값은 원본 그대로 반환
        #     하위 모델의 문자열 속성도 같은 규칙을 쓰므로 함수 하나에 둔다.
        return _reject_blank(value)

    # 12. 모든 문자열 속성에 공통으로 적용하는 UTF-8 검사
    #     "*"는 하위 모델에서 추가되는 속성에도 적용된다.
    #     after 방식이므로 자료형 검증이 끝난 값만 온다. 문자열이 아닌 값의 거부는
    #     Pydantic이 이미 했고, 여기서는 TypeError가 나지 않는다.
    #     하위 모델에서 같은 이름의 함수를 정의하면 이 검사가 사라진다.
    @field_validator("*", mode="after")
    @classmethod
    def validate_node_text(cls, value, info: ValidationInfo):
        # 1. 값이 문자열인지 확인
        if isinstance(value, str):
            # 2. 문자열인 경우 validate_utf8_text() 호출
            #    UTF-8로 적을 수 없는 문자열은 JSON으로 저장할 수 없다.
            #    오류 메시지에는 실제 속성 이름을 넣는다.
            return validate_utf8_text(info.field_name, value)

        # 3. 다른 자료형은 그대로 반환
        #    튜플 안의 문자열은 여기서 검사되지 않는다. 그런 속성은 따로 검증한다.
        return value


class Footprint(GraphNode):
    """특정 설계 판본에 배치된 PCB 부품."""

    # 1. 노드 유형을 Footprint로 제한
    #    기본값을 주지 않는다. 유형이 빠진 입력을 호출한 클래스로 대신 채우지 않는다.
    type: Literal["Footprint"]

    # 2. 원본 부품 UUID 정의
    uuid: str

    # 3. 부품 참조번호 정의: 식별자가 아니라 관찰한 값이다.
    ref: str

    # 4. 부품 표시값 정의: 설계자가 적은 그대로 둔다. 비어 있어도 된다.
    value: str

    # 5. 제조사 부품번호 정의: 원본에 없으면 None이다. 빈 문자열로 채우지 않는다.
    mpn: str | None = None

    # 6. 풋프린트 패키지 정의
    package: str

    # 7. 배치 층 정의
    layer: str

    # 8. 배치 좌표와 회전각 정의: 유한한 실수 3개 (x, y, 회전각)
    at: tuple[FiniteFloat, FiniteFloat, FiniteFloat]

    # 9. 미장착 표시 정의: PCB 파일의 표시일 뿐, 실제 장착 여부는 아니다.
    dnp_flag: bool

    # 10. uuid, ref, package, layer 공백 검사
    #     부모의 reject_blank와 이름이 같으면 부모의 id, scope 검사가 사라진다.
    #     그래서 이름을 달리하고 규칙만 함께 쓴다.
    @field_validator("uuid", "ref", "package", "layer")
    @classmethod
    def reject_blank_footprint_text(cls, value: str) -> str:
        # 11. 정상 문자열 원형 보존
        return _reject_blank(value)


class Pad(GraphNode):
    """PCB 원문에 기록된 물리적 패드."""

    # 1. 노드 유형을 Pad로 제한
    type: Literal["Pad"]

    # 2. 원본 패드 UUID 정의: 원본에 없으면 None이다.
    uuid: str | None = None

    # 3. 식별 근거 유형 정의: ID를 무엇으로 만들었는가
    identity_basis: PadIdentityBasis

    # 4. 핀 번호 정의: 번호 없는 패드는 빈 문자열이다.
    pin: str

    # 5. 핀 기능 정의
    role: str | None = None

    # 6. 좌표와 회전각 정의: 유한한 실수 2개 (x, y) 또는 3개 (x, y, 회전각)
    at: tuple[FiniteFloat, FiniteFloat] | tuple[FiniteFloat, FiniteFloat, FiniteFloat]

    # 7. 원본 패드 순서 정의: 0부터 센다.
    order: int | None = Field(default=None, ge=0)

    # 8. 패드 종류 정의
    pad_type: str | None = None

    # 9. 패드 층 목록 정의
    layers: tuple[str, ...] | None = None

    # 핀 번호와 층 이름의 유효성 규칙은 Geometry Key와 같은 함수를 쓴다.
    # UUID가 있는 패드는 Geometry Key를 거치지 않으므로 모델이 직접 막아야 한다.
    # 모델은 원본을 그대로 담는다. 층의 정렬과 중복 제거는 Geometry Key만 한다.
    @field_validator("pin", mode="after")
    @classmethod
    def validate_pad_pin(cls, value: str) -> str:
        # validate_pin() 호출: 빈 핀은 허용하고 공백뿐인 핀은 거부한다.
        return validate_pin(value)

    @field_validator("layers", mode="after")
    @classmethod
    def validate_pad_layers(
        cls,
        value: tuple[str, ...] | None,
    ) -> tuple[str, ...] | None:
        # validate_layer_names() 호출: 튜플 안의 층 이름을 하나씩 검증한다.
        return validate_layer_names(value)

    # 10. model_validator 작성
    #     속성 하나하나의 검증이 모두 끝난 뒤에 실행된다.
    #     원본에 유효한 UUID가 있으면 그것이 식별 근거여야 한다.
    @model_validator(mode="after")
    def validate_identity(self):
        # 11. source_uuid인데 UUID가 없거나 공백인지 확인
        if self.identity_basis == "source_uuid":
            if self.uuid is None or not self.uuid.strip():
                raise ValueError("identity_basis 'source_uuid' requires a non-blank uuid")

        # 12. geometry인데 UUID가 존재하는지 확인
        if self.identity_basis == "geometry" and self.uuid is not None:
            raise ValueError("identity_basis 'geometry' must not carry a uuid")

        # 13. ordinal인데 UUID가 존재하는지 확인
        if self.identity_basis == "ordinal" and self.uuid is not None:
            raise ValueError("identity_basis 'ordinal' must not carry a uuid")

        # 14. ordinal인데 order가 없는지 확인
        #     is None으로 본다. not self.order로 쓰면 정상인 order=0까지 거부한다.
        if self.identity_basis == "ordinal" and self.order is None:
            raise ValueError("identity_basis 'ordinal' requires an order")

        # 15. 정상 모델 반환
        return self


class Terminal(GraphNode):
    """물리적 패드의 연결 기록에서 계산한 논리적 단자."""

    # 1. 노드 유형을 Terminal로 제한
    type: Literal["Terminal"]

    # 2. 논리적 핀 번호 정의
    #    Pad와 달리 비어 있을 수 없다. 번호가 없으면 어느 단자인지 말할 수 없다.
    pin: str

    # 3. 단자 상태 정의
    #    ok: 하나의 유효한 신호로 확인됨
    #    conflict: 패드의 연결 기록이 서로 모순됨
    #    unconnected: 유효한 연결 신호가 없음
    status: Literal["ok", "conflict", "unconnected"]

    # 4. 판정 규칙과 버전 정의: 이 상태를 어느 규칙으로 판정했는가
    rule: str

    # 패드 수와 신호 이름은 속성으로 두지 않는다. 관계에서 얻는다.

    # 5. pin과 rule의 공백 검사
    #    부모의 reject_blank와 이름이 겹치면 id, scope 검사가 사라진다.
    @field_validator("pin", "rule")
    @classmethod
    def reject_blank_terminal_text(cls, value: str) -> str:
        # 6. 공통 _reject_blank() 호출
        # 7. 원본 문자열 반환
        return _reject_blank(value)


class Net(GraphNode):
    """특정 설계 범위에서 관찰된 전기적 신호."""

    # 1. 노드 유형을 Net으로 제한
    type: Literal["Net"]

    # 2. 신호 이름 정의
    #    원본 그대로 둔다. 대소문자를 바꾸거나 앞뒤 공백을 잘라내지 않는다.
    #    전원인지 아닌지는 여기서 판정하지 않는다.
    name: str

    # 3. 신호 이름의 공백 검사
    @field_validator("name")
    @classmethod
    def reject_blank_net_name(cls, value: str) -> str:
        # 4. 공통 _reject_blank() 호출
        # 5. 원본 문자열 반환
        return _reject_blank(value)


class DeviceType(GraphNode):
    """여러 설계에서 공유할 수 있는 제조사 부품 종류."""

    # 1. 노드 유형을 DeviceType으로 제한
    type: Literal["DeviceType"]

    # 2. 설계 범위를 catalog로 제한
    #    부품 지식은 특정 설계에 속하지 않는다. 값이 하나뿐이어도 기본값은 주지 않는다.
    scope: Literal["catalog"]

    # 3. 제조사 이름 정의
    manufacturer: str

    # 4. 제조사 부품번호 정의
    mpn: str

    # 5. 부품 계열 이름 정의: 모르면 None이다.
    device: str | None = None

    # 6. 패키지 이름 정의: 모르면 None이다.
    package: str | None = None

    # 7. 필수 문자열 검증 함수 작성
    #    manufacturer, mpn
    #    부모의 reject_blank와 이름이 겹치면 id 검사가 사라진다.
    @field_validator("manufacturer", "mpn")
    @classmethod
    def reject_blank_device_text(cls, value: str) -> str:
        # 8. 공통 _reject_blank() 호출
        # 9. 원본 문자열 반환
        return _reject_blank(value)

    # 10. 선택 문자열 검증 함수 작성
    #     device, package
    @field_validator("device", "package")
    @classmethod
    def reject_blank_optional_device_text(cls, value: str | None) -> str | None:
        # 11. None인 경우 그대로 반환
        #     is None으로 본다. not value로 쓰면 빈 문자열까지 통과시킨다.
        if value is None:
            return value

        # 12. 문자열인 경우 _reject_blank() 호출
        # 13. 원본 문자열 반환
        return _reject_blank(value)


# 1. 다섯 가지 하위 노드 모델을 포함하는 유니온 정의
#    GraphNode 자체는 넣지 않는다. 공통 속성만으로 된 노드는 그래프에 없다.
# 2. Annotated로 유니온에 검증 정보 추가
# 3. Field의 discriminator를 type으로 지정
#    type의 값을 보고 그 유형의 모델 하나로만 검증한다.
# 4. 완성된 자료형을 Node라는 이름으로 선언
#    노드 모델을 추가하면 NodeType, 여기, 아래 대응표에 함께 추가한다.
Node = Annotated[
    DeviceType | Footprint | Pad | Terminal | Net,
    Field(discriminator="type"),
]

# 모델 클래스와 NodeType의 대응표
#    NODE_TYPE_BY_CLASS
#    오류 보고에 쓰는 유형 이름은 여기서만 정한다.
#    객체의 type 값은 검증 전이라 믿을 수 없고, 클래스 이름은 유형 이름과
#    같다는 보장이 없다. 각 값은 그 클래스의 type 필드가 선언한 값과 같아야 한다.
#    test_batch_registration.py의 H7이 확인한다.
#    등록(builder)과 진단(diagnostics)이 함께 쓰므로 모델 옆에 둔다.
# 읽기 전용 대응표 구성
#    실행 중에 항목을 바꾸거나 지우거나 더할 수 없다.
NODE_TYPE_BY_CLASS: MappingProxyType[type, NodeType] = MappingProxyType(
    {
        DeviceType: "DeviceType",
        Footprint: "Footprint",
        Pad: "Pad",
        Terminal: "Terminal",
        Net: "Net",
    }
)

# 5. Node의 리스트를 검증하는 TypeAdapter 생성
# 6. ConfigDict로 목록 수준의 엄격한 검증 설정
#    Python 입력에서 튜플 같은 다른 자료형을 리스트로 바꿔 받지 않는다.
# 7. NODE_LIST_ADAPTER라는 모듈 전역 변수에 저장
#    자료형의 정의에서 만든 검증기와 직렬화기만 들어 있다.
#    입력 설계 자료나 검증 결과는 여기에 저장하지 않는다.
NODE_LIST_ADAPTER = TypeAdapter(
    list[Node],
    config=ConfigDict(strict=True),
)
