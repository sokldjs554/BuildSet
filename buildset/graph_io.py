"""Versioned transport. A digest detects accidental changes, not authorship."""

import hashlib
import json

from .builder import GraphBuilder, KnowledgeGraph
from .ontology import NODE_LIST_ADAPTER

SCHEMA = "buildset.knowledge-graph/1"
ID_RULE = "buildset.node.v1"


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON member")
        result[k] = v
    return result


def decode(data):
    def invalid(_):
        raise ValueError("non-finite JSON value")

    return json.loads(data, object_pairs_hook=_unique, parse_constant=invalid)


def envelope(graph):
    if type(graph) is not KnowledgeGraph:
        raise TypeError("validated KnowledgeGraph required")
    body = dict(
        schema=SCHEMA,
        id_rule=ID_RULE,
        nodes=[n.model_dump(mode="json") for n in graph.iter_nodes()],
        edges=[list(e) for e in graph.iter_edges()],
    )
    return dict(body, sha256=digest(body))


def restore(doc):
    if type(doc) is not dict or set(doc) != {
        "schema",
        "id_rule",
        "nodes",
        "edges",
        "sha256",
    }:
        raise ValueError("invalid graph envelope")
    if doc["schema"] != SCHEMA or doc["id_rule"] != ID_RULE:
        raise ValueError("unsupported graph or ID rule")
    body = {k: v for k, v in doc.items() if k != "sha256"}
    if digest(body) != doc["sha256"]:
        raise ValueError("graph digest mismatch")
    edges = doc["edges"]
    if type(edges) is not list or any(type(e) is not list for e in edges):
        raise ValueError("invalid edges")
    # Strict JSON mode understands tuple fields represented by arrays.
    nodes = NODE_LIST_ADAPTER.validate_json(canonical(doc["nodes"]), strict=True)
    builder = GraphBuilder()
    summary = builder.add_nodes(nodes)
    if summary.created != len(nodes):
        raise ValueError("duplicate node in graph")
    graph = builder.build(edges=tuple(tuple(e) for e in edges))
    if envelope(graph)["sha256"] != doc["sha256"]:
        raise ValueError("non-canonical graph data")
    return graph


def dumps(graph):
    return canonical(envelope(graph)).decode()


def loads(data):
    return restore(decode(data))
