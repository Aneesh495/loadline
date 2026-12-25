# Architecture

```mermaid
flowchart LR
    I[Job windows, resource envelopes, tariff] --> M[MiniZinc decision model]
    M --> S[Gecode constraint search]
    S --> O[Candidate schedule and terminal status]
    O --> V[Independent replay and optimality oracle]
    V --> R[Validated plan]
```

A job uses fixed resource quantities for each occupied slot. CPU, memory
and power limits are separate; a power-feasible schedule can still fail
the memory envelope. There is no fractional scheduling or preemption.
The explicit active matrix makes half-open occupancy and time-varying
capacity transparent. The solver objective first minimizes modeled charge,
then the last occupied slot. Exact arithmetic is used.

## Planned increments

1. Native single-pool optimization, exhaustive tiny oracle and bounded
   fixture checks.
2. Validated portable input and solver-result transport, independent schedule
   verification, infeasibility or incomplete-search distinction.
3. Heterogeneous pools, assignment constraints, pinned jobs and maintenance.
4. Tradeoff exploration, scenario comparison and stability under changing
   tariff profiles, with quantified controls and bounded search.
5. Durable evidence, clean install, hosted tests and release artifacts.

The first version is a planning workbench, not an online job dispatcher.
No third-party workload or tariff data is required.

## Implemented workbench boundary

Both native models return strictly framed solutions. Python validates input
shape and bounds before starting the solver, limits execution time and output,
and verifies every reported witness using direct slot sums/difference arrays.
Global optimality is stated only by a complete solver terminal status;
tiny exhaustive oracles compare independent ordered pairs. MiniZinc owns all
selection decisions, including pool assignment. Receipts bind canonical
input and model bytes without claiming signatures or independent optimality.
Offline verification does not need an optimizer. Single-pool paired tariff
analysis reprices available witnesses under both objectives, without changing
resource assumptions or dispatching work. The fixed source-only packaging
manifest and hosted detached-install check keep reproducibility separate from
runtime download.

The robust model (`models/robust.mzn`) shares one native activity and
resident matrix across the explicit finite scenarios. MiniZinc computes
the intersection of resource capacities, scenario charge vector, worst
charge, weighted charge numerator and exact cost/makespan objective.
The transport layer accepts bounded typed arrays and independently checks
each scenario via the existing pool witness verifier. Independent small
Cartesian enumeration of starts and pools checks native optimality;
individually feasible scenarios can have an infeasible intersection.
Receipt selection binds the robust model bytes rather than a single-pool
or single-scenario model. No historical preview is republished by this
expansion.

The robust and regret optimizers share `models/robust_core.mzn`. The
regret wrapper adds native scenario-specific optimum parameters, per-scenario
regret, its weighted numerator and exact minimax regret objective. The host
runs each independent native pool optimizer and forwards the resulting
witnessed charge as a parameter, with a common timeout budget. It verifies
all those individual schedules as well as the selected shared plan and
recomputes regret arithmetic independently. The receipt hashes all model
files involved, including transitive shared core; old single-scenario
receipt identity remains unchanged.

The robust Pareto frontier uses `models/frontier.mzn` with the shared native
scenario constraints. Three scalar minimization phases freeze prior optimal
objectives, then native disjunctive dominance cuts exclude each completed
cost/peak/makespan orthant. Lexicographic enumeration guarantees that later
points cannot dominate earlier points. The Python host orchestrates a
bounded sequence of solver invocations and independently checks fixed
witnesses; it does not pick starts or pool assignments. A terminal residual
UNSAT stands for solver-confirmed completeness, separate from the local
receipt verifier's feasibility and pairwise nondominance checks.

Power feasibility sensitivity reuses the native robust model, with an
explicit wrapper-specific relief bound (zero for normal planning).
For a concrete common schedule, native relief is the maximum positive
deficit over all original slots/scenarios. The capacity model minimizes
that exact variable, then cost, then completion. The host independently
checks the augmented capacities and reconstructs the required supplement
from original bounds; it cannot extend CPU/memory or infer infeasibility
causes beyond the tested uniform-power limitation.

Necessary overload cuts are a separate native model, not a scheduling
fallback: it chooses a contiguous interval, global power or CPU/memory,
and (for pool resources) a nonempty subset of pools. Mandatory overlap for
each job is the minimum at its earliest and latest allowed start, since
overlap is unimodal in start. Jobs with every eligible pool inside the
chosen subset contribute mandatory resource-hours; native prefix sums
capture the shared capacity upper bound. The resulting positive deficit
is impossible for any feasible schedule, even if a different model or
solver is used. The independent host verifier enumerates all allowed
starts and reconstructs capacity directly; a nonpositive deficit does
not certify feasibility.

Rolling handover shares the unmodified single-scenario native pool model
through `models/rolling.mzn`. Native sets partition jobs at an absolute slot
cutover; committed jobs retain both start and resident pool, and the native
Boolean change vector constrains remaining assignment churn. Since the whole
calendar is represented, carry-over work still consumes capacity after the
boundary and completed predecessor times remain absolute. The independent
host validates the anchor's contract and recomputes assignment changes,
resource sums and dependency ordering. No solver-independent optimum or
historical execution claim is made from an explicit anchor alone.

A revision campaign validates all calendar edits before solving. Each edit
replaces only the allowed tariff and capacity arrays; the previous calendar
prefix before that edit's absolute cutover is immutable. The host transports
the previous independently validated complete schedule to the next native
rolling solve; it does not select any assignments. Replay reconstructs this
state from the manifest and each preceding witness, including partially
executed jobs and absolute predecessor completion. The terminal receipt
distinguishes completed plans, a verified feasible prefix and an initial
infeasibility report. Offline verification does not independently establish
the claimed infeasibility or solver optimality.

The deterministic and robust rolling models now share
`models/handover.mzn`: the committed/pending partition, immutable start
and pool assignment, future-only pending starts, and bounded change vector
are native constraints used by both. `models/robust_rolling.mzn` further
asserts that the scenario calendars have one shared executed prefix, then
reuses the finite-scenario common schedule and objective. Host validation
checks this same historical constraint independently and verifies the
resulting assignments against every scenario. Current rolling receipts hash
the extracted shared handover file as well as the optimizer; prior frozen
source versions retain their own byte identities.

The stability optimizer uses the same robust resource intersection, native
handover and observed-prefix models, but reverses operational priorities:
first minimize disruption subject to an explicit charge ceiling, then
cost, then span. Three bounded scalar phases avoid an unsafe packed objective.
The host passes previously witnessed scalar optima to the next native
search and independently verifies each resulting schedule. The final
receipt hashes all native model dependencies and records the ceiling;
it cannot independently certify the search's optimality or infeasibility.

The resolved rolling campaign transports an explicitly selected prior
scenario into `models/resolved_rolling.mzn`. Native constraints unify its
observed prefix against every new scenario and share the same handover and
robust resource authority. Native prefix charge is independently verified
against the predecessor's executed load. Future revision decisions remain
independent finite optimizations, not anticipatory recourse policies.

Closeout is the same native model with a single selected scenario, cutover
`horizon+1` and zero change budget. It checks all commitments and realizes the
full charge from the final observed calendar. Independent replay binds prior
prefix sums to interval differences, never treating forecast weights as actuals.

Representative campaign acceptance uses disjoint job-window groups with
intra-group dependencies. An independent test enumerates every group's
feasible assignments, preserves nondominated vectors (changed jobs, separate
scenario charges, makespan), and merges them by additive costs and maximum
span. It does not minimize groups independently under minimax; that would
lose tradeoffs between scenarios. Compare the complete vector-DP optimum to
each native stage, then replay the resolved closeout. Scope the oracle to
its explicit non-overlapping fixture.

For finite robust objectives, the native model has an exact per-job
placement-charge element table, alongside a redundant equality to the
original load-weighted tariff. This exposes the start/charge relationship
to constraint propagation while preserving the absolute objective. Native
search branches on starts before pool assignments, rather than spending
search on the auxiliary activity grid or assigning small-domain pools
before the decisions that drive the tariff objective. The representative test is unchanged and remains bounded;
search performance is not guaranteed for arbitrary calendars.

The native model also computes a relaxation lower bound for minimax charge:
minimize each job's aggregate scenario tariff over its allowed start window,
sum those minima, and divide upward by the number of scenarios. The maximum
of actual scenario costs cannot be below this average. This ignores resource
and precedence coupling only for the bound; every full constraint remains.
For the representative initial fixture, the bound is 160, matching the
independent exact vector oracle.
