"""BuildSet Knowledge Graph 생성 및 노드 등록."""

from collections.abc import Iterator

# 1. dataclass 가져오기
from dataclasses import InitVar, dataclass

# 1. MappingProxyType 가져오기
from types import MappingProxyType

from pydantic import ValidationError

# 오류 종류와 오류 위치의 선언은 diagnostics에 있다.
#    builder가 diagnostics를 가져온다. 반대 방향으로는 가져오지 않는다.
from .diagnostics import (
    ErrorLocation,
    ModelValidationIssue,
    NodeConflictIssue,
    NodeDiagnosticReport,
    NodeIdMismatchIssue,
    NodeIssue,
    NodeIssueCounts,
    NodeIssueKind,
    UnsupportedNodeIssue,
    _validate_nonnegative_int,
)

# 1. ontology에서 필요한 노드 모델과 Node 가져오기
#    기대 ID 계산은 identity의 함수 하나만 쓴다.
from .identity import expected_node_id
from .integrity_inputs import _checks_for_nodes
from .terminal_integrity import terminal_is_consistent
from .terminal_rule import Edge
from .ontology import (
    NODE_TYPE_BY_CLASS,
    DeviceType,
    Footprint,
    Net,
    Node,
    NodeType,
)

# 조회 ID는 식별 재료와 같은 규칙으로 검증한다. 새 규칙을 만들지 않는다.
from .validation import validate_part

# 2. 모델 클래스와 NodeType의 대응표
#    _NODE_TYPE_BY_CLASS
#    선언은 ontology의 NODE_TYPE_BY_CLASS로 옮겼다. 진단 모듈도 같은 대응표를 쓴다.
#    기존 이름은 같은 객체를 가리키는 별칭으로 남긴다. 사본을 만들지 않는다.
# 3. 읽기 전용 대응표
#    실행 중에 항목을 바꾸거나 지우거나 더할 수 없다.
_NODE_TYPE_BY_CLASS = NODE_TYPE_BY_CLASS

# 4. 대응표의 키를 이용해
#    _ALLOWED_NODE_CLASSES 생성
#    등록 가능한 정확한 모델 클래스 집합이다. 대응표와 어긋날 수 없다.
#    Node 유니온의 구성 모델과 같아야 한다. test_graph_builder.py의 H1이 확인한다.
#    실행 중에 허용 범위가 바뀌지 않도록 변경할 수 없는 집합으로 둔다.
_ALLOWED_NODE_CLASSES = frozenset(_NODE_TYPE_BY_CLASS)

# 유형별 조회가 받는 노드 유형
#    _SUPPORTED_NODE_TYPES
#    대응표의 값으로 한 번만 만든다. 다섯 문자열을 여기에 다시 적지 않는다.
_SUPPORTED_NODE_TYPES = frozenset(_NODE_TYPE_BY_CLASS.values())

# 노드 하나만으로 기대 ID를 계산할 수 있는 클래스
#    expected_node_id()가 받는 세 유형이다.
#    Terminal은 소유 부품을, Pad는 같은 부품의 패드 전체를 알아야 계산할 수 있다.
#    그 둘의 ID는 관계가 갖춰진 뒤 전체 무결성 검사에서 확인한다.
_INDEPENDENT_NODE_CLASSES = frozenset(
    {
        DeviceType,
        Footprint,
        Net,
    }
)


# 일괄 등록이 실패한 이유의 종류
#    선언은 diagnostics의 NodeIssueKind로 옮겼다. 등록 오류와 진단 기록이 같은
#    네 값을 쓴다. 기존 이름은 같은 객체를 가리키는 별칭으로 남긴다.
#    타입 힌트다. 실행 중에 값을 검사하지는 않는다.
BatchErrorKind = NodeIssueKind

# Pydantic의 오류 위치 한 건: ErrorLocation
#    선언은 diagnostics로 옮겼다. 위에서 가져온 이름을 그대로 쓴다.


class UnsupportedNodeError(TypeError):
    """Builder가 지원하지 않는 노드 클래스가 전달됐다."""

    # 1. TypeError의 기존 생성 및 메시지 처리 사용
    #    기존 호출자의 except TypeError는 그대로 받는다.
    #    이 클래스로 받으면 구현 결함에서 난 다른 TypeError와 섞이지 않는다.


class NodeIdConflictError(ValueError):
    """같은 ID로 다른 노드가 등록되려고 했다."""

    # 모델 검증 오류와 ID 불일치도 ValueError다. 이 클래스로 받아야 구분된다.
    # 두 노드의 유형과 달라진 속성의 이름만 보관한다. 노드 객체, ID, scope,
    # 달라진 값은 보관하지 않는다. 메시지에도 넣지 않는다.
    #
    # 내부 등록 함수가 이미 확인한 정보를 넘겨받는다. 여기서 다시 검증하지 않는다.
    # 기존과 신규의 자리가 바뀌면 안 되므로 키워드로만 받는다.

    def __init__(
        self,
        *,
        existing_type: NodeType,
        incoming_type: NodeType,
        changed_fields: tuple[str, ...],
    ) -> None:
        # 1. 기존 충돌 메시지를 사용해 부모 예외 초기화
        super().__init__("node ID already exists with different content")

        # 2. existing_type 보관
        self.existing_type = existing_type

        # 3. incoming_type 보관
        self.incoming_type = incoming_type

        # 4. changed_fields 보관
        #    유형이 다른 충돌에서는 비교한 속성이 없으므로 빈 튜플이다.
        self.changed_fields = changed_fields

    # 5. __reduce__ 정의
    #    기본 복원은 생성자에 메시지를 위치 인자로 넘긴다. 이 생성자는 키워드만
    #    받으므로 그대로 두면 복사와 pickle 복원에서 TypeError가 난다.
    def __reduce__(self):
        # 6. 모듈 수준 복원 함수 지정
        # 7. 복원 함수에 전달할 세 인자를 튜플로 구성
        # 8. 복원 함수와 인자 튜플 반환
        return (
            _restore_node_id_conflict_error,
            (
                self.existing_type,
                self.incoming_type,
                self.changed_fields,
            ),
        )


def _restore_node_id_conflict_error(
    existing_type: NodeType,
    incoming_type: NodeType,
    changed_fields: tuple[str, ...],
) -> NodeIdConflictError:
    """복사와 pickle이 NodeIdConflictError를 다시 만들 때 쓴다."""

    # pickle이 이름으로 찾을 수 있도록 모듈 수준에 둔다.

    # 1. 세 값을 키워드 인자로 전달
    # 2. 복원한 NodeIdConflictError 반환
    return NodeIdConflictError(
        existing_type=existing_type,
        incoming_type=incoming_type,
        changed_fields=changed_fields,
    )


class NodeIdMismatchError(ValueError):
    """저장된 노드 ID와 식별 규칙으로 계산한 ID가 다르다."""

    def __init__(
        self,
        node_type: str,
        actual_id: str,
        expected_id: str,
    ):
        # 노드 자체와 식별 재료(scope, 이름, 부품 번호)는 보관하지 않는다.

        # 1. node_type 저장
        self.node_type = node_type

        # 2. actual_id 저장
        #    입력에 저장되어 있던 ID
        self.actual_id = actual_id

        # 3. expected_id 저장
        #    내용에서 다시 계산한 ID
        self.expected_id = expected_id

        # 4. 유형 이름만 포함하는 메시지 생성
        #    두 ID는 속성으로만 전달한다.
        message = f"node ID mismatch for {node_type}"

        # 5. ValueError 초기화
        super().__init__(message)

    def __reduce__(self):
        # 기본 복원은 args(메시지 하나)로 생성자를 호출해서 실패한다.
        # 6. 예외 클래스 반환
        # 7. 복원에 필요한 세 생성 인자를
        #    올바른 순서의 튜플로 반환
        return (
            type(self),
            (self.node_type, self.actual_id, self.expected_id),
        )


class NodeNotFoundError(LookupError):
    """요청한 ID의 노드가 스냅숏에 없다."""

    # KeyError가 아니다. 내부 사전에서 난 KeyError와 섞이지 않는다.
    # 노드 ID도, 입력도 보관하지 않는다. 사용자 정의 속성이 없다.

    # 1. 생성자 정의
    #    별도의 인자를 받지 않는다.
    def __init__(self) -> None:
        # 2. 부모 예외 초기화
        #    메시지: node not found
        super().__init__("node not found")

    # 3. 복사와 pickle 복원에 필요한 처리
    #    기본 복원은 생성자에 메시지를 다시 넘긴다. 이 생성자는 인자를 받지
    #    않으므로 그대로 두면 복원할 때 TypeError가 난다.
    def __reduce__(self):
        return (type(self), ())


class BatchRegistrationError(ValueError):
    """일괄 등록 중 발견된 입력 오류의 위치와 종류."""

    def __init__(
        self,
        index: int,
        node_type: NodeType | None,
        kind: BatchErrorKind,
        locations: tuple[ErrorLocation, ...],
    ):
        # 내부에서 준비한 진단 값만 받는다. 자료형과 조합을 다시 검사하지 않는다.
        # 실패한 노드와 원래 예외는 보관하지 않는다. 모두 단순한 값이다.

        # 1. 입력 위치 저장
        #    입력 목록에서 0부터 센 위치
        self.index = index

        # 2. 노드 유형 저장
        #    지원하지 않는 입력이면 유형을 알 수 없으므로 None이다.
        self.node_type = node_type

        # 3. 오류 종류 저장
        self.kind = kind

        # 4. 오류 위치 목록 저장
        #    받은 모양 그대로 둔다. ()는 기록 없음, ((),)는 모델 전체 오류 한 건이다.
        self.locations = locations

        # 5. 입력 위치와 오류 종류만 사용하는
        #    메시지 생성
        message = f"batch registration failed at nodes[{index}] ({kind})"

        # 6. ValueError 초기화
        super().__init__(message)

    def __reduce__(self):
        # 7. 복원할 클래스 지정
        error_class = type(self)

        # 8. 네 생성 인자를 순서대로 구성
        arguments = (
            self.index,
            self.node_type,
            self.kind,
            self.locations,
        )

        # 9. 복원 정보 반환
        return (error_class, arguments)


# 2. frozen=True 설정
# 3. slots=True 설정
# 4. kw_only=True 설정
@dataclass(frozen=True, slots=True, kw_only=True)
class RegistrationSummary:
    """한 번의 일괄 노드 등록에 대한 성공 집계."""

    # 5. 신규 등록 수
    #    created
    created: int

    # 6. 기존 노드 수
    #    existing
    #    등록 전부터 Builder에 있던 노드와 내용이 같았던 입력
    existing: int

    # 7. 묶음 내부 반복 수
    #    repeated_in_batch
    #    같은 ID가 이 묶음에서 두 번째 이후로 등장한 횟수
    repeated_in_batch: int

    def __post_init__(self) -> None:
        # 8. 세 속성의 이름과 값 순회
        for name in ("created", "existing", "repeated_in_batch"):
            value = getattr(self, name)

            # 9. 정확한 int 자료형인지 검사
            #    bool도 거부한다.
            #    변환하지 않는다. "1"을 1로, True를 1로 읽지 않는다.
            if type(value) is not int:
                # 10. 정수가 아니라면 TypeError 발생
                raise TypeError(
                    f"{name} must be int, not {type(value).__name__}"
                )

            # 11. 음수인지 검사
            if value < 0:
                # 12. 음수이면 ValueError 발생
                #     0으로 고쳐 쓰지 않는다.
                raise ValueError(f"{name} must be non-negative")

        # 13. 묶음 내부 반복이 존재하는지 확인
        # 14. 신규와 기존이 모두 0인데 반복이 있으면
        #     ValueError 발생
        #     반복은 같은 ID의 첫 등장이 있어야 생긴다. 그 첫 등장은 신규나 기존이다.
        #     반복 횟수의 상한은 없다. 노드 하나가 백만 번 반복될 수 있다.
        if (
            self.repeated_in_batch > 0
            and self.created == 0
            and self.existing == 0
        ):
            raise ValueError(
                "repeated_in_batch requires at least one distinct node"
            )

    @property
    def received(self) -> int:
        # 15. 세 속성의 합 반환
        #     저장하지 않고 계산한다. 합과 다른 값을 가질 수 없다.
        return self.created + self.existing + self.repeated_in_batch


def _validate_node_for_registration(
    node: Node,
) -> Node:
    """등록할 노드를 재검증하고 독립적으로 확인할 수 있는 ID를 검사한다."""

    # Builder의 저장소를 읽지 않는다. 같은 입력의 결과는 Builder에 무엇이
    # 들어 있든 같다. add_node()와 이후의 add_nodes()가 함께 쓴다.

    # 1. 실제 클래스 가져오기
    #    isinstance()를 쓰면 하위 클래스가 통과한다.
    node_class = type(node)

    # 2. _ALLOWED_NODE_CLASSES 포함 여부 확인
    #    가장 먼저 한다. 임의 객체의 메서드나 속성을 건드리지 않는다.
    if node_class not in _ALLOWED_NODE_CLASSES:
        # 3. 지원하지 않는 클래스라면 UnsupportedNodeError(TypeError) 발생
        #    입력의 내용은 메시지에 넣지 않는다. 클래스 이름만 알린다.
        raise UnsupportedNodeError(
            "node must be a supported node model, "
            f"not {node_class.__name__}"
        )

    # 4. 실제 모델 클래스의 model_validate() 호출
    #    모델 인스턴스 자체를 전달한다.
    #    revalidate_instances="always" 설정에 따라 모든 속성을 다시 검증한다.
    #    model_copy(update=...)로 검증을 건너뛴 값이 여기서 걸린다.
    #    ValidationError는 감싸지 않는다. 오류 위치와 종류가 그대로 전달된다.
    # 5. 재검증된 모델을 별도 변수에 저장
    #    받은 객체와 내용이 같은 새 객체다. 이후에는 이 객체만 쓴다.
    validated = node_class.model_validate(node)

    # 6. _INDEPENDENT_NODE_CLASSES에
    #    포함되는지 확인
    if node_class in _INDEPENDENT_NODE_CLASSES:
        # 7. 포함된다면 expected_node_id() 호출
        #    반드시 재검증된 객체를 전달한다.
        expected_id = expected_node_id(validated)

        # 8. 저장된 ID와 기대 ID 비교
        #    형식이 맞는 ID도 믿지 않는다. 글자 그대로 비교한다.
        actual_id = validated.id
        if actual_id != expected_id:
            # 9. 다르면 NodeIdMismatchError 발생
            #    node_type
            #    actual_id
            #    expected_id
            #    유형 이름은 클래스 이름이 아니라 대응표에서 읽는다.
            raise NodeIdMismatchError(
                _NODE_TYPE_BY_CLASS[node_class],
                actual_id,
                expected_id,
            )

    # 10. 재검증된 모델 반환
    return validated


def _changed_node_fields(
    existing: Node,
    incoming: Node,
) -> tuple[str, ...]:
    """같은 클래스와 ID를 가진 두 노드의 변경 속성 이름을 반환한다."""

    # 등록 검증을 통과한 두 노드를 받는다. 재검증도, ID 계산도 하지 않는다.
    # 이름만 돌려준다. 달라진 값은 돌려주지 않는다. 입력을 바꾸지 않는다.

    # 1. existing의 정확한 클래스 확인
    existing_class = type(existing)

    # 2. incoming의 정확한 클래스 확인
    incoming_class = type(incoming)

    # 3. 클래스가 다르면 TypeError 발생
    #    유형이 다른 충돌은 호출하는 쪽이 따로 처리한다. 여기까지 오면 안 된다.
    if existing_class is not incoming_class:
        raise TypeError("nodes must have the same class")

    # 4. 두 노드의 ID 비교
    if existing.id != incoming.id:
        # 5. ID가 다르면 ValueError 발생
        #    ID가 다르면 충돌이 아니다. 받은 ID는 메시지에 넣지 않는다.
        raise ValueError("nodes must have the same ID")

    # 6. 모델 클래스의 model_fields 확인
    #    부모에게서 물려받은 id, type, scope도 들어 있다. 어느 것도 빼지 않는다.
    #    계산 속성은 들어 있지 않고, 직렬화에서 제외한 속성은 들어 있다.
    fields = existing_class.model_fields

    # 7. 선언 순서대로 속성 이름 순회
    # 8. getattr()로 기존 노드의 속성 값 읽기
    # 9. getattr()로 신규 노드의 속성 값 읽기
    # 10. 값이 다른 속성의 이름만 선택
    # 11. 선택한 속성 이름을 튜플로 반환
    return tuple(
        name
        for name in fields
        if getattr(existing, name) != getattr(incoming, name)
    )


def _is_new_node(
    *,
    existing: Node | None,
    candidate: Node,
) -> bool:
    """동일 ID의 기존 노드와 등록 후보를 비교한다."""

    # 같은 ID로 조회한 두 노드를 판단한다. 재검증, ID 계산, 저장소 조회와
    # 변경, 복사는 하지 않는다. add_node()와 add_nodes()가 함께 쓴다.
    # 두 인자의 자리가 바뀌면 안 되므로 키워드로만 받는다.
    #
    # "내용이 같다"의 기준은 _changed_node_fields() 하나다. 모델의 ==를 함께
    # 쓰지 않는다. 기준이 둘이면 "다른데 달라진 속성이 없다"는 상태가 생긴다.

    # 1. existing이 None인지 확인
    #    참·거짓이 아니라 None인지로 판단한다.
    if existing is None:
        # 2. None이면 True 반환
        return True

    # 3. 기존 노드의 정확한 클래스 확인
    existing_class = type(existing)

    # 4. 신규 노드의 정확한 클래스 확인
    candidate_class = type(candidate)

    # 5. 두 클래스가 다른지 확인
    if existing_class is not candidate_class:
        # 6. 다르면 기존 유형 이름 조회
        # 7. 신규 유형 이름 조회
        #    대응표에서 얻는다. node.type이나 클래스 이름을 쓰지 않는다.
        # 8. changed_fields=()로 NodeIdConflictError 발생
        #    유형이 다르면 속성을 비교하지 않는다. 공통 속성이 거의 없다.
        raise NodeIdConflictError(
            existing_type=_NODE_TYPE_BY_CLASS[existing_class],
            incoming_type=_NODE_TYPE_BY_CLASS[candidate_class],
            changed_fields=(),
        )

    # 9. 같은 클래스이면 _changed_node_fields() 호출
    # 10. 반환된 변경 속성 이름 튜플 확인
    changed_fields = _changed_node_fields(existing, candidate)

    # 11. 변경된 속성이 없으면 False 반환
    #     클래스와 내용이 모두 같다. 이미 등록된 노드다.
    if not changed_fields:
        return False

    # 12. 기존 유형 이름 조회
    # 13. 신규 유형 이름 조회
    # 14. 변경된 속성 이름과 함께 NodeIdConflictError 발생
    #     ID, 설계 이름, 부품 번호, 신호 이름, 달라진 값은 넘기지 않는다.
    raise NodeIdConflictError(
        existing_type=_NODE_TYPE_BY_CLASS[existing_class],
        incoming_type=_NODE_TYPE_BY_CLASS[candidate_class],
        changed_fields=changed_fields,
    )


def _error_locations(error: ValidationError) -> tuple[ErrorLocation, ...]:
    """모델 검증 오류에서 오류 위치만 꺼낸다."""

    # 입력 값, 검증 문맥, 문서 주소는 만들지 않는다. 위치(loc)만 쓴다.
    # 순서와 건수는 모델 검증이 알려 준 그대로다. 정렬하거나 줄이지 않는다.
    details = error.errors(
        include_input=False,
        include_context=False,
        include_url=False,
    )

    return tuple(tuple(detail["loc"]) for detail in details)


# except는 하위 클래스도 잡으므로 분류할 때 정확한 클래스를 다시 확인한다.
_NODE_ERROR_KINDS: MappingProxyType[type[Exception], NodeIssueKind] = MappingProxyType({
    UnsupportedNodeError: "unsupported_node",
    ValidationError: "model_validation",
    NodeIdMismatchError: "id_mismatch",
    NodeIdConflictError: "id_conflict",
})
_REGISTRATION_ERRORS = tuple(_NODE_ERROR_KINDS)


def _batch_snapshot(nodes: list[Node]) -> tuple[Node, ...]:
    """호출 시점의 순서와 길이를 고정한다. 노드는 처리할 때 재검증한다."""
    if type(nodes) is not list:
        raise TypeError(f"nodes must be list, not {type(nodes).__name__}")
    return tuple(nodes)


def _stage_node(
    candidate: Node,
    registered: dict[str, Node],
    pending: dict[str, Node],
    seen: set[str],
) -> bool:
    """검증된 후보를 첫 기준 노드와 비교하고, 통과한 ID만 임시로 기억한다."""
    node_id = candidate.id
    existing = pending.get(node_id)
    if existing is None:
        existing = registered.get(node_id)
    is_new = _is_new_node(existing=existing, candidate=candidate)
    if is_new:
        pending[node_id] = candidate
    seen.add(node_id)
    return is_new


def _make_node_issue(
    index: int,
    node: Node,
    error: Exception,
    first_indexes: dict[str, int],
) -> NodeIssue:
    """상한 안의 입력 오류만 기록한다. 예외와 노드 객체는 남기지 않는다."""
    if type(error) is UnsupportedNodeError:
        return UnsupportedNodeIssue(index=index)

    # 모델 검증 실패 시에도 입력의 type 속성을 신뢰하지 않는다.
    node_type = _NODE_TYPE_BY_CLASS[type(node)]
    if type(error) is ValidationError:
        return ModelValidationIssue(
            index=index, node_type=node_type, locations=_error_locations(error),
        )
    if type(error) is NodeIdMismatchError:
        return NodeIdMismatchIssue(index=index, node_type=node_type)
    if type(error) is NodeIdConflictError:
        # 충돌 시 node는 이미 재검증된 후보이다. 0도 유효한 기준 위치다.
        first = first_indexes.get(node.id)
        return NodeConflictIssue(
            index=index,
            node_type=node_type,
            existing_type=error.existing_type,
            changed_fields=error.changed_fields,
            origin="builder" if first is None else "batch",
            first_index=first,
        )
    raise RuntimeError("unclassified node registration error")


class _NodeSnapshot:
    """특정 시점의 등록 노드를 보관하는 내부 읽기 전용 스냅숏."""

    # 보관과 조회만 한다. 전체 무결성 검사를 거친 그래프가 아니다.
    # 그래서 이름이 밑줄로 시작하는 내부 자료형이다.

    def __init__(
        self,
        nodes: dict[str, Node],
    ) -> None:
        # 1. 전달받은 노드 사전의 얕은 사본 생성
        #    복사는 여기서 한 번만 한다. 등록 순서가 그대로 유지된다.
        #    노드 객체는 복사하지 않는다. 재검증도, ID 계산도 하지 않는다.
        copied = dict(nodes)

        # 2. 사본을 MappingProxyType으로 감싸기
        #    항목을 더하거나 지우거나 바꿀 수 없다.
        # 3. 내부 저장소에 보관
        #    원본 사전은 붙들지 않는다. Builder가 나중에 바뀌어도 그대로다.
        self._nodes = MappingProxyType(copied)

    def __len__(self) -> int:
        # 1. 내부 저장소의 길이 반환
        return len(self._nodes)

    def find_node(self, node_id: str) -> Node | None:
        """ID로 노드를 찾는다. 없으면 None이다."""

        # 1. 기존 validate_part()를 이용해 node_id 검증
        #    사전에 넣어 보기 전에 한다. 자료형이 틀리면 TypeError,
        #    비어 있거나 UTF-8로 옮길 수 없으면 ValueError다.
        #    64자 16진수인지는 검사하지 않는다.
        node_id = validate_part("node_id", node_id)

        # 2. 검증된 원본 문자열로 내부 저장소 조회
        #    공백을 잘라내거나 대소문자를 바꾸지 않는다.
        # 3. 노드 또는 None 반환
        #    저장된 객체 그대로다. 새로 만들지 않는다.
        return self._nodes.get(node_id)

    def get_node(self, node_id: str) -> Node:
        """ID로 노드를 가져온다. 없으면 NodeNotFoundError다."""

        # 1. find_node() 호출
        node = self.find_node(node_id)

        # 2. 결과가 None인지 확인
        #    참·거짓이 아니라 None인지로 판단한다.
        if node is None:
            # 3. None이면 NodeNotFoundError 발생
            #    except 블록 밖에서 발생시킨다. 내부 예외가 딸려 나가지 않는다.
            raise NodeNotFoundError()

        # 4. 찾은 노드 반환
        return node

    def has_node(self, node_id: str) -> bool:
        """이 ID의 노드가 있는지 알려 준다."""

        # 1. find_node() 호출
        # 2. 결과가 None이 아닌지 반환
        return self.find_node(node_id) is not None

    def iter_nodes(
        self,
        *,
        node_type: NodeType | None = None,
    ) -> Iterator[Node]:
        """노드를 등록 순서대로 돌려준다. 유형을 주면 그 유형만이다."""

        # 일반 함수다. 인자 검증은 호출한 그 자리에서 끝난다.
        # 본문에 yield를 쓰면 검증이 첫 순회 때로 미뤄진다.

        # 1. node_type이 None인지 확인
        if node_type is None:
            # 2. None이면 내부 저장소의 values() 반복자 반환
            return iter(self._nodes.values())

        # 3. node_type이 문자열인지 검사
        if not isinstance(node_type, str):
            # 4. 문자열이 아니면 TypeError 발생
            raise TypeError(
                f"node_type must be str, not {type(node_type).__name__}"
            )

        # 5. 지원하는 노드 유형인지 확인
        if node_type not in _SUPPORTED_NODE_TYPES:
            # 6. 지원하지 않으면 ValueError 발생
            #    빈 결과를 돌려주면 "그런 노드가 없다"와 구분되지 않는다.
            #    받은 값은 메시지에 넣지 않는다.
            raise ValueError("node_type must be a supported node type")

        # 7. 저장소의 노드를 등록 순서대로 순회하는 생성기 식 구성
        # 8. 일치하는 유형만 선택
        #    저장된 노드는 등록할 때 검증을 마쳤다. type 값을 믿을 수 있다.
        # 9. 생성기 식 반환
        return (
            node
            for node in self._nodes.values()
            if node.type == node_type
        )


class TerminalIntegrityError(ValueError):
    """등록 순서 기준으로 불일치한 노드의 0부터 시작하는 위치만 저장한다."""

    def __init__(self, indexes: tuple[int, ...]):
        self.indexes = indexes
        super().__init__(f"terminal integrity mismatch in {len(indexes)} node(s)")

    def __reduce__(self):
        return type(self), (self.indexes,)


_BUILD_KEY = object()


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class KnowledgeGraph:
    """검사한 노드와 관계의 읽기 전용 결과. GraphBuilder.build()로 만든다."""

    _snapshot: _NodeSnapshot
    edges: tuple[Edge, ...]
    _key: InitVar[object]

    def __post_init__(self, _key: object) -> None:
        if _key is not _BUILD_KEY:
            raise TypeError("use GraphBuilder.build()")

    def __len__(self) -> int:
        return len(self._snapshot)

    def get_node(self, node_id: str) -> Node:
        return self._snapshot.get_node(node_id)

    def find_node(self, node_id: str) -> Node | None:
        return self._snapshot.find_node(node_id)

    def has_node(self, node_id: str) -> bool:
        return self._snapshot.has_node(node_id)

    def iter_nodes(self, *, node_type: NodeType | None = None) -> Iterator[Node]:
        return self._snapshot.iter_nodes(node_type=node_type)

    def iter_edges(self) -> Iterator[Edge]:
        return iter(self.edges)


class GraphBuilder:
    """검증 완료 전까지 노드와 관계를 구성하는 객체."""

    def __init__(self) -> None:
        # 3. 인스턴스별 노드 저장소 생성
        #    self._nodes
        #    키는 노드 ID
        #    값은 Node
        #    클래스 속성으로 두면 모든 Builder가 한 저장소를 함께 쓰게 된다.
        self._nodes: dict[str, Node] = {}

    def __len__(self) -> int:
        # 4. 현재 등록된 노드 수 반환
        return len(self._nodes)

    def add_node(self, node: Node) -> bool:
        """노드를 검증하고 신규 등록 여부를 반환한다."""

        # 새로 등록하면 True, 같은 노드가 이미 있으면 False다.
        # 실패하는 호출은 저장소를 바꾸지 않는다. 그 뒤에도 계속 등록할 수 있다.
        #
        # 순서: 클래스 검사 → 모델 재검증 → 기대 ID 검사 → 중복 및 충돌 검사
        # 노드 자체의 오류가 먼저다. 그래서 같은 잘못된 입력은 저장소의 내용과
        # 무관하게 같은 오류가 된다.

        # 1. 공통 등록 검증 함수 호출
        #    이 줄 전에는 node.id를 읽지 않는다. 검증 전의 id는 문자열이 아닐 수 있다.
        validated = _validate_node_for_registration(node)

        # 2. 재검증된 모델의 ID 가져오기
        #    ID는 그래프 전체에서 하나다. 유형을 키에 섞지 않는다.
        node_id = validated.id

        # 3. 기존 노드 조회
        existing = self._nodes.get(node_id)

        # 4. _is_new_node() 호출
        #    내용이 다르면 여기서 NodeIdConflictError가 난다. 저장소는 그대로다.
        if not _is_new_node(existing=existing, candidate=validated):
            # 5. 이미 같은 노드가 있으면 False 반환
            #    기존 객체를 새 객체로 바꾸지 않는다.
            return False

        # 6. 재검증된 모델 등록
        #    호출자가 쥔 원본이 아니다. 원본이 나중에 바뀌어도 저장된 내용은 그대로다.
        self._nodes[node_id] = validated

        # 7. True 반환
        return True

    def add_nodes(
        self,
        nodes: list[Node],
    ) -> RegistrationSummary:
        """노드 묶음을 검증하고 전체 성공 시 한 번에 반영한다."""

        # 묶음은 전부 등록되거나 전혀 등록되지 않는다. 한 노드라도 잘못됐으면
        # 첫 번째 오류에서 멈추고, 앞에서 통과한 노드까지 취소한다.
        #
        # 보장 범위: 한 번에 한 호출자만 쓰는 환경에서 검증, 충돌 판단, 집계
        # 생성 중에 난 오류. 마지막 저장소 갱신 자체의 장애는 다루지 않는다.

        snapshot = _batch_snapshot(nodes)
        pending: dict[str, Node] = {}
        seen: set[str] = set()

        for index, node in enumerate(snapshot):
            try:
                node = _validate_node_for_registration(node)
                _stage_node(node, self._nodes, pending, seen)
            except _REGISTRATION_ERRORS as error:
                kind = _NODE_ERROR_KINDS.get(type(error))
                if kind is None:
                    raise
                node_type = None if kind == "unsupported_node" else _NODE_TYPE_BY_CLASS[type(node)]
                locations = _error_locations(error) if type(error) is ValidationError else ()
                raise BatchRegistrationError(index, node_type, kind, locations) from error

        # 요약 생성까지 마친 뒤 한 번만 반영한다.
        summary = RegistrationSummary(
            created=len(pending),
            existing=len(seen) - len(pending),
            repeated_in_batch=len(snapshot) - len(seen),
        )
        self._nodes.update(pending)
        return summary

    def diagnose_nodes(
        self,
        nodes: list[Node],
        *,
        limit: int = 100,
    ) -> NodeDiagnosticReport:
        """현재 저장소를 기준으로 등록 가능성을 검사한다. 저장소는 변경하지 않는다.

        각 입력의 첫 오류를 집계하고 앞에서부터 limit건만 기록한다.
        입력 순서와 개수는 시작할 때 고정한다. 검사 중 다른 쓰기는 허용하지 않는다.
        소유 관계가 필요한 Pad와 Terminal의 ID 검사는 그래프 완성 단계의 일이다.
        """
        snapshot = _batch_snapshot(nodes)
        _validate_nonnegative_int("limit", limit)
        pending: dict[str, Node] = {}
        seen: set[str] = set()
        first_indexes: dict[str, int] = {}
        totals = dict.fromkeys(_NODE_ERROR_KINDS.values(), 0)
        issues: list[NodeIssue] = []

        for index, node in enumerate(snapshot):
            try:
                node = _validate_node_for_registration(node)
                is_new = _stage_node(node, self._nodes, pending, seen)
            except _REGISTRATION_ERRORS as error:
                kind = _NODE_ERROR_KINDS.get(type(error))
                if kind is None:
                    raise
                totals[kind] += 1
                if len(issues) < limit:
                    issues.append(_make_node_issue(index, node, error, first_indexes))
            else:
                # 기존 저장소의 노드는 원래 위치를 이 묶음에서 찾지 않는다.
                if is_new and len(issues) < limit:
                    first_indexes[node.id] = index

        counts = NodeIssueCounts(**totals)
        return NodeDiagnosticReport(
            new=len(pending),
            existing=len(seen) - len(pending),
            repeated_in_batch=len(snapshot) - counts.total - len(seen),
            counts=counts,
            issues=tuple(issues),
            limit=limit,
        )

    def build(self, *, edges: tuple[Edge, ...]) -> KnowledgeGraph:
        """현재 노드와 관계를 검증하고 통과한 사본만 반환한다.

        저장한 노드의 모델과 독립 ID를 다시 검사한다. 구조 오류는 즉시 거부하고,
        구조가 맞으면 단자 판정 불일치를 모두 모아 알린다. Builder는 변경하지 않는다.
        """
        checked: dict[str, Node] = {}
        for key, node in self._nodes.items():
            validated = _validate_node_for_registration(node)
            if key != validated.id:
                raise ValueError("stored key and node ID differ")
            checked[key] = validated

        checks = _checks_for_nodes(checked, edges)
        mismatches = {
            case.terminal.id
            for case in checks
            if not terminal_is_consistent(case.terminal, case.pads, case.edges)
        }
        if mismatches:
            indexes = tuple(i for i, key in enumerate(checked) if key in mismatches)
            raise TerminalIntegrityError(indexes)

        # edges는 불변인 문자열 튜플만 포함하는 튜플임을 확인했다.
        return KnowledgeGraph(_NodeSnapshot(checked), edges, _BUILD_KEY)

    def _snapshot_nodes(self) -> _NodeSnapshot:
        """현재 등록된 노드의 읽기 전용 스냅숏을 만든다."""

        # 1. 현재 내부 저장소를 _NodeSnapshot에 전달
        #    여기서는 복사하지 않는다. 복사와 읽기 전용 처리는 스냅숏의 일이다.
        # 2. 생성된 스냅숏 반환
        return _NodeSnapshot(self._nodes)
