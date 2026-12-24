# Loadline

A constraint-native planner for deferrable compute batches. Given a finite
slot horizon, job windows, precedence, resource envelopes and a tariff
profile, it finds a nonpreemptive plan with minimum modeled energy charge.
When two plans have equal charge, the one completing earlier wins.

MiniZinc owns the scheduling decision, resource constraints and objective.
Python is reserved for independent verification and interface glue.

```sh
make bootstrap
make test
make demo
```

The bootstrap uses the official pinned MiniZinc 2.11.1 Linux x86_64 GNU
command-line bundle and its published SHA-256.
For an offline bootstrap, set `MZN_ARCHIVE` to that original archive.
On other platforms use a separately installed pinned runtime and
`make test MZN=/path/to/minizinc`. Only locally verified platform paths
are supported in this initial increment.

## Model contract

All jobs are mandatory and nonpreemptive. Time is an integer, one-based slot
index; job occupancy is the half-open interval from start through finish
(exclusive). A deadline is the latest allowed finish. A zero resource capacity
blocks work for that slot, including maintenance periods. CPU, memory and
power each have their own time-varying maximum. A precedence edge prevents
its successor from starting before its predecessor finishes.

Power and tariff are declared integer units; their product is an integer
charge per slot (choose units consistent with slot length). The model is not
a power meter, tariff forecaster or cluster controller. It makes no claim
about actual energy savings without a measured workload. It never launches
jobs or adjusts live infrastructure. Every optimizer result must satisfy
the declared model; an infeasible instance yields no schedule.

The exact objective is `charge * (horizon + 1) + makespan`. Since the
makespan is at most the horizon, a one-unit charge saving strictly beats
every possible makespan difference. Model bounds keep this objective in
the solver's supported integer domain. The independent exhaustive oracle
uses ordered pairs, not the same scalarization formula, to check small
cases.

See [architecture and roadmap](docs/architecture.md).

### Cross-solver diagnostic

The model and independent oracle also run on compiler 2.9.2 with
COIN-BC 2.10.12 (Debian trixie amd64). This is a diagnostic path, not
the pinned release acceptance:

```sh
make test MZN=/path/to/minizinc MZN_VERSION=2.9.2 MZN_SOLVER=coin-bc
```

The native diagnostic fixture has a lexicographic optimum of charge 45
and makespan 8. Its actual schedule is one of potentially several
equally optimal schedules. The pinned Gecode suite remains the release
gate. A solver that returns only an intermediate or incomplete result
cannot establish optimality.
