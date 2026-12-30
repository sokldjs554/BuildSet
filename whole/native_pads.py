"""Run in KiCad's Python. This script does not use the BuildSet parser."""
import json
import sys
from pathlib import Path
import pcbnew

board=pcbnew.LoadBoard(sys.argv[1])
observed={}
for fp in board.GetFootprints():
    for pad in fp.Pads():
        uid=pad.m_Uuid.AsString()
        if uid in observed:
            raise ValueError("duplicate native pad UUID")
        observed[uid]=[fp.GetReference(),pad.GetNumber(),pad.GetNetname() or None]
Path(sys.argv[2]).write_text(json.dumps(observed,sort_keys=True,ensure_ascii=False),encoding="utf8")
# Coordinates are only for the inspection map. They never supply the schematic answer.
xy={pad.m_Uuid.AsString(): [round(pcbnew.ToMM(pad.GetPosition().x),6),
                           round(pcbnew.ToMM(pad.GetPosition().y),6)] for pad in board.GetPads()}
Path(sys.argv[2]).with_name("xy.json").write_text(json.dumps(xy,sort_keys=True),encoding="utf8")
