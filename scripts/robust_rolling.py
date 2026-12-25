"""Finite-scenario rolling transport, sharing native handover authority."""
from instance import require
from robust_transport import ROBUST_FIELDS, SCENARIO_FIELDS, scenario_instance, validate_robust, verify_robust
from rolling import ROLLING_FIELDS, POOL_FIELDS, validate_rolling, commitment_counts
from transport import ROOT, solve_model

ANCHOR_FIELDS=ROLLING_FIELDS-POOL_FIELDS
ROBUST_ROLLING_FIELDS=ROBUST_FIELDS|ANCHOR_FIELDS


def robust_base(data):
    return {k:data[k] for k in ROBUST_FIELDS}


def validate_robust_rolling(data):
    require(isinstance(data,dict) and set(data)==ROBUST_ROLLING_FIELDS,
            "invalid robust rolling instance fields")
    common=validate_robust(robust_base(data))
    validate_rolling(scenario_instance(common,0)|{k:data[k] for k in ANCHOR_FIELDS})
    end=data["cutover"]-1
    for field in SCENARIO_FIELDS:
        rows=common["scenario_"+field]
        for row in rows[1:]:
            if field.startswith("pool_"):
                require(all(a[:end]==b[:end] for a,b in zip(rows[0],row,strict=True)),
                        "scenario changes executed pool calendar")
            else:
                require(rows[0][:end]==row[:end],"scenario changes executed global calendar")
    return data


def verify_robust_rolling(data,solution):
    validate_robust_rolling(data)
    score=verify_robust(robust_base(data),solution)
    commitment_counts(data,solution)
    return score


def solve_robust_rolling(data,*,mzn="minizinc",solver="gecode",timeout=30):
    return solve_model(data,mzn=mzn,solver=solver,timeout=timeout,
                       model=ROOT/"models/robust_rolling.mzn",validator=validate_robust_rolling,
                       verifier=verify_robust_rolling)
