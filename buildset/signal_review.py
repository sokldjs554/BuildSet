"""단자당 한 건의 검토 기록에 모든 원인과 근거를 보관한다."""
from dataclasses import dataclass

from buildset.builder import KnowledgeGraph
from buildset.signal_inputs import SignalObservation, signal_observations
from .signal_conflict import ConflictKind, classify_signal_conflicts


@dataclass(frozen=True, slots=True)
class SignalConflict:
    observation: SignalObservation
    kinds: tuple[ConflictKind, ...]


def review_signal_conflicts(graph: KnowledgeGraph) -> tuple[SignalConflict, ...]:
    result = []
    for observation in signal_observations(graph):
        net_ids = tuple(net_id for _, net_id in observation.pads)
        kinds = classify_signal_conflicts(net_ids)
        if kinds:
            result.append(SignalConflict(observation, kinds))
    return tuple(result)
