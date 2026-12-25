% Minimize the worst cost penalty relative to independently solved
% scenario-specific schedules. A fixed shared schedule is still required.
int: relief_limit=0;
include "robust_core.mzn";
array[Scenarios] of int: scenario_optima;
constraint assert(forall(s in Scenarios)(scenario_optima[s]>=0 /\ scenario_optima[s]<=charge_bounds[s]),
    "invalid scenario optimum");
array[Scenarios] of var 0..worst_bound: scenario_regrets=
    [scenario_charges[s]-scenario_optima[s]|s in Scenarios];
var 0..worst_bound: worst_regret=max(scenario_regrets);
var 0..weighted_bound: weighted_regret=sum(s in Scenarios)(weights[s]*scenario_regrets[s]);
constraint assert(worst_bound*(horizon+1)+horizon<=1000000000,"regret objective exceeds exact domain");
var 0..1000000000: objective=worst_regret*(horizon+1)+makespan;
solve minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),
        ",\"scenario_charges\":",show(scenario_charges),",\"worst_charge\":",show(worst_charge),
        ",\"weighted_charge\":",show(weighted_charge),",\"peak_load\":",show(peak_load),
        ",\"scenario_regrets\":",show(scenario_regrets),",\"worst_regret\":",show(worst_regret),
        ",\"weighted_regret\":",show(weighted_regret),",\"makespan\":",show(makespan),
        ",\"objective\":",show(objective),"}\n"];
