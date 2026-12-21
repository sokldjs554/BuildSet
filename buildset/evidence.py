"""Read-only evidence graph. BM25 + local low-rank vector baseline + bounded citation expansion."""

from collections import defaultdict
from .applicability import resolve_device
import numpy as np
from rank_bm25 import BM25Okapi
import re


# Strip a trailing Korean particle only from complete alphanumeric part IDs.
_PARTICLE = re.compile(
    r"^([a-z]+[0-9][a-z0-9]*)(?:의|은|는|이|가|을|를|과|와|도|에|에서|으로|로|만)$"
)


def tokenize(s):
    words = re.findall(r"[\w.]+|[Ωμ]", s.lower().replace("_", " "))
    return [_PARTICLE.sub(r"\1", word) for word in words]


class Corpus:
    def __init__(self, documents):
        self.docs = documents
        self.ids = list(self.docs)
        self.bag = [tokenize(d["text"]) for d in self.docs.values()]
        self.bm = BM25Okapi(self.bag)
        self.vocab = sorted(set(sum(self.bag, [])))
        x = np.array([self.vector(row) for row in self.bag])
        self.projection = np.linalg.svd(x, full_matrices=False)[2][:10].T
        self.dense = x @ self.projection

    def vector(self, words):
        return np.array([words.count(v) for v in self.vocab], float)

    def scores(self, words):
        sparse = self.bm.get_scores(words)
        query = self.vector(words) @ self.projection
        dense = (self.dense @ query) / (
            np.linalg.norm(self.dense, axis=1) * np.linalg.norm(query) + 1e-10
        )
        return sparse, dense


class Index(Corpus):
    def __init__(self, f):
        self.docs = {}
        self.edges = defaultdict(set)

        def doc(key, text, src, anchor, links=()):
            self.docs[key] = dict(id=key, text=text, doc=src, anchor=anchor)
            for other in links:
                self.edges[key].add(other)
                self.edges[other].add(key)

        s = f["scope"]
        spec = s["source"]
        applicable = resolve_device(f)["status"] == "matched"
        if applicable:
            doc(
                "pull-spec",
                s["device"] + " pullup external 풀업 규격 " + spec["rows"][0]["quote"],
                spec["doc"],
                "page=" + str(spec["page"]),
            )
        for ref, o in f["parts"].items():
            p = o["board"]
            nets = [a["net"] for a in p["pads"]]
            relations = []
            if ref in s["pulls"] and any(
                a["net"] in nets and a["net"] != s["rail"]
                for a in f["parts"][s["driver"]]["board"]["pads"]
            ):
                relations = [s["driver"]]
                if applicable:
                    relations.append("pull-spec")
            if ref == s["filter"]:
                relations = ["notice"]
            doc(
                ref,
                " ".join([ref, str(p["value"] or ""), *nets]),
                "gateAkicad_pcb",
                "L" + str(p["start"]),
                relations,
            )
        doc(
            "notice",
            f"{s['filter']} 출하 수정 공지 before {f['shipping']['before']} {f['shipping']['fix']} Ω",
            "gateAtxt",
            "L1-L3",
        )
        # These records share the current design scope, including its bound PDF.
        for item in self.docs.values():
            item.update(tenant="local", project=f["project"])
        v = f["voltage"]
        for l in v["source"]["rows"]:
            doc(
                l["kind"],
                v["mpn"] + " " + l["kind"] + " " + l["quote"],
                "z1",
                "page=" + str(v["source"]["page"]),
            )
        for id, p in v["pins"].items():
            for pin in p["pads"]:
                if pin["role"] == "VCC":
                    doc(
                        "flash-" + id,
                        f"{id} {p['mpn']} {pin['net']} VCC {v['nominal']} V 공급 전압",
                        "z2",
                        "L" + str(pin["line"]),
                        ["operating", "absolute"],
                    )
        for k, p in zip(["gg2pcb", "gfixpcb"], f["revision"]):
            doc(
                k,
                " ".join([p["ref"], p["package"], str(p["at"])]),
                k,
                "L" + str(p["start"]),
                ["gg2pcb"] if k == "gfixpcb" else [],
            )
        super().__init__(self.docs)

    def search(self, q, method="hybrid", graph=True, k=5, rerank=True, preserve=True):
        words = tokenize(q)
        if not set(words).intersection(self.vocab):
            return dict(answer="근거 부족", hits=[])
        sparse, dense = self.scores(words)
        score = {
            "bm25": sparse,
            "dense": dense,
            "hybrid": sparse / (np.abs(sparse).max() + 1e-8) + dense,
        }[method]
        tokens = {w for w in words if any(ch.isdigit() for ch in w)}
        if rerank:
            score = score + np.array(
                [2 * len(tokens.intersection(t)) for t in self.bag]
            )
        order = [self.ids[i] for i in np.argsort(-score, kind="stable") if score[i] > 0]
        if graph and order:
            first = order[0]
            explicit = (
                [item for item in order if item.lower() in tokens] if preserve else []
            )
            order = list(
                dict.fromkeys([*explicit, first, *sorted(self.edges[first]), *order])
            )
        hits = [self.docs[i] for i in order[:k]]
        return dict(
            answer=" · ".join("[" + h["id"] + "] " + h["text"] for h in hits[:3])
            or "근거 부족",
            hits=hits,
        )
