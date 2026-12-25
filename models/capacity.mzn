% Minimal uniform supplemental power capacity, then scenario charge and
% completion time. A bounded infeasible result does not identify a cause.
int: max_relief;
int: relief_limit=max_relief;
include "robust_core.mzn";
int: phase;
int: fixed_relief;
int: fixed_cost;
var 0..cost_bound: cost=if objective_mode=1 then worst_charge else weighted_charge endif;
constraint assert(phase in 1..3 /\ fixed_relief>=0 /\ fixed_relief<=relief_limit /\
    fixed_cost>=0 /\ fixed_cost<=cost_bound,"invalid capacity phase");
constraint phase>=2 -> relief=fixed_relief;
constraint phase=3 -> cost=fixed_cost;
var 0..1000000000: objective=if phase=1 then relief elseif phase=2 then cost else makespan endif;
solve minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),
        ",\"scenario_charges\":",show(scenario_charges),",\"worst_charge\":",show(worst_charge),
        ",\"weighted_charge\":",show(weighted_charge),",\"peak_load\":",show(peak_load),
        ",\"makespan\":",show(makespan),",\"relief\":",show(relief),
        ",\"objective\":",show(objective),"}\n"];
