import importlib, inspect, sys, json
from pathlib import Path

names = "table units reading identity graph paths limits impact retrieval eval review".split()


def main(n):
    if not 1 <= n <= len(names):
        raise ValueError("invalid exercise")
    module = importlib.import_module("lab." + names[n - 1])
    case = Path(f"lab/cases/{n:02}.json").read_text()
    answers = {
        k: fn(json.loads(case))
        for k, fn in inspect.getmembers(module, inspect.isfunction)
        if fn.__module__ == module.__name__
    }
    print(json.dumps(answers, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(int(sys.argv[1]))
