# Loadline v0.2.0-preview

The declaration targets a new release version without moving existing tags. The prior
v0.1.0-preview is historical and is not replaced or retagged.

## Scope

- Heterogeneous pool assignments, absolute time windows and precedence.
- Finite robust minimax and weighted charge objectives; regret, frontier,
  capacity relief and overload witness studies.
- Native rolling commitments and minimum-disruption charge ceilings.
- Scenario-resolved chronological campaigns, independently checked actual
  prefixes, explicit final observation and fixed-schedule realized closeout.
- Exact independent vector-DP evaluation of a synthetic 16-job, 24-slot,
  three-pool campaign with three revisions.

## Install and verify

Verify the released checksum before extraction. On supported Linux x86-64,
run make bootstrap, make test and make demo-campaign. The pinned runtime is
MiniZinc 2.11.1 with Gecode. Offline receipt verification does not require the
solver. The source package is reproducible, not a self-contained compiler
binary. The receipt checks feasibility and realized charges independently;
general optimality and infeasibility remain solver conclusions except for
the explicitly bounded independent controls. Forecast observations are
user-supplied scenario selections, not actual measurements.

The repository workflow publishes only after exact same-commit native and
relocated tests and a byte-for-byte archive match. An existing conflicting
or incomplete release is rejected rather than overwritten.
