"""Bounded, local generation over the public GateMate A evidence graph.

No upload, API key or network search. Model output is an untrusted draft.
Only sentences matching complete, signed-off claim forms can be displayed.
"""

import json
import os
import re
import threading
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException

from .pull_inputs import parse_ohms
from .rag_sources import confirmed

_slot = threading.BoundedSemaphore(1)


@dataclass(frozen=True)
class Claim:
    subject: str
    value: str
    source: str

    def variants(self):
        # Only the Korean particles and copula may vary. No substring matching.
        particle = "은" if (ord(self.subject[-1]) - 0xAC00) % 28 else "는"
        return tuple(
            f"{self.subject}{p} {self.value}{end} [{self.source}]"
            for p in ("", particle)
            for end in ("입니다.", "이다.", "")
        )


def valid(draft, claims):
    if not isinstance(draft, str):
        return False
    lines = [re.sub(r"\]\.$", "]", s.strip()) for s in draft.splitlines() if s.strip()]
    return (
        bool(claims)
        and len(lines) == len(claims)
        and all(line in c.variants() for line, c in zip(lines, claims, strict=True))
    )


def complete(question, claims, *, grammar=False, open_prompt=False):
    # Explicitly configured local llama.cpp endpoint only, never supplied by a client.
    base = os.environ.get("BUILDSET_LLM", "")
    if not re.fullmatch(
        r"http://(?:127\.0\.0\.1|localhost|inference):[0-9]{1,5}", base
    ):
        raise ConnectionError("local inference disabled")
    rows = "\n".join(f"{c.subject} | {c.value} | [{c.source}]" for c in claims)
    prompt = (
        "한국어로 각 행을 한 문장으로 답하세요. 순서대로 주어와 값을 그대로 쓰고 "
        "조사 은/는과 입니다. 를 붙이세요. 행 끝에 [출처]를 표시하세요. "
        "다른 설명은 생략하세요. 예시\nR1 공칭값은 10 kΩ입니다. [R1]\n/no_think"
    )
    data = {
        "model": "local",
        "temperature": 0,
        "seed": 17,
        "max_tokens": 192,
        "messages": [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": f"질문 {question}\n입력\n{rows}\n위의 {len(claims)}개 행 모두 각각 한 문장으로 변환하세요. 빠짐없이 출처를 붙이세요.",
            },
        ],
    }
    if open_prompt:
        # Evaluation control only. Never return an unchecked draft to an API client.
        data["messages"] = [
            {
                "role": "system",
                "content": "근거만 사용해 설계자에게 자연스러운 한국어로 설명하세요. 공칭값, 신호와 권장 조건 또는 공지의 날짜와 수정값을 명시하고 각 사실에 [ID]를 인용하세요. /no_think",
            },
            {"role": "user", "content": f"질문 {question}\n검색 근거\n{rows}"},
        ]
    if grammar:
        literal = lambda x: json.dumps(x, ensure_ascii=False)
        data["grammar"] = "root ::= " + ' "\\n" '.join(
            "(" + " | ".join(map(literal, c.variants())) + ")" for c in claims
        )
    req = urllib.request.Request(
        base + "/v1/chat/completions",
        json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with client.open(req, timeout=30) as response:
        result = json.loads(response.read(65536))
    choice = result["choices"][0]
    text = choice["message"]["content"]
    if choice["finish_reason"] != "stop" or not isinstance(text, str):
        raise ValueError("incomplete draft")
    return text


def collect(facts, search, question, scope):
    s = facts["scope"]
    # Closed scope. Avoid treating fabrication, unsupported measurements,
    # conflicting signals or unknown part names as an ordinary design query.
    q = question.strip()
    if scope not in (None, search.project, "Rev A"):
        return None
    q = re.sub(
        r"^(?:GateMate(?:\s*A1-EVB)?\s+)?Rev\.?\s*A\s+", "", q, flags=re.IGNORECASE
    )
    # Resolve only unique graph paths. For example U5.17 and /UEXT_SCL
    # must both resolve to R26 if the question supplies both identifiers.
    matched = set()
    for key, path in search.paths.items():
        for endpoint in path:
            pattern = r"(?<![a-zA-Z0-9_.])" + re.escape(endpoint) + r"(?![a-zA-Z0-9_.])"
            if re.search(pattern, q, re.IGNORECASE):
                matched.add(key)
    if matched:
        if len(matched) != 1:
            return None
        key = next(iter(matched))
        for endpoint in search.paths[key]:
            q = re.sub(
                r"(?<![a-zA-Z0-9_.])" + re.escape(endpoint) + r"(?![a-zA-Z0-9_.])",
                " ",
                q,
                flags=re.IGNORECASE,
            )
        if not re.search(r"R[0-9]+", q, re.IGNORECASE):
            q = key + " " + q
        elif not re.search(
            r"(?<![A-Za-z0-9])" + key + r"(?![a-zA-Z0-9])", q, re.IGNORECASE
        ):
            return None
    refs = re.findall(r"(?<![A-Za-z0-9])R[0-9]+(?![a-zA-Z0-9])", q.upper())
    if len(refs) != 1 or refs[0] not in {*s["pulls"], s["filter"]}:
        return None
    ref = refs[0]
    other = re.sub(ref, "", q, flags=re.IGNORECASE)
    pull = ref in s["pulls"]
    terms = r"저항값|회로도|기판|설계|공칭값|공칭|표기|저항|값|근거|출처|확인|설명|알려|얼마|어떻게|되나요|인가요|인가|주세요|해줘|줘|요|해|은|는|이|가|의|을|를|와|과|도|좀|PCB|value|resistance"
    terms += (
        r"|데이터시트|왜|문제|되는가|맞나요|연결된|핀|풀업저항|충족|하나요|비교|만족|하나|규정|적합|한가요|어떤|에서|에|초과|외부|권장값|권장|조건|신호|경로|풀업|규격|기준|연결|pull[- ]?up|signal"
        if pull
        else r"|출하|공지|수정|변경|권고|notice"
    )
    if re.sub(r"(?:" + terms + r"|[\s?.,])", "", other, flags=re.IGNORECASE):
        return None
    # Space separates Hangul postpositions from the electrical designator.
    query = ref + " " + other.strip()
    result = search.search(query, graph=True, scope=scope)
    support = "pull-spec" if pull else "notice"
    if result["reason"] or [x["id"] for x in result["hits"]] != [ref, support]:
        return None
    part = facts["parts"][ref]["board"]
    r = parse_ohms(part["value"])
    if r is None or r <= 0:
        return None
    scaled = r / 1000 if r >= 1000 else r
    label = str(float(scaled)).removesuffix(".0")
    value = label + (" kΩ" if r >= 1000 else " Ω")
    claims = [Claim(ref + " 공칭값", value, ref)]
    assessment = None
    hits = list(result["hits"])
    path = result["path"]
    if pull:
        spec = s["source"]["rows"][0]
        if (
            len(path) != 3
            or {p["net"] for p in part["pads"]} != {path[1], s["rail"]}
            or spec["op"] != ">"
            or spec["unit"] != "Ω"
        ):
            return None
        claims.extend(
            [
                Claim(ref + " 신호", path[1], ref),
                Claim(
                    s["device"] + " 외부 풀업 권장값",
                    f"{spec['limit'] / 1000:g} kΩ 초과",
                    support,
                ),
            ]
        )
        assessment = {
            "nominal_ohms": float(r),
            "threshold_ohms": spec["limit"],
            "op": ">",
            "result": "above" if r > spec["limit"] else "outside",
            "citations": [ref, support],
            "rail": s["rail"],
            "branch": ref,
        }
        hits += [search.docs[s["driver"]], search.docs[s["connector"]]]
    else:
        note = facts["shipping"]
        if note["target"] != ref:
            return None
        claims.append(
            Claim(
                f"{note['before']} 이전 출하분의 {ref} 공지 수정값",
                f"{note['fix']:g} Ω",
                support,
            )
        )
    citations = [
        {
            "id": h["id"],
            "source": h["doc"],
            "anchor": h["anchor"],
            "excerpt": h["text"],
            "url": facts["sources"][h["doc"]]["url"],
            "sha256": facts["sources"][h["doc"]]["sha256"],
        }
        for h in hits
    ]
    return claims, citations, path, result["fusion"]["ranked"], assessment


def answer(facts, search, question, scope=None, generate=complete):
    try:
        evidence = collect(facts, search, question, scope)
    except (KeyError, IndexError, OverflowError):
        evidence = None
    if evidence is None or not confirmed(facts, search, evidence):
        return {
            "status": "abstained",
            "reason": "insufficient_evidence",
            "answer": "이 범위에서 근거를 확인할 수 없습니다.",
            "citations": [],
            "path": [],
            "generated": False,
        }
    claims, citations, path, ranked, assessment = evidence
    status, ok, rendered = render_claims(question, claims, generate)
    return {
        "status": status,
        "generated": ok,
        "assessment": assessment,
        "revision_note": (
            {
                "message": "22 Ω은 Rev A의 과거 출하 공지에 나온 값입니다. 후속 답변에서는 22 Ω도 적절하지 않다고 밝혔습니다. Rev B 설계값은 4.7 Ω입니다. 실물의 판본과 실장값은 별도 확인이 필요합니다.",
                "url": "https://github.com/OLIMEX/GateMateA1-EVB/issues/4#issuecomment-2540864084",
            }
            if assessment is None
            else None
        ),
        "scope": search.project,
        "path": path,
        "ranked": ranked,
        "answer": rendered,
        "citations": citations,
    }


def render_claims(question, claims, generate=complete):
    """Render only prevalidated evidence and reject altered claims."""
    status = "unavailable"
    if _slot.acquire(False):
        try:
            for constrained in (False, True):
                draft = generate(question, claims, grammar=constrained)
                if valid(draft, claims):
                    status = "constrained" if constrained else "free"
                    break
                status = "rejected"
        except (OSError, ValueError, HTTPException, TypeError, KeyError, IndexError):
            status = "unavailable"
        finally:
            _slot.release()
    else:
        status = "busy"
    ok = status in ("free", "constrained")
    return status, ok, draft.strip() if ok else "\n".join(c.variants()[0] for c in claims)
