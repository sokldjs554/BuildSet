"""Retain unresolved impact across exports for a single board and variant."""

from .revisions import PROPERTY_READS, READS, compare_uploads, evaluate, index, inputs


class RevisionLedger:
    def __init__(self, board, variant, revision, parts):
        self.scope = (board, variant)
        self.revision = revision
        self.history = {revision}
        self.pending = {}
        self.receipts = []
        self.parts = list(index(parts).values())
        self.reads = (
            PROPERTY_READS if any("population_note" in p for p in self.parts) else READS
        )
        self.cache = self._full(self.parts)

    def _full(self, parts):
        result = {}
        for part in parts:
            if part["path"].strip():
                snapshot = inputs(part)
                for k, fields in self.reads.items():
                    result[part["uuid"], k] = evaluate(fields, snapshot)
        return result

    def advance(self, parent, revision, parts):
        if parent != self.revision or not revision or revision in self.history:
            raise ValueError("revision must extend current tip")
        parts = list(parts)
        if any(
            ("population_note" in p) != ("population_note" in self.reads["bom"])
            for p in parts
        ):
            raise ValueError("inconsistent property tracking")
        old, new = index(self.parts), index(parts)
        changed = {
            u for u in old.keys() & new.keys() if old[u]["path"] != new[u]["path"]
        }
        diff = compare_uploads(
            [r for u, r in old.items() if u not in changed],
            [r for u, r in new.items() if u not in changed],
            reads=self.reads,
        )
        for u in sorted(changed):
            for side, row in (("before", old[u]), ("after", new[u])):
                diff["unlinked"].append(
                    dict(
                        side=side,
                        uuid=u,
                        ref=row["ref"],
                        line=row["start"],
                        reason="path_changed",
                    )
                )
        pending = self.pending.copy()
        cache = self.cache.copy()
        dirty = set()
        # An unmatched identifier cannot validate a previous binding.
        for item in diff["unlinked"]:
            uid = item["uuid"]
            for kind in READS:
                cache.pop((uid, kind), None)
                pending[(uid, kind)] = (revision, "unlinked", item["ref"])
        for row in diff["rows"]:
            for kind in row["ran"] + row["retired"]:
                key = (row["uuid"], kind)
                if kind in row["retired"]:
                    cache.pop(key, None)
                else:
                    cache[key] = row["checks"][kind]
                if key not in pending or pending[key][1] != "unlinked":
                    pending[key] = (revision, row["change"], row["ref"])
                dirty.add(key)
        blocked = {r["uuid"] for r in diff["unlinked"]}
        # Rebuild the current side of an identity break from scratch. No old result
        # is reused and the identity review remains open even on later snapshots.
        rebuilt = self._full([r for r in parts if r["uuid"] in blocked])
        cache.update(rebuilt)
        full = self._full(parts)
        if cache != full or not diff["matches_full"]:
            raise ValueError("selective replay diverged")
        self.history.add(revision)
        self.parts, self.revision, self.cache, self.pending = (
            parts,
            revision,
            cache,
            pending,
        )
        return dict(
            note_changes=[
                r["ref"] for r in diff["rows"] if "population_note" in r["changes"]
            ],
            counts=diff["counts"],
            quarantined=diff["unlinked"],
            full_equal=True,
            rebuilt=len(rebuilt),
            full_size=len(full),
            pair_only=len(dirty),
            pending=len(pending),
            carried_linked=sum(
                k not in dirty and v[1] != "unlinked" for k, v in pending.items()
            ),
            by_kind={k: sum(key[1] == k for key in pending) for k in READS},
        )

    def acknowledge(self, board, variant, revision, kind, digest, verified):
        """Record external per-UUID verification; no file is approved implicitly."""
        import re

        if (
            (board, variant) != self.scope
            or revision != self.revision
            or kind not in READS
        ):
            raise ValueError("wrong release scope")
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("invalid artifact digest")
        keys = {(uid, kind) for uid in verified}
        if not keys or any(
            k not in self.pending or self.pending[k][1] == "unlinked" for k in keys
        ):
            raise ValueError("missing or unresolved identity")
        self.receipts.append((self.scope, revision, kind, digest, sorted(keys)))
        for key in keys:
            del self.pending[key]
