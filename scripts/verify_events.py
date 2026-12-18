"""Replay the pinned voltage case and split controls. No model training."""

import json
from pathlib import Path

from buildset.api import Run, execute, facts
from buildset.evaluation import Evaluation, evaluate


def measure():
    case = json.loads(Path("lab/cases/10.json").read_text())
    states = [
        {},
        {"supply": 2.2},
        {"supply": 1.8, "tolerance": 0.05},
        {"supply": 1.8, "tolerance": 0.06},
    ]
    observations = []
    for state in states:
        request = Run(state=state)
        report = execute(request)["voltage_event"]
        observations.append(
            dict(
                volts=request.state.supply, tolerance=request.state.tolerance, **report
            )
        )
    # The first observation uses the design annotation. Other rows are what-if probes.
    design = observations[0]
    group = dict(project="antmicro/artix-dc-scm", event=design["event"])
    observed = dict(**group, expected=case["refs"], predicted=design["conflicts"])
    # Split controls use real change IDs only to exercise the audit, not to fit a model.
    unrelated = dict(
        project="bitaxeorg/bonanzaDisplay", event=facts["sources"]["gfixpcb"]["sha256"]
    )
    leak = evaluate(Evaluation(train=[group], test=[observed]))
    separate = evaluate(Evaluation(train=[unrelated], test=[observed]))
    return dict(
        model_trained=False,
        design=design["event"],
        observations=observations,
        same_event_control=leak,
        separate_project_control=separate,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
