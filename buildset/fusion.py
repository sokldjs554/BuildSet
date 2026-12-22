"""Rank scoped candidates, then check applicability of the selected evidence."""

import re
import numpy as np
from lab import retrieval
from lab.paths import trace_path
from .applicability import resolve_device
from .evidence import Corpus, tokenize
from lab.paths import trace_path
from .applicability import resolve_device
from .terminals import (
    logical_terminals,
    index_terminals_by_net,
)







def pull_paths(facts):
    """A direct signal path, supply branch and matching driver are all required."""
    s = facts["scope"]
    driver, connector = s["driver"], s["connector"]
    parts = facts["parts"]

    if resolve_device(facts)["status"] != "matched":
        return {}

    pads = {
        key: parts[key]["board"]["pads"]
        for key in (driver, connector, *s["pulls"])
    }

    driver_terminals = logical_terminals(pads[driver])
    connector_terminals = logical_terminals(pads[connector])

    excluded_nets = {s["rail"]}

    driver_index = index_terminals_by_net(
        driver_terminals, excluded_nets
    )
    connector_index = index_terminals_by_net(
        connector_terminals, excluded_nets
    )

    paths = {}

    for net, driver_pins in driver_index.items():
        connector_pins = connector_index.get(net, [])

        for a_pin in driver_pins:
            for b_pin in connector_pins:
                path = trace_path(
                    dict(
                        pads=pads,
                        start=[driver, a_pin],
                        target=[connector, b_pin],
                        stop=[s["rail"]],
                    )
                )

                for ref in path["branches"]:
                    if ref in s["pulls"]:
                        paths.setdefault(ref, []).append(path["path"])

    return {
        ref: matches[0]
        for ref, matches in paths.items()
        if len(matches) == 1
    }
























class BoardSearch(Corpus):
    def __init__(self, facts, index, tenant="local"):
        self.project = facts["project"]
        self.revision = self.project.split("_Rev_")[-1].casefold()
        self.references = {ref.casefold(): ref for ref in facts["parts"]}
        self.pulls = set(facts["scope"]["pulls"])
        self.paths = pull_paths(facts)
        self.support = {ref: "pull-spec" for ref in self.paths}
        self.support[facts["scope"]["filter"]] = "notice"
        # Exclude unbound documents before either the BM25 statistics or the SVD.
        docs = {
            key: doc
            for key, doc in index.docs.items()
            if doc.get("tenant") == tenant
            and doc.get("project") == self.project
            and doc.get("id") == key
        }
        if resolve_device(facts)["status"] != "matched":
            docs.pop("pull-spec", None)
        if not docs:
            raise ValueError("no evidence for that scope")
        if not {facts["scope"]["driver"], facts["scope"]["connector"]} <= docs.keys():
            self.paths.clear()
            for ref in self.pulls:
                self.support.pop(ref, None)
        super().__init__(docs)

    def search(self, q, graph=True, scope=None):
        def empty(reason):
            return dict(
                answer="근거 부족", hits=[], reason=reason, project=self.project
            )

        revisions = re.findall(
            r"(?<![a-z0-9])(?:revision[ ._-]+|rev[ ._-]+|rev(?=[a-z0-9](?![a-z])))([a-z0-9]+)",
            q.casefold(),
        )
        if scope not in (None, self.project, "Rev " + self.revision.upper()) or any(
            v != self.revision for v in revisions
        ):
            return empty("scope")
        q = q.strip().rstrip(".")
        words = tokenize(q)
        # Keep numeric part boundaries even for Korean queries.
        refs = list(
            dict.fromkeys(self.references[w] for w in words if w in self.references)
        )
        prefixes = {re.sub(r"[0-9]+$", "", ref) for ref in self.references}
        for match in re.finditer(r"(?<![a-z0-9])([a-z]+)[0-9]+", q.casefold()):
            if match[1] not in prefixes:
                continue
            if (
                match[0] not in self.references
                or q[match.start() - 1 : match.start()] in {"_", ".", "-"}
                or q[match.end() : match.end() + 1] in {"_", ".", "-"}
                or match[0] not in words
            ):
                return empty("unknown_ref")
        if any(ref not in self.docs for ref in refs):
            return empty("unknown_ref")
        if not set(words).intersection(self.vocab):
            return empty("no_match")
        sparse, dense = self.scores(words)

        def ranking(score):
            return [
                self.ids[i]
                for i in np.argsort(-score, kind="stable")
                if score[i] > 1e-10
            ]

        case = dict(
            query=q, scope=self.project, sparse=ranking(sparse), dense=ranking(dense)
        )
        first = retrieval.fuse_ranks(case)
        selected = retrieval.rank_evidence(case)
        chosen = selected
        path = []
        reason = None
        if graph and refs:
            if len(refs) > 2:
                return empty("budget")
            # A nearby component is not evidence for a specific designator.
            chosen = [key for key in selected if key in refs]
            if set(chosen) != set(refs):
                return empty("missing_reference")
            if len(refs) == 1:
                ref = refs[0]
                support = self.support.get(ref)
                if support in self.docs:
                    chosen.append(support)
                    path = self.paths.get(ref, [])
                elif ref in self.pulls:
                    reason = "unverified_link"
            elif self.pulls.intersection(refs):
                reason = "budget"
        hits = [self.docs[key] for key in chosen]
        return dict(
            answer=" · ".join("[" + h["id"] + "] " + h["text"] for h in hits)
            or "근거 부족",
            hits=hits,
            project=self.project,
            reason=reason,
            path=path,
            fusion=dict(
                top=first, ranked=selected, sparse=case["sparse"], dense=case["dense"]
            ),
        )
