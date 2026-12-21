"""Keep source grouping separate from per-reference production comparisons."""

from collections import defaultdict
import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path
import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from lab.graph import group_lineage, validate_edges
from .adapters import bom as parse_bom, native


Label = Annotated[str, StringConstraints(min_length=1, max_length=160)]
Tag = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Lineage(Strict):
    origins: dict[Label, Label] = Field(max_length=20000)
    edges: list[tuple[Label, Label]] = Field(max_length=40000)


class Source(Strict):
    project: Tag
    revision: Tag
    variant: Tag
    origin: Tag | None = None


class Binding(Strict):
    bom: Source
    placement: Source
    previous: Source | None = None
    pcb: Source | None = None


def summarize(origins, edges=()):
    case = dict(origins=origins, edges=edges)
    valid = validate_edges(case)
    grouped = defaultdict(list)
    if valid:
        for document, origin in sorted(origins.items()):
            grouped[origin].append(document)
    return dict(
        valid=valid,
        document_count=len(origins),
        source_count=group_lineage(case) if valid else None,
        groups=dict(grouped),
    )


def compare_pair(bom, placement, origins):
    """The origin namespace is scoped to the declared BOM and placement pair."""
    count = (
        group_lineage(dict(origins=origins, edges=[]))
        if set(origins) == {"bom", "placement"}
        else None
    )
    dnp = {ref for ref, item in bom.items() if item.get("dnp") == "DNP"}
    expected = set(bom) - dnp
    missing = expected - placement.keys()
    extra = placement.keys() - expected
    issues = []
    coverage = {"value": 0, "package": 0}

    def issue(ref, reason, before=None, after=None):
        issues.append(
            dict(
                ref=ref,
                reason=reason,
                bom_line=bom.get(ref, {}).get("line"),
                placement_line=placement.get(ref, {}).get("line"),
                bom_value=before,
                placement_value=after,
            )
        )

    for ref in sorted(expected | placement.keys()):
        if ref in missing:
            issue(ref, "missing")
        elif ref in extra:
            issue(ref, "dnp_placed" if ref in dnp else "extra")
        else:
            for field in coverage:
                a = (bom[ref].get(field) or "").strip()
                b = (placement[ref].get(field) or "").strip()
                if a and b:
                    coverage[field] += 1
                    if a != b:
                        issue(ref, field, a, b)
    return dict(
        status="review" if issues or count is None else "match",
        count=len(expected),
        placed=len(placement),
        missing=sorted(missing),
        extra=sorted(extra),
        dnp=sorted(dnp),
        issues=issues,
        coverage=coverage,
        source_count=count,
        origins=origins,
        # Historical API field. Counts declared direct sources only.
        independent=count,
    )


def pinned(facts):
    origins = facts["origins"]
    valid = validate_edges(dict(origins=origins, edges=[]))
    reports = {}
    for pair in facts["production_pairs"]:
        a, b = pair["bom"], pair["placement"]
        group = {"bom": origins.get(a), "placement": origins.get(b)} if valid else {}
        reports[a] = compare_pair(facts["outputs"][a], facts["outputs"][b], group)
    return reports


def _csv(content, *, placement):
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text), strict=True)
    headers = reader.fieldnames or []
    refs = [
        k
        for k in headers
        if k.lower()
        in ("ref", "reference", "references", "parts", "refdes", "designator")
    ]
    if len(refs) != 1 or len(set(headers)) != len(headers):
        raise ValueError("expected one reference column")
    if any(h.strip().lower() == "dnp" and h != "DNP" for h in headers):
        raise ValueError("use the DNP column")
    quantity = [h for h in headers if h.strip().lower() in {"qty", "quantity", "qnty", "count"}]
    if not placement and len(quantity) > 1:
        raise ValueError("ambiguous quantity column")
    problems = []
    quantities = {}
    for row in reader:
        if None in row or None in row.values() or not re.search(r"[^,;\s]", row[refs[0]]):
            raise ValueError("invalid CSV row")
        if row.get("DNP", "") not in ("", "NO", "DNP") or (
            placement and row.get("DNP") == "DNP"
        ):
            raise ValueError("unsupported population flag")
        if quantity and not placement:
            declared = row[quantity[0]].strip()
            if len(declared) > 100:
                raise ValueError("invalid quantity length")
            quantities[reader.line_num] = declared
            names = [r for r in re.split(r"[,;\s]+", row[refs[0]]) if r]
            if not names:
                raise ValueError("empty reference list")
            # This is design quantity per group, including DNP references.
            if not re.fullmatch(r"[0-9]{1,12}(?:\.0+)?", declared) or int(declared.split(".")[0]) != len(names):
                problems.append(dict(
                    ref=row[refs[0]], reason="quantity", bom_line=reader.line_num,
                    placement_line=None, bom_value=declared, placement_value=str(len(names)),
                ))
    parsed = parse_bom(text)
    if not placement and not parsed:
        raise ValueError("empty BOM")
    if quantities:
        for item in parsed.values():
            item["qty"] = quantities[item["line"]]
    return parsed, problems


def inspect_bom(content):
    """Keep counts per original row, even when the caller has no placement file."""
    try:
        rows, issues = _csv(content, placement=False)
    except csv.Error as exc:
        raise ValueError("invalid BOM CSV") from exc
    provided = "qty" in next(iter(rows.values()))
    return rows, dict(
        quantity_status="review" if issues else "match" if provided else "not_provided",
        quantity_issues=issues,
        basis="design_references_including_dnp",
    )


def compare_files(binding, files):
    scope = binding.bom.model_dump(exclude={"origin"})
    if scope != binding.placement.model_dump(exclude={"origin"}):
        raise ScopeMismatch()
    sources = binding.model_dump(exclude_none=True)
    if set(sources) != set(files):
        raise ValueError("file and source declarations differ")
    for name in ("previous", "pcb"):
        source = getattr(binding, name)
        if source is None:
            continue
        if (source.project != binding.bom.project or source.variant != binding.bom.variant
                or (source.revision == binding.bom.revision) != (name == "pcb")):
            raise ScopeMismatch()
    origins = {key: getattr(binding, key).origin for key in ("bom", "placement")}
    previous = _csv(files["previous"], placement=False)[0] if "previous" in files else None
    pcb = None
    if "pcb" in files:
        rows = native(files["pcb"].decode("utf-8-sig"), "pcb")["objects"]
        if not rows or not any(row["ref"] for row in rows):
            raise ValueError("no PCB references")
        pcb = [dict(ref=r["ref"], start=r["start"]) for r in rows]
    bom, problems = _csv(files["bom"], placement=False)
    pos, _ = _csv(files["placement"], placement=True)
    report = compare_pair(bom, pos, origins)
    if pcb is not None and not any(r["ref"] in bom for r in pcb):
        raise ScopeMismatch()
    report["sources"] = sources
    report["traces"] = []
    report["reviews"] = []
    report["basis"] = "design_references_including_dnp"
    if problems:
        report["issues"].extend(problems)
        report["status"] = "review"
        # Share one evidence/review rule set with the static app. User data goes
        # through stdin only. A failed trace must not become an empty verdict.
        payload = dict(bom=bom, pos=pos, previous=previous, pcb=pcb,
                       issues=report["issues"], sourceCount=report["source_count"])
        try:
            run = subprocess.run(
                ["node", str(Path(__file__).resolve().parents[1] / "scripts/trace.mjs")],
                input=json.dumps(payload), text=True, capture_output=True,
                timeout=12, check=True,
            )
            report.update(json.loads(run.stdout))
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
            raise TraceUnavailable() from exc
    return dict(
        **report,
        scope=scope,
        sha256={name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    )


class ScopeMismatch(ValueError):
    pass


class TraceUnavailable(RuntimeError):
    pass
