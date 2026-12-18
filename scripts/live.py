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
        if b != p.read_bytes():
            raise SystemExit(f"Content mismatch for {p}")

# The host has its own source repository. Bind its release back to the app SHA.
import json
import subprocess
with urllib.request.urlopen(base + "/version.json", timeout=30) as r:
    deployed = json.load(r)["commit"]
expected = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
if deployed != expected:
    raise SystemExit(f"Deployment {deployed} differs from {expected}")
print("BuildSet", deployed)
