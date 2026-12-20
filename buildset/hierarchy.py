"""Resolve each sheet occurrence against PCB path, reference and project."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import PurePosixPath
import re
from .adapters import native, forms


def resolve(project, files):
    """files is an in-memory mapping. Sheet properties never cause filesystem reads."""

    def clean(name):
        if (
            not name
            or any(x in ("", ".", "..") for x in name.split("/"))
            or "\\" in name
            or name.startswith("/")
        ):
            raise ValueError("unsafe sheet name")
        return name

    clean(project)
    if len(files) > 128 or sum(len(x) for x in files.values()) > 50 * 1024 * 1024:
        raise ValueError("project exceeds upload limit")
    root = project + ".kicad_sch"
    board = project + ".kicad_pcb"
    pcb = native(files[board].decode("utf-8-sig"), "pcb")["objects"]
    paths = defaultdict(list)
    docs = {}
    seen = set()
    budget = 0

    def visit(name, trail, parents):
        nonlocal budget
        if name in parents or len(trail) > 24 or len(seen) >= 512 or trail in seen:
            raise ValueError("cycle, repeated sheet identity or limit")
        seen.add(trail)
        if name not in docs:
            raw = files[clean(name)].decode("utf-8-sig")
            docs[name] = (native(raw, "sch"), list(forms(raw, {"sheet"})))
        sch, sheets = docs[name]
        if not sch["root"]:
            raise ValueError("missing root uuid")
        prefix = "/" + "/".join((docs[root][0]["root"], *trail))
        for obj in sch["objects"]:
            budget += 1 + len(obj["instances"])
            if budget > 500000:
                raise ValueError("project expansion limit")
            if not obj["uuid"]:
                continue
            path = "/" + "/".join((*trail, obj["uuid"]))
            for inst in obj["instances"]:
                if inst["path"] == prefix and inst["project"] == project:
                    paths[path].append(
                        dict(
                            file=name,
                            line=obj["start"],
                            ref=inst["ref"],
                            value=obj["value"],
                            dnp=obj["dnp"],
                        )
                    )
        for sheet in sheets:
            sub = [
                p[2]
                for p in sheet.children("property")
                if p[1].casefold().replace(" ", "") == "sheetfile"
            ]
            if len(sub) != 1 or not sheet.value("uuid"):
                raise ValueError("ambiguous sheet")
            visit(
                str(PurePosixPath(name).parent / clean(sub[0])),
                trail + (sheet.value("uuid"),),
                parents | {name},
            )

    visit(root, (), set())
    counts = [Counter(r[k] for r in pcb) for k in ("ref", "path", "uuid")]
    results = []
    for part in pcb:
        ref, path = part["ref"], part["path"]
        hits = paths.get(path, [])
        reason = None
        if not all(
            part[k] and c[part[k]] == 1 for k, c in zip(("ref", "path", "uuid"), counts)
        ):
            reason = "missing_or_duplicate_pcb_identity"
        elif len(hits) != 1:
            reason = "ambiguous_or_missing_instance"
        elif hits[0]["ref"] != ref:
            reason = "reference_conflict"
        nets = sorted({p["net"] for p in part["pads"] if p["net"]})
        results.append(
            dict(
                ref=ref,
                path=path,
                pcb_line=part["start"],
                uuid=part["uuid"],
                nets=nets,
                source=None if reason else hits[0],
                review=reason,
            )
        )
    return dict(
        project=project,
        sheets=len(seen),
        sources={k: sha256(files[k]).hexdigest() for k in sorted({*docs, board})},
        parts=results,
    )


def exact_candidate(query, refs):
    # Exact, single reference only. Do not silently resolve multiple designators.
    tokens = set(
        re.findall(
            r"(?<![A-Za-z0-9_])[A-Za-z_]+[0-9]+[A-Za-z0-9_]*(?![A-Za-z0-9_])",
            query.upper(),
        )
    )
    anchors = [r for r in refs if r.upper() in tokens]
    return anchors[0] if len(tokens) == len(anchors) == 1 else None


def evidence(report, query):
    """An exact ref seeds the graph. Separate board observations from cross-document claims."""
    parts = report["parts"]
    anchor = exact_candidate(query, [p["ref"] for p in parts])
    anchors = [p for p in parts if p["ref"] == anchor]
    if len(anchors) != 1 or anchors[0]["review"] == "missing_or_duplicate_pcb_identity":
        return {"decision": "review", "links": []}
    a = anchors[0]
    nets = set(a["nets"])
    links = []
    for p in parts:
        if p is a:
            continue
        for n in sorted(nets.intersection(p["nets"])):
            links.append(
                dict(
                    net=n,
                    ref=p["ref"],
                    line=p["pcb_line"],
                    source=p["source"],
                    review=p["review"],
                )
            )
    return dict(
        decision="review"
        if a["review"] or not nets or any(r["review"] for r in links)
        else "observed",
        anchor=a,
        links=links,
        board_observation=sorted({r["ref"] for r in links if r["ref"]}),
        scope="pcb_only"
        if a["review"] or any(r["review"] for r in links)
        else "linked",
    )
