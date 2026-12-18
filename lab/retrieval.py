"""09 검색·재정렬 · 근거 묶음 / 정보검색"""

import re


class _RankFusion:
    """후보 ID의 순위를 합친다. 후보별 고객·판본 검증은 입력 전에 필요하다."""

    @staticmethod
    def ordered(case: dict, *, prefer_exact: bool) -> list[str]:
        scores = {}
        for source in ("sparse", "dense"):
            ranking = case.get(source, [])
            if not isinstance(ranking, (list, tuple)):
                raise ValueError(f"{source} must be a sequence of document IDs")

            seen = set()
            rank = 0
            for doc_id in ranking:
                if not isinstance(doc_id, str) or not doc_id.strip():
                    raise ValueError("document IDs must be nonempty strings")
                if doc_id in seen:
                    continue
                seen.add(doc_id)
                rank += 1
                scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (60 + rank)

        query = case.get("query", "")
        if not isinstance(query, str):
            raise ValueError("query must be a string")

        def order_key(doc_id):
            pattern = rf"(?<![A-Za-z0-9_.-]){re.escape(doc_id)}(?![A-Za-z0-9_.-])"
            exact = re.search(pattern, query, flags=re.IGNORECASE) is not None
            if prefer_exact:
                return (not exact, -scores[doc_id], doc_id)
            return (-scores[doc_id], not exact, doc_id)

        return sorted(scores, key=order_key)


def fuse_ranks(case: dict) -> str | None:
    """1위부터 계산한 RRF(k=60)의 최상위 ID를 반환한다. 빈 결과는 None."""
    ordered = _RankFusion.ordered(case, prefer_exact=False)
    return ordered[0] if ordered else None


def rank_evidence(case: dict) -> list[str]:
    """정확한 질의 ID를 우선해 근거 후보를 최대 2개 반환한다.

    ID와 순위만 사용하므로 근거의 의미적 충분성은 별도로 확인해야 한다.
    scope는 요청 범위이며, 후보별 메타데이터가 없어 여기서 검증하지 않는다.
    """
    return _RankFusion.ordered(case, prefer_exact=True)[:2]
