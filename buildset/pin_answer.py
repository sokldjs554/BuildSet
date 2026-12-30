"""Conservative rendering of an identified schematic/PCB net. No measured values."""

import re


def resolve(question, verified):
    # Only a single designated pin in the selected revision is supported.
    q = question.upper()
    if re.search(
        r"REV|실제|실측|리플|출하|측정|최대|최소|전압|전류|저항값|몇\s*V|파형|MEASUR|VOLT|RIPPLE|CURRENT|SERIAL|LOT|동작|용량|규격|부하|허용|내압|온도|불량|검사|교체|주파수|POWER|RESISTANCE|MAXIMUM",
        q,
    ):
        return None
    if not re.search(
        r"신호|네트|패드|연결|어느|망|묶|나가|이어|물린|선|NET|CONNECT|붙어|배터리|어디", q
    ):
        return None
    refs = re.findall(r"(?<![A-Z0-9])([A-Z]+\$?\d+)(?![A-Z0-9])", q)
    if len(refs) != 1:
        return None
    remainder = q.replace(refs[0], " ", 1)
    remainder = re.sub(r"첫\s*번째", "1", remainder)
    remainder = re.sub(r"두\s*번째", "2", remainder)
    nums = re.findall(r"(?<![A-Z0-9])\d+[A-Z]*(?![A-Z0-9])", remainder)
    if len(nums) != 1:
        return None
    key = refs[0] + "." + nums[0]
    return key if verified.get(key) else None


def respond(question, verified, draft):
    key = resolve(question, verified)
    if not key:
        return {"mode": "abstain", "answer": None}
    canonical = f"{verified[key]} [{key}]"
    if draft.get("finish") == "stop" and draft.get("raw") == canonical:
        return {"mode": "model", "answer": canonical}
    return {"mode": "extract", "answer": canonical}
