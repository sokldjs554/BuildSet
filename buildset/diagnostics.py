"""BuildSet 입력 노드의 진단 기록.

입력 노드 하나에서 발견한 문제를 적는 불변 자료형 네 가지를 둔다.

    UnsupportedNodeIssue    지원하지 않는 객체가 들어왔다.
    ModelValidationIssue    모델 검증에 실패했다.
    NodeIdMismatchIssue     ID가 내용에서 계산한 값과 다르다.
    NodeConflictIssue       같은 ID에 다른 내용이 이미 있다.

기록은 어디서 무엇이 잘못됐는지만 적는다. 입력 객체, 예외 객체, 노드 ID,
속성 값, 입력 객체의 클래스 이름은 담지 않는다.

묶음 하나를 진단한 결과는 다음 두 자료형에 담는다.

    NodeIssueCounts         종류별 전체 오류 개수
    NodeDiagnosticReport    정상 분류, 오류 집계, 앞에서부터 보관한 상세 기록

GraphBuilder.diagnose_nodes()가 보고서를 만든다. 일반 로그에는 to_log_dict()만 사용한다.

이 모듈은 ontology만 가져온다. builder를 가져오지 않는다. Builder가 진단 기록을
만들게 되면 builder가 이 모듈을 가져오므로, 반대 방향의 의존은 순환이 된다.
"""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal, get_args

from .ontology import NODE_TYPE_BY_CLASS, NodeType

# 1. 선언할 공통 자료형
#    진단 기록의 오류 종류다. 등록 오류(BatchRegistrationError)도 같은 네 값을 쓴다.
#    builder의 BatchErrorKind는 이 선언을 가리키는 별칭이다.
#    타입 힌트다. 실행 중에 값을 검사하지는 않는다.
NodeIssueKind = Literal[
    "unsupported_node",
    "model_validation",
    "id_mismatch",
    "id_conflict",
]

# Pydantic의 오류 위치 한 건
#    ("pin",)  ("at", 0)  ()
#    ()는 특정 속성이 아니라 모델 전체에 대한 오류다.
ErrorLocation = tuple[str | int, ...]

# 충돌한 기준 노드가 어디에 있었는가
#    builder: 진단 전에 Builder에 등록돼 있던 노드
#    batch:   같은 묶음에서 먼저 나온 노드
ConflictOrigin = Literal["builder", "batch"]

# 2. 지원 유형
#    NodeType의 선언에서 한 번만 만든다. 다섯 문자열을 여기에 다시 적지 않는다.
_SUPPORTED_NODE_TYPES = frozenset(get_args(NodeType))

# 받을 수 있는 출처도 선언에서 만든다.
_CONFLICT_ORIGINS = frozenset(get_args(ConflictOrigin))

# 같은 ID, 같은 클래스의 두 노드에서는 달라질 수 없는 속성
_NEVER_CHANGED_FIELDS = frozenset({"id", "type"})

# 3. 유형별 비교 가능 속성
#    _COMPARABLE_FIELDS_BY_TYPE
#    모듈을 불러올 때 한 번만 만든다. 진단 기록을 만들 때마다 모델의 선언을
#    다시 분석하지 않는다.
#
# 1. ontology의 NODE_TYPE_BY_CLASS 순회
# 2. 모델 클래스와 유형 이름 확인
# 3. 모델 클래스의 model_fields 순회
#    부모 모델에서 물려받은 scope도 들어 있다.
# 4. id와 type 제외
# 5. 선언 순서를 유지한 튜플 생성
# 6. 유형 이름에서 속성 튜플로 가는 대응표 생성
# 7. MappingProxyType으로 대응표 보호
_COMPARABLE_FIELDS_BY_TYPE: MappingProxyType[str, tuple[str, ...]] = MappingProxyType(
    {
        node_type: tuple(
            name
            for name in model_class.model_fields
            if name not in _NEVER_CHANGED_FIELDS
        )
        for model_class, node_type in NODE_TYPE_BY_CLASS.items()
    }
)


def _validate_nonnegative_int(
    name: str,
    value: object,
) -> None:
    """값이 0 이상의 정확한 int인지 확인한다.

    입력 위치, 기준 위치, 건수, 상한에 함께 쓴다.
    """

    # 1. 정확한 int인지 확인
    #    bool은 int의 하위 클래스다. isinstance로 보면 True가 위치 1로 통과한다.
    if type(value) is not int:
        # 2. 아니면 TypeError 발생
        raise TypeError(f"{name} must be int, not {type(value).__name__}")

    # 3. 0 이상인지 확인
    if value < 0:
        # 4. 음수이면 ValueError 발생
        raise ValueError(f"{name} must be non-negative")


def _validate_node_type(
    name: str,
    value: object,
) -> None:
    """노드 유형이 NodeType에 선언된 문자열인지 확인한다."""

    # 1. 문자열인지 확인
    #    집합에서 먼저 찾지 않는다. 목록 같은 값은 거기서 다른 TypeError를 낸다.
    #    하위 클래스는 받지 않는다. 기록에는 기본 자료형의 값만 담는다.
    if type(value) is not str:
        # 2. 문자열이 아니면 TypeError 발생
        raise TypeError(f"{name} must be str, not {type(value).__name__}")

    # 3. 지원하는 유형인지 확인
    if value not in _SUPPORTED_NODE_TYPES:
        # 4. 지원하지 않으면 ValueError 발생
        #    받은 문자열은 메시지에 넣지 않는다.
        raise ValueError(f"{name} must be a supported node type")


def _validate_locations(
    locations: object,
) -> None:
    """모델 검증 오류 위치의 구조를 확인한다.

    구조만 본다. 위치에 들어 있는 문자열이 밖에 보여도 되는 이름인지는 여기서
    판단하지 않는다.
    """

    # 1. 전체 자료형이 정확한 tuple인지 확인
    if type(locations) is not tuple:
        raise TypeError(
            f"locations must be tuple, not {type(locations).__name__}"
        )

    # 2. 위치가 한 건 이상인지 확인
    #    ()는 오류가 없다는 뜻이다. 모델 검증 오류가 아니다.
    #    ((),)는 모델 전체에 대한 오류 한 건이다. 여기서 걸리지 않는다.
    if not locations:
        raise ValueError("locations must contain at least one location")

    # 3. 각각의 오류 위치 순회
    #    정렬하지도, 중복을 지우지도 않는다. 값을 바꾸지 않고 확인만 한다.
    for location in locations:
        # 4. 위치가 정확한 tuple인지 확인
        #    문자열 하나("pin")를 위치로 받으면 글자마다 순회하게 된다.
        if type(location) is not tuple:
            raise TypeError("locations must contain only tuples")

        # 5. 위치를 구성하는 각 원소 순회
        for part in location:
            # 6. 정확한 str 또는 int인지 확인
            part_type = type(part)

            if part_type is not str and part_type is not int:
                # 7. 잘못된 자료형은 TypeError 발생
                raise TypeError("locations must contain only str or int parts")


def _validate_conflict_origin(
    index: int,
    origin: object,
    first_index: object,
) -> None:
    """기준 노드의 출처와 묶음 안의 위치가 서로 맞는지 확인한다.

    허용하는 조합은 두 가지뿐이다.

        origin="builder", first_index=None
        origin="batch",   first_index는 index보다 작은 0 이상의 정수
    """

    # 4. origin이 문자열인지 확인
    if type(origin) is not str:
        raise TypeError(f"origin must be str, not {type(origin).__name__}")

    # 5. origin이 builder 또는 batch인지 확인
    #    모르는 출처를 기본값으로 바꾸지 않는다.
    if origin not in _CONFLICT_ORIGINS:
        raise ValueError("origin must be builder or batch")

    # 6. first_index가 None이 아니면 정수와 범위 검증
    #    is not None으로 본다. 참·거짓으로 보면 첫 번째 입력(0)이 없는 값이 된다.
    if first_index is not None:
        _validate_nonnegative_int("first_index", first_index)

    # 7. origin이 builder이면 first_index가 None인지 확인
    #    Builder에 있던 노드에는 묶음 안의 위치가 없다.
    if origin == "builder":
        if first_index is not None:
            raise ValueError("first_index must be None when origin is builder")

        return

    # 8. origin이 batch이면 first_index가 존재하는지 확인
    if first_index is None:
        raise ValueError("first_index must be set when origin is batch")

    # 9. batch의 first_index가 index보다 작은지 확인
    #    기준 노드는 현재 입력보다 먼저 나온 노드다.
    if first_index >= index:
        raise ValueError("first_index must be less than index")


def _validate_changed_fields(
    node_type: str,
    existing_type: str,
    changed_fields: object,
) -> None:
    """변경 속성 이름이 두 노드 유형과 맞는지 확인한다.

    잘못된 이름을 지우거나, 순서를 바로잡거나, 중복을 줄이지 않는다. 입력이
    모순되면 그 자리에서 거부한다.
    """

    # 10. changed_fields가 정확한 tuple인지 확인
    if type(changed_fields) is not tuple:
        raise TypeError(
            f"changed_fields must be tuple, not {type(changed_fields).__name__}"
        )

    # 11. changed_fields의 모든 원소가 정확한 str인지 확인
    for name in changed_fields:
        if type(name) is not str:
            raise TypeError("changed_fields must contain only str")

    # 12. 두 노드 유형이 같은지 확인
    if node_type != existing_type:
        # 13. 유형이 다르면 changed_fields가 비어 있는지 확인
        #     유형이 다른 두 노드는 속성을 비교하지 않는다.
        if changed_fields:
            raise ValueError("changed_fields must be empty when node types differ")

        # 14. 유형이 다르고 조합이 올바르면 검사 종료
        return

    # 15. 유형이 같으면 changed_fields가 비어 있지 않은지 확인
    #     같은 유형인데 달라진 속성이 없으면 충돌이 아니다.
    if not changed_fields:
        raise ValueError("changed_fields must not be empty when node types match")

    # 16. 해당 유형의 비교 가능한 속성 목록 조회
    comparable_fields = _COMPARABLE_FIELDS_BY_TYPE[node_type]

    # 17. 허용된 속성 목록을 선언 순서대로 순회
    # 18. 변경 속성에 포함된 이름만 선택
    expected = tuple(name for name in comparable_fields if name in changed_fields)

    # 19. 선택 결과가 입력 튜플과 정확히 같은지 확인
    #     모르는 이름이 있으면 선택 결과가 더 짧다. 중복이 있어도 더 짧다.
    #     순서가 다르면 길이는 같고 내용이 다르다.
    if expected != changed_fields:
        # 20. 다르면 ValueError 발생
        #     받은 이름은 메시지에 넣지 않는다.
        raise ValueError(
            "changed_fields must contain distinct comparable fields "
            "in declaration order"
        )


@dataclass(
    frozen=True,
    slots=True,
    kw_only=True,
)
class UnsupportedNodeIssue:
    """지원하지 않는 객체가 입력됐다."""

    # 노드 유형이 없다. 들어온 객체의 클래스 이름도 적지 않는다.

    # 1. index 선언
    index: int

    # 2. kind 선언
    #    unsupported_node
    #    init=False
    kind: Literal["unsupported_node"] = field(
        init=False,
        default="unsupported_node",
    )

    # 3. __post_init__ 정의
    def __post_init__(self) -> None:
        # 4. _validate_nonnegative_int() 호출
        _validate_nonnegative_int("index", self.index)


@dataclass(
    frozen=True,
    slots=True,
    kw_only=True,
)
class ModelValidationIssue:
    """입력이 노드 모델의 검증을 통과하지 못했다."""

    # 1. index 선언
    index: int

    # 2. node_type 선언
    #    검증에 사용한 모델의 유형이다.
    node_type: NodeType

    # 3. locations 선언
    #    field(repr=False)
    #    위치의 문자열과 정수는 고객 자료의 사전 키일 수 있다. repr()와 str()에
    #    나오지 않게 한다. 속성으로는 원본 그대로 읽을 수 있고, 비교와 해시에도
    #    그대로 쓰인다. 기본값은 없다.
    locations: tuple[ErrorLocation, ...] = field(repr=False)

    # 4. kind 선언
    #    model_validation
    #    init=False
    kind: Literal["model_validation"] = field(
        init=False,
        default="model_validation",
    )

    # 5. __post_init__ 정의
    def __post_init__(self) -> None:
        # 6. index 검사
        _validate_nonnegative_int("index", self.index)

        # 7. node_type 검사
        _validate_node_type("node_type", self.node_type)

        # 8. locations 검사
        _validate_locations(self.locations)


@dataclass(
    frozen=True,
    slots=True,
    kw_only=True,
)
class NodeIdMismatchIssue:
    """저장된 ID가 내용에서 계산한 ID와 다르다."""

    # 두 ID는 적지 않는다. 내부 예외(NodeIdMismatchError)에는 그대로 있다.
    # 다섯 유형을 모두 받는다. Terminal과 Pad의 기대 ID 검증에도 쓸 수 있다.

    # 1. index 선언
    index: int

    # 2. node_type 선언
    node_type: NodeType

    # 3. kind 선언
    #    id_mismatch
    #    init=False
    kind: Literal["id_mismatch"] = field(
        init=False,
        default="id_mismatch",
    )

    # 4. __post_init__ 정의
    def __post_init__(self) -> None:
        # 5. index 검사
        _validate_nonnegative_int("index", self.index)

        # 6. node_type 검사
        _validate_node_type("node_type", self.node_type)


@dataclass(
    frozen=True,
    slots=True,
    kw_only=True,
)
class NodeConflictIssue:
    """같은 ID에 다른 내용의 노드가 이미 있다."""

    index: int

    # 현재 입력의 유형이다. 같은 뜻의 incoming_type을 따로 두지 않는다.
    node_type: NodeType

    # 먼저 받아들인 기준 노드의 유형
    existing_type: NodeType

    # 값이 다른 속성의 이름. 선언 순서다. 유형이 다르면 비어 있다.
    changed_fields: tuple[str, ...]

    # 기준 노드의 출처와, 묶음 안에 있었다면 그 위치
    origin: ConflictOrigin
    first_index: int | None

    # kind 선언
    kind: Literal["id_conflict"] = field(
        init=False,
        default="id_conflict",
    )

    def __post_init__(self) -> None:
        # 1. index 검증
        _validate_nonnegative_int("index", self.index)

        # 2. node_type 검증
        _validate_node_type("node_type", self.node_type)

        # 3. existing_type 검증
        _validate_node_type("existing_type", self.existing_type)

        # 4~9. 출처와 기준 위치의 조합 검증
        _validate_conflict_origin(
            self.index,
            self.origin,
            self.first_index,
        )

        # 10~20. 변경 속성 이름 검증
        _validate_changed_fields(
            self.node_type,
            self.existing_type,
            self.changed_fields,
        )


# 네 클래스 정의가 모두 끝난 뒤 선언한다.
# kind의 값으로 어느 자료형인지 알 수 있다.
NodeIssue = (
    UnsupportedNodeIssue
    | ModelValidationIssue
    | NodeIdMismatchIssue
    | NodeConflictIssue
)

# 보고서가 받는 진단 기록의 정확한 클래스
#    합집합의 선언에서 만든다. 네 클래스를 여기에 다시 적지 않는다.
_NODE_ISSUE_CLASSES = frozenset(get_args(NodeIssue))

# 오류 종류의 이름. NodeIssueCounts의 속성 이름과 같다.
_NODE_ISSUE_KINDS: tuple[str, ...] = get_args(NodeIssueKind)


@dataclass(
    frozen=True,
    slots=True,
    kw_only=True,
)
class NodeIssueCounts:
    """노드 진단에서 발견한 종류별 전체 오류 개수."""

    # 속성 이름은 NodeIssueKind의 값과 같다. 오류 종류가 늘면 여기에도 더한다.
    # 사전을 쓰지 않는다. 없는 종류는 언제나 0이고, 모르는 이름은 받을 수 없다.
    # test_node_diagnostic_report.py의 A3이 두 선언의 일치를 확인한다.

    # 1. unsupported_node 선언
    unsupported_node: int

    # 2. model_validation 선언
    model_validation: int

    # 3. id_mismatch 선언
    id_mismatch: int

    # 4. id_conflict 선언
    id_conflict: int

    # 5. __post_init__ 정의
    def __post_init__(self) -> None:
        # 6. unsupported_node 검사
        _validate_nonnegative_int("unsupported_node", self.unsupported_node)

        # 7. model_validation 검사
        _validate_nonnegative_int("model_validation", self.model_validation)

        # 8. id_mismatch 검사
        _validate_nonnegative_int("id_mismatch", self.id_mismatch)

        # 9. id_conflict 검사
        _validate_nonnegative_int("id_conflict", self.id_conflict)

    # 10. total 계산 속성 정의
    @property
    def total(self) -> int:
        # 11. 네 개수의 합 반환
        #     저장하지 않고 계산한다. 합과 다른 값을 가질 수 없다.
        return (
            self.unsupported_node
            + self.model_validation
            + self.id_mismatch
            + self.id_conflict
        )


def _validate_report_issues(
    issues: tuple[NodeIssue, ...],
    counts: NodeIssueCounts,
    valid: int,
    received: int,
) -> None:
    """보관한 상세 기록이 집계와 맞는지 확인한다.

    상세 기록은 발견한 순서대로, 첫 오류부터 빠짐없이 보관한 것이어야 한다.
    비용은 보관한 상세 수에 비례한다. 전체 오류 수만큼 반복하지 않는다.
    """

    # 12. 이전 오류 위치를 기억할 변수 준비
    #     첫 기록 앞에는 위치가 없다. -1을 위치로 쓰지 않고 None으로 둔다.
    previous_index: int | None = None

    # 13. 앞선 오류 위치를 기억할 집합 준비
    invalid_indexes: set[int] = set()

    # 14. 상세 오류 종류별 개수 집계 준비
    kept_by_kind = dict.fromkeys(_NODE_ISSUE_KINDS, 0)

    # 15. 상세 오류를 입력 순서대로 순회
    #     받은 순서 그대로 본다. 정렬하지 않는다.
    for position, issue in enumerate(issues):
        index = issue.index

        # 16. index가 received 범위 안인지 확인
        if index >= received:
            raise ValueError("issues index must be less than received")

        # 17. 이전 index보다 큰지 확인
        #     입력 하나는 첫 오류에서 멈추므로 기록이 최대 한 건이다.
        #     같은 위치가 두 번 나오거나 순서가 뒤바뀌면 거부한다.
        if previous_index is not None and index <= previous_index:
            raise ValueError("issues must be in increasing index order")

        # 18. index가 valid + position 이하인지 확인
        #     이 기록 앞에는 오류가 정확히 position건 있다. 나머지는 정상 입력인데
        #     정상 입력은 모두 합쳐 valid건뿐이다. 그보다 뒤에 있다면 더 앞선
        #     오류가 상세 기록에서 빠진 것이다.
        if index > valid + position:
            raise ValueError("issues must not skip earlier issues")

        # 19. 묶음 내부 충돌이면 first_index 확인
        if type(issue) is NodeConflictIssue and issue.origin == "batch":
            # 20. first_index가 앞선 오류 위치인지 확인
            #     기준 노드는 받아들인 노드다. 오류였던 입력은 기준이 될 수 없다.
            #     이 기록보다 앞선 오류는 모두 상세 기록에 있으므로 빠짐없이 본다.
            if issue.first_index in invalid_indexes:
                raise ValueError("issues first_index must refer to a valid input")

        # 21. 현재 오류 위치 기록
        previous_index = index
        invalid_indexes.add(index)

        # 22. 해당 종류의 상세 오류 개수 증가
        kept_by_kind[issue.kind] += 1

    # 23. 각 종류별 상세 수가 전체 개수 이하인지 확인
    #     상세 기록은 전체의 일부다. 어느 종류도 전체보다 많을 수 없다.
    for kind, kept in kept_by_kind.items():
        if kept > getattr(counts, kind):
            raise ValueError("issues must not exceed counts for any kind")


@dataclass(
    frozen=True,
    slots=True,
    kw_only=True,
)
class NodeDiagnosticReport:
    """노드 묶음 하나를 진단한 결과."""

    # 정상 입력의 세 분류. 진단 시점의 Builder를 기준으로 한 상태다.
    # 등록하지 않았으므로 created가 아니라 new라고 부른다.
    new: int
    existing: int
    repeated_in_batch: int

    # 종류별 전체 오류 개수. 상세 기록을 몇 건 보관했는지와 무관하다.
    counts: NodeIssueCounts

    # 첫 오류부터 상한까지 보관한 상세 기록
    #    기본 표현에서 뺀다. 보고서를 무심코 출력했을 때 상세 기록 전체와 그 안의
    #    오류 위치가 함께 나가지 않게 한다. 비교와 해시에는 그대로 쓰인다.
    issues: tuple[NodeIssue, ...] = field(repr=False)

    # 상세 기록의 보관 상한. 0이면 개수만 센다.
    limit: int

    def __post_init__(self) -> None:
        # 1. new 검증
        _validate_nonnegative_int("new", self.new)

        # 2. existing 검증
        _validate_nonnegative_int("existing", self.existing)

        # 3. repeated_in_batch 검증
        _validate_nonnegative_int("repeated_in_batch", self.repeated_in_batch)

        # 4. limit 검증
        _validate_nonnegative_int("limit", self.limit)

        # 5. counts의 정확한 자료형 확인
        if type(self.counts) is not NodeIssueCounts:
            raise TypeError(
                f"counts must be NodeIssueCounts, not {type(self.counts).__name__}"
            )

        # 6. issues의 정확한 tuple 자료형 확인
        if type(self.issues) is not tuple:
            raise TypeError(
                f"issues must be tuple, not {type(self.issues).__name__}"
            )

        # 7. issues의 각 원소가 지원하는 진단 기록인지 확인
        #    정확한 클래스만 받는다. 하위 클래스는 다른 속성을 달고 올 수 있다.
        for issue in self.issues:
            if type(issue) not in _NODE_ISSUE_CLASSES:
                raise TypeError("issues must contain only node issues")

        # 8. 정상 반복 수의 조합 검사
        #    반복은 같은 ID의 첫 등장이 있어야 생긴다. 그 첫 등장은 신규나 기존이다.
        #    RegistrationSummary와 같은 규칙이다.
        if self.repeated_in_batch > 0 and self.new == 0 and self.existing == 0:
            raise ValueError(
                "repeated_in_batch requires at least one distinct node"
            )

        # 9. 전체 오류 수 계산
        invalid = self.counts.total

        # 10. 필요한 상세 기록 수 계산
        #     오류가 상한보다 적으면 전부, 많으면 상한까지 보관한다.
        expected_issues = min(invalid, self.limit)

        # 11. 실제 상세 기록 수와 비교
        #     모자라는 기록을 만들어 채우지도, 남는 기록을 버리지도 않는다.
        if len(self.issues) != expected_issues:
            raise ValueError(
                "issues must contain exactly min(invalid, limit) issues"
            )

        # 12~23. 상세 기록의 위치, 순서, 종류별 개수 검증
        valid = self.new + self.existing + self.repeated_in_batch

        _validate_report_issues(
            self.issues,
            self.counts,
            valid,
            valid + invalid,
        )

    # 24. valid 계산 속성 구현
    @property
    def valid(self) -> int:
        return self.new + self.existing + self.repeated_in_batch

    # 25. invalid 계산 속성 구현
    @property
    def invalid(self) -> int:
        return self.counts.total

    # 26. received 계산 속성 구현
    @property
    def received(self) -> int:
        return self.valid + self.invalid

    # 27. omitted 계산 속성 구현
    #     상한 때문에 상세 기록으로 남기지 않은 오류의 수
    @property
    def omitted(self) -> int:
        return self.invalid - len(self.issues)

    # 28. truncated 계산 속성 구현
    @property
    def truncated(self) -> bool:
        return self.omitted > 0

    # 29. is_valid 계산 속성 구현
    @property
    def is_valid(self) -> bool:
        return self.invalid == 0

    def to_log_dict(self) -> dict[str, int | bool | dict[str, int]]:
        """일반 로그에 사용할 집계 사본. 원본 오류 위치에는 고객의 키가 있을 수 있다."""
        return {
            "received": self.received,
            "valid": self.valid,
            "invalid": self.invalid,
            "new": self.new,
            "existing": self.existing,
            "repeated_in_batch": self.repeated_in_batch,
            "limit": self.limit,
            "omitted": self.omitted,
            "truncated": self.truncated,
            "is_valid": self.is_valid,
            "counts": {kind: getattr(self.counts, kind) for kind in _NODE_ISSUE_KINDS},
        }
