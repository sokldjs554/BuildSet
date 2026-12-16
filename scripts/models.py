"""Optional open-weight models for local-only evaluation. Downloads weights, no remote inference."""

import urllib.request, json, concurrent.futures, shutil
from pathlib import Path

repos = {
    "vision": (
        "HuggingFaceTB/SmolVLM-256M-Instruct",
        "d039ab0d4b9311b617e8ffec1d06c8464364aeb3",
    ),
    "dense": (
        "sentence-transformers/all-MiniLM-L6-v2",
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    ),
    "cross": (
        "cross-encoder/ms-marco-MiniLM-L-6-v2",
        "233902d25c440f23af6f7d6e94d2946bac0bee0a",
    ),
}


def fetch(item):
    key, (repo, sha) = item
    d = Path("raw/models") / key
    d.mkdir(parents=True, exist_ok=True)
    for f in json.load(
        urllib.request.urlopen("https://huggingface.co/api/models/" + repo)
    )["siblings"]:
        name = f["rfilename"]
        if "/" in name or not name.endswith((".json", ".txt", ".safetensors")):
            continue
        path = d / name
        if path.exists():
            continue
        try:
            with (
                urllib.request.urlopen(
                    "https://huggingface.co/" + repo + "/resolve/" + sha + "/" + name,
                    timeout=80,
                ) as r,
                path.with_suffix(".part").open("wb") as out,
            ):
                shutil.copyfileobj(r, out)
            path.with_suffix(".part").rename(path)
            print(key, name, path.stat().st_size, flush=True)
        except Exception as e:
            print(key, name, str(e)[:50], flush=True)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, repos.items()))
