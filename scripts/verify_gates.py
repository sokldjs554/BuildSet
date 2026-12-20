"""Follow-up regression on previously opened designs. Not a new blind split."""

import json
from collections import defaultdict
from xml.etree import ElementTree as ET

from buildset.gates import channels
from buildset.workbench import bundle
from scripts.transfer import manifest, read


def measure():
    result = {}
    for k in sorted(p[:-4] for p in manifest if p.endswith(".sch")):
        pcb = bundle()["boards"][k]
        sch = ET.fromstring(read(k + ".sch", False))
        bygate = defaultdict(set)
        for net in sch.findall(".//sheet/nets/net"):
            for p in net.iter("pinref"):
                name = p.get("part")
                if name.startswith("R") and name[1:].isdigit():
                    bygate[name, p.get("gate")].add((p.get("pin"), net.get("name")))
        out = dict(total=0, all_pads=0, gate=0, abstained=0, exceptions=[])
        for (ref, gate), contacts in bygate.items():
            nets = [n for pin, n in sorted(contacts)]
            if len(nets) != 2 or len(set(nets)) != 2:
                out["exceptions"].append(
                    dict(ref=ref, gate=gate, nets=nets, reason="not two distinct nets")
                )
                continue
            for here, other in [nets, nets[::-1]]:
                out["total"] += 1
                mates = {p["net"] for p in pcb["pads"].get(ref, []) if p["net"] != here}
                out["all_pads"] += mates == {other}
                found = channels(pcb, here, ref)
                selected = [p["net"] for p in found or [] if p["gate"] == gate]
                out["gate"] += selected == [other]
                out["abstained"] += not selected
                if selected != [other]:
                    out["exceptions"].append(
                        dict(ref=ref, gate=gate, nets=nets, found=selected)
                    )
        result[k] = out
    return result


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
