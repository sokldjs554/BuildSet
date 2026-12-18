"""Compare the public browser adapters to the Python API on shared fields."""
from itertools import product
from pathlib import Path
import json
import subprocess

from fastapi.testclient import TestClient
from buildset.api import app

NODE = """
import {evaluate, assess} from './web/portable.mjs'
import {defaults} from './web/engine.mjs'
import {readFileSync} from 'node:fs'
const facts=JSON.parse(readFileSync('web/facts.json'))
const {states,resistors}=JSON.parse(readFileSync(0))
const cache=new Map()
console.log(JSON.stringify({
 rows:states.map(s=>{
  const state={...defaults(facts),...s}
  const row=evaluate(facts,state,cache)
  const full=evaluate(facts,state,new Map())
  if(JSON.stringify({...row,ran:[]})!==JSON.stringify({...full,ran:[]}))throw Error('stale cache')
  return row
 }),
 guards:resistors.map(r=>assess(r.quote,r.notation))
}))
"""


def verify():
    states = [
        dict(supply=v, tolerance=t, mount={"R27": mounted}, ohms={"R26": ohms})
        for (v, t), (mounted, ohms) in product(
            [(1.7, 0), (1.8, .05), (1.8, .06), (1.95, 0), (1.95000001, 0),
             (2.2, 0), (2.5, 0), (3.3, 0), (1.875, .04), (1.7000005, 0)],
            [("unknown", 49999), ("off", 50000), ("on", 50001)],
        )
    ]
    resistors = [
        dict(quote=op + " 50 kΩ", notation=value)
        for op, value in product(
            ["higher than", "at least", "≤", "<"],
            ["50k", "2k2", "0.05 MΩ", "50 mΩ", "50 V", "2.2k/R0402",
             "56k/2%", "50000", "50000.000000000001 Ω", "49K999", "1e3 Ω", "0R"],
        )
    ]
    output = json.loads(subprocess.run(
        ["node", "--input-type=module", "-e", NODE],
        input=json.dumps(dict(states=states, resistors=resistors)),
        text=True, capture_output=True, check=True,
    ).stdout)
    with TestClient(app) as client:
        for state, actual in zip(states, output["rows"], strict=True):
            expected = client.post("/api/check", json={"state": state}).raise_for_status().json()
            # Align the two extra coverage fields in the browser. Execution plans differ for cold/warm caches.
            expected["results"]["fab"]["impact"].update(coverage="complete", unlinked=[])
            for key in ("results", "todo", "voltage_event", "conflicts"):
                assert actual[key] == expected[key], (state, key)
        for row, actual in zip(resistors, output["guards"], strict=True):
            expected = client.post("/api/resistance", json=row).raise_for_status().json()
            assert actual == expected, (row, actual, expected)
    return {"shared_results": len(states), "incremental_vs_full": len(states),
            "resistance_results": len(resistors)}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
