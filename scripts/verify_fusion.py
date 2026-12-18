"""Development probe. The two references share one TI rule and are not independent."""

import json
from pathlib import Path
from buildset.evidence import Index
from buildset.fusion import BoardSearch


def measure():
    facts = json.loads(Path("web/facts.json").read_text())
    search = BoardSearch(facts, Index(facts))
    results = []
    # Fixed, manually checked identifiers. Success requires both citations within two hits.
    for ref, net in [("R26", "/UEXT_SCL"), ("R27", "/UEXT_SDA")]:
        for q in [
            ref,
            ref + "의 풀업 저항값은 왜 문제가 되는가?",
            ref + " TXB0108",
            ref + " " + net,
        ]:
            expected = [ref, "pull-spec"]
            flat = search.search(q, graph=False)
            linked = search.search(q)
            candidates = flat["fusion"]
            top2 = {
                "bm25": candidates["sparse"][:2],
                "svd": candidates["dense"][:2],
                "rrf_exact": [x["id"] for x in flat["hits"]],
                "rrf_linked": [x["id"] for x in linked["hits"]],
            }
            results.append(dict(query=q, expected=expected, top2=top2))
    totals = {
        method: sum(set(x["top2"][method]) == set(x["expected"]) for x in results)
        for method in results[0]["top2"]
    }
    return dict(
        project=facts["project"],
        query_count=len(results),
        complete_pairs=totals,
        queries=results,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), ensure_ascii=False, indent=2))
