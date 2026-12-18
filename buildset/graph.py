"""Serializable inspection graph. Identity decisions are inputs, not global ref joins."""

from .production import summarize


def materialize(facts):
    nodes = {}
    edges = []

    def node(kind, scope, local, **attrs):
        key = f"{scope}:{kind}:{local}"
        nodes[key] = dict(id=key, type=kind, scope=scope, **attrs)
        return key

    def edge(a, relation, b, **evidence):
        edges.append(dict(source=a, relation=relation, target=b, **evidence))

    docs = {k: node("Artifact", "sources", k, **v) for k, v in facts["sources"].items()}
    for version, parts, k in [
        (
            facts["project"],
            {ref: v["board"] for ref, v in facts["parts"].items()},
            "gateAkicad_pcb",
        ),
        ("artix/b9856f7", facts["voltage"]["pins"], "z2"),
    ]:
        for ref, p in parts.items():
            location = node(
                "Footprint", version, p["uuid"], ref=ref, value=p["value"], mpn=p["mpn"]
            )
            edge(location, "observed_in", docs[k], line=p["atLine"])
            if k == "gateAkicad_pcb":
                s = facts["parts"][ref]["symbol"]
                symbol = node("Symbol", version, s["uuid"], field=s["ref"])
                edge(location, "implements", symbol, path=p["path"])
                edge(symbol, "observed_in", docs["gateAkicad_sch"], line=s["start"])
            for i, pad in enumerate(p["pads"]):
                pin = node(
                    "Pad",
                    version,
                    p["uuid"] + "/" + str(i),
                    pin=pad["pin"],
                    role=pad["role"],
                )
                edge(location, "has_pad", pin)
                edge(
                    pin,
                    "on_net",
                    node("Net", version, pad["net"], name=pad["net"]),
                    document=docs[k],
                    line=pad["line"],
                )
    for scope, src in (
        ("supply", facts["voltage"]["source"]),
        ("resistance", facts["scope"]["source"]),
    ):
        for row in src["rows"]:
            edge(
                node("Constraint", scope, row["kind"], **{"observation": row}),
                "observed_in",
                docs[src["doc"]],
                page=src["page"],
                boxes=src["boxes"],
            )
    lineage = summarize(facts["origins"])
    for origin, members in lineage["groups"].items():
        target = docs.get(origin) or node("Export", "production", origin, name=origin)
        for key in members:
            edge(docs[key], "derived_from", target)
    edge(docs["gfixpcb"], "supersedes", docs["gg2pcb"])
    edge(
        docs["gateAtxt"],
        "applies_to",
        docs["gateAkicad_pcb"],
        shipped_before=facts["shipping"]["before"],
    )
    return dict(nodes=list(nodes.values()), edges=edges, lineage=lineage)
