"""Compare the deployed static files with a specific, trusted build without exposing uploads."""

from pathlib import Path
import hashlib, urllib.request, sys

base = sys.argv[1].rstrip("/")
for p in sorted(Path("web").glob("*")):
    url = base + "/" + ("" if p.name == "index.html" else p.name)
    with urllib.request.urlopen(url, timeout=30) as r:
        b = r.read()
        print(
            p.name,
            r.status,
            r.headers.get("content-type"),
            len(b),
            hashlib.sha256(b).hexdigest(),
            flush=True,
        )
        assert b == p.read_bytes(), p
