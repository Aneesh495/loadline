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

## Verified plans and evidence

The Linux launcher accepts either strict single-pool or heterogeneous-pool
JSON. Each instance is validated before invoking the native solver; invalid
types, duplicate fields, impossible windows, unsafe integer bounds and
nonregular files fail without output. A complete native terminal optimum
is required before a schedule is exported, and each schedule is independently
checked for job windows, precedence, resource constraints, load and charge.

```sh
./bin/loadline solve fixtures/night.json > receipt.json
./bin/loadline verify fixtures/night.json receipt.json
./bin/loadline solve fixtures/pools.json > pool-receipt.json
./bin/loadline verify fixtures/pools.json pool-receipt.json
```

The receipt binds the canonical decoded input, exact model bytes, solver
configuration name, result and digest. Pass an independently obtained
`--expected-sha256` to verify a specific expected receipt. Offline verification
establishes feasibility and arithmetic, not independent proof of global
optimality, authenticity, or infeasibility. A solver-established infeasible
result exits 3 without a schedule; invalid/incomplete/timed-out runs exit 2
without a receipt. Exit 0 means a native complete optimum or verified feasible
witness, depending on subcommand.

The pool format replaces `cpu_capacity` and `memory_capacity` with explicit
pool-by-slot capacity matrices, declares `pools` and a job-by-pool binary
eligibility matrix. Jobs choose one eligible pool for their complete window.
CPU and memory are local per pool, with globally bounded power and shared
tariffs. Zero capacity can represent pool-specific maintenance.

For a controlled single-pool tariff sensitivity comparison, create a second
instance with only its tariff vector changed, then run:

```sh
./bin/loadline compare fixtures/night.json alternative.json
```

Both plans are optimized natively and the old plan is repriced under the
new tariff, revealing modeled charge differences rather than measured savings.
Non-tariff changes intentionally reject the paired comparison.

```sh
make package
(cd dist && sha256sum -c SHA256SUMS)
tar -xzf dist/loadline-source.tar.gz -C /path/to/install
cd /path/to/install/loadline
make bootstrap
make test
./bin/loadline solve fixtures/night.json
```

The deterministic source archive excludes runtime binaries, VCS data and
untracked files. A separately downloaded or supplied pinned runtime is needed
for solving, but receipt feasibility verification is Python-only. Linux x86-64
GNU is the preview target; no other platform has been verified.

## Release provenance

The declared preview is published only from an owned main-branch push that
changes the release declaration, after the reusable pinned native verification
job passes. The publish job takes the same-run verified archive, rebuilds it
from the exact source commit, compares both archive and checksum, creates the
prerelease, verifies the tag, and downloads the assets to compare their bytes.
It never rewrites an existing tag or replaces an existing partial release.
This supports reproducible source distribution, not a cryptographic identity
signature or an assertion about untested platforms.

## Robust shared schedules (finite scenario expansion)

`bin/loadline solve fixtures/robust.json` selects one fixed start and
pool per job **before** the tariff/capacity scenario is known. The same
plan must satisfy CPU, memory, and power limits in every supplied
scenario. Up to eight scenarios share job windows, eligibility and
precedence; each provides its own capacity matrices and tariff vector.
`objective_mode: 1` minimizes worst-case modeled charge; mode 2 minimizes
the integer weighted charge numerator (divide by the sum of the positive
scenario weights for the corresponding weighted average). Both then
minimize makespan exactly in the supported integer domain. Peak load and
every scenario's actual modeled charge are reported, not optimized in
this first robust model. The independent witness validator checks every
scenario, including assignments, resource use and charge arithmetic; it
does not independently prove general optimality. The tiny exhaustive
oracle does prove the optimum for its bounded synthetic fixtures.

Use the unchanged `verify` command on the returned source-bound receipt.
No scenario probabilities, live infrastructure actions, or actual savings
are inferred. This is a finite deterministic here-and-now plan, not an
adaptive policy or a guarantee outside the enumerated scenarios.

### Minimax regret against scenario-specific optima

`bin/loadline regret fixtures/robust.json` first solves each scenario's
own native heterogeneous schedule independently, then minimizes maximum
regret over the common feasible schedule, with makespan tie-breaking.
Regret is the selected schedule's scenario charge minus that scenario's
solver-established minimum charge. It is not a probabilistic confidence
interval or realized cost. The receipt carries all independent scenario
witnesses and the shared regret witness. `verify` checks feasibility and
arithmetic, not independent global optimality; the tiny exhaustive test
demonstrates a case where minimax absolute charge selects slot 1 but
minimax regret selects slot 2. An individually infeasible scenario and an
infeasible common intersection are distinct statuses; incomplete solver
output or a total study timeout is a diagnostic failure, not infeasibility.
The receipt model identity binds the shared native core and the relevant
wrapper(s), including the independent pool optimizer for regret studies.

### Robust Pareto frontier

`loadline frontier fixtures/robust.json --point-limit 32 --timeout 60`
returns nondominated triples of scenario charge (worst or weighted, according
to the instance), peak power and makespan. MiniZinc excludes each reported
point's dominated orthant and uses three native scalar phases for exact
lexicographic minimization. No weighted sum with potentially overflowing
large coefficients is used. Equal objective triples have one representative
schedule; this is not enumeration of all equivalent schedules.

A completed infeasible residual search confirms the native enumeration is
complete; a reached point limit with remaining candidates returns `limit`
(exit 3), never a complete claim. An initial unsatisfiable search returns
`infeasible` (exit 3); unknown/timeout fails without a complete receipt.
Each feasible schedule is independently verified, along with all reported
objective values and mutual nondominance. Receipt replay verifies these
witnesses and exact model/source digests, not independently proven
optimality or frontier completeness. To prove that for tiny instances, use
the exhaustive direct oracle in the tests.

### Bounded uniform power supplement

`loadline capacity fixtures/robust.json --max-relief 50` finds the smallest
nonnegative uniform addition to every scenario's power capacity that admits
a common schedule (power remains capped at 1000 modeled units). In three
native phases it then minimizes the instance's scenario charge and
makespan. The exact supplement needed by the reported fixed schedule is
independently reconstructed from the original scenario limits. Existing
robust, regret and frontier plans use a zero supplement. A bounded
infeasible result means even that maximum supplement cannot make a common
schedule feasible; it does not establish which CPU, memory, precedence or
power constraint caused infeasibility. The tool is a planner, not a live
infrastructure controller. Receipt replay verifies the feasible witness
and source binding, not independently proven optimality.

### Independently checkable overload cuts

`loadline overload fixtures/robust.json` searches all contiguous time windows
and all nonempty pool subsets for a necessary resource overload. Jobs
whose entire eligible-pool set lies in the chosen subset must run there.
Their minimum mandatory overlap with the window, multiplied by CPU or
memory demand, cannot exceed that subset's shared available capacity.
A global power window is also checked. MiniZinc maximizes signed deficit
over these choices; the host independently reconstructs each minimum
overlap by enumerating every valid job start, not reusing the native
endpoint formula. Positive deficit is an independently checkable
infeasibility proof; zero or negative is only `no-overload-certificate`
(exit 3), never feasible. This family of cuts ignores precedence and
fragmentation and is not complete. The receipt proves a positive reported
cut, not that the maximum deficit is independently optimal. All units
remain modeled units, not measured energy or dispatch instructions.

### Rolling calendar handover

`bin/loadline solve fixtures/rolling.json` re-optimizes a finite heterogeneous
calendar after a cutover. Jobs whose previous starts precede the cutover are
committed, including those still running in later slots. All other jobs must
start at or after the cutover. A change budget bounds the number of pending
jobs whose start or pool differs from the anchor. The native MiniZinc model
retains the existing per-slot CPU, memory, power and dependency constraints
and optimizes charge then completion time. A budget of zero pins every job;
a full budget allows all pending work to move.

The receipt binds the exact anchor, new calendar and both native models.
`bin/loadline verify fixtures/rolling.json receipt.json` checks feasibility
and returns committed/changed job counts. An explicit anchor is not proof
that an earlier calendar was actually executed or feasible; the witness
checks the current calendar and preserves its stated commitments.

A multi-revision manifest is runnable with
`bin/loadline campaign fixtures/campaign.json > receipt.json`.
The initial plan uses the native pool optimizer; each subsequent revision
uses the native rolling model on the same absolute calendar, carrying the
verified prior assignment as its anchor. Revision cutovers strictly increase.
A revision may change future tariffs and capacity, but cannot rewrite any
slot before its cutover. The shared timeout applies to the entire campaign.
The offline verifier reconstructs every stage from the original manifest
and prior verified witness, reports committed/changed jobs by revision, and
distinguishes a complete campaign from a verified feasible prefix. A native
infeasibility result stops the campaign (exit 3), and the offline verifier
never claims independent proof of the failed revision.

`bin/loadline solve fixtures/robust-rolling.json` retains the same immutable
handover and churn budget under multiple finite prospective scenarios.
Scenario calendars must agree before the cutover; future differences are
allowed. MiniZinc chooses a single assignment feasible across every scenario,
minimizing either worst or weighted charge, then completion. A committed
job crossing into a future slot cannot migrate to escape a scenario's
capacity shortfall. A robust rolling result is a common here-and-now plan,
not a scenario-adaptive policy. The receipt binds every included native
model and independently verifies both scenario witnesses and commitments.

Use `bin/loadline stability fixtures/stability.json --cost-limit 27`
to minimize the number of pending jobs that must be rescheduled or moved
between pools while meeting a robust charge ceiling. Native scalar phases
minimize changed jobs, then the chosen robust charge metric, then completion;
each earlier optimum is frozen. On this synthetic fixture, a worst-charge
ceiling of 28 permits zero changes, 27 requires one, 20 requires two, and
19 is infeasible. Weighted mode uses its exact integer charge numerator
instead. Offline verification checks the actual changes and cost ceiling,
not the solver's proof of optimality.

### Scenario-resolved rolling campaigns

`bin/loadline campaign fixtures/resolved-campaign.json` solves an initial robust
schedule and then reoptimizes chronologically as a selected prior forecast
scenario is observed. Every new scenario must match that actual calendar
strictly before the cutover; committed jobs and carry jobs stay fixed. The
MiniZinc model asserts the resolved prefix and computes its executed charge.
The offline verifier checks each predecessor witness, exact charge and fixed
commitment independently. A complete result covers the supplied revisions,
not unobserved future execution or a multi-stage policy optimum.

Supply an optional `closeout_scenario` to resolve the last forecast for the
whole remaining horizon. All starts and pools are frozen and the native model
checks the realized plan, returning the exact realized total charge. Offline
replay also reports nonnegative charges for each observed interval; without
this explicit input it does not guess the final scenario.

### Representative benchmark

`bin/loadline campaign fixtures/industrial-campaign.json --timeout 90`
models 16 jobs, 24 calendar slots, three heterogeneous pools, three observed
revisions and a final scenario closeout. The permanent acceptance suite
checks every native stage against an independent exhaustive block enumeration
and Pareto-vector dynamic program. The fixture has disjoint group windows
by construction; the oracle does not claim general optimality for arbitrary
industrial schedules. Reported run time is synthetic and machine-dependent.

## Upgraded source preview

The v0.2.0-preview declaration supersedes the earlier limited preview when
published by the existing verified release workflow; the historical
v0.1.0-preview tag and assets are not moved. Verify `SHA256SUMS`, extract
`loadline-source.tar.gz`, run `make bootstrap && make test`, and then
`make demo-campaign`. Supported release acceptance is Linux x86-64 with
the pinned MiniZinc 2.11.1/Gecode runtime. No macOS or arbitrary-instance
optimality guarantee is claimed.

## Native schedule atlas

The public atlas presents the three bundled synthetic schedule witnesses. Build it locally with `make bootstrap`, then `MZN="$PWD/.build/runtime/bin/minizinc" python3 scripts/build_atlas.py` and `python3 -m http.server 8765 --directory web/atlas`. The build runs the pinned optimizer and original independent receipt verification before publishing. No live scheduler or arbitrary workload is exposed. Download the exact original receipts and replay them using the local CLI. Model units are abstract; the charts are not measured energy savings.
