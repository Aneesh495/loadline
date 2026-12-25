"""Offline controlled tariff comparison; never dispatches or alters compute."""
from __future__ import annotations

from instance import require,validate
from transport import solve


def compare(baseline,alternative,**options):
    validate(baseline)
    validate(alternative)
    require(all(baseline[key]==alternative[key] for key in baseline if key!="tariff"),
            "paired sensitivity may change only tariff")
    base=solve(baseline,**options)
    alt=solve(alternative,**options)
    # Tariffs affect the objective, not feasibility. Contradictory answers
    # cannot just be reported as two apparently comparable plans.
    require(base["status"]==alt["status"],"solver feasibility disagrees under tariff-only perturbation")
    if base["status"]=="infeasible":
        return {"status":"infeasible"}
    first,second=base["solution"],alt["solution"]
    repriced=sum(a*b for a,b in zip(first["load"],alternative["tariff"],strict=True))
    reverse=sum(a*b for a,b in zip(second["load"],baseline["tariff"],strict=True))
    require((second["charge"],second["makespan"]) <= (repriced,first["makespan"])
            and (first["charge"],first["makespan"]) <= (reverse,second["makespan"]),
            "reported optimum worse than available feasible witness")
    return {"status":"optimal","baseline":first,"alternative":second,
            "baseline_at_alternative_tariff":repriced,
            "alternative_at_baseline_tariff":reverse,
            "modeled_charge_reduction":repriced-second["charge"],
            "interpretation":"modeled charge difference, not measured energy or real savings"}
