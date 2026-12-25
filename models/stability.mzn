% Minimal pending disruption subject to robust charge ceiling. Scalar phases
% avoid multiplying the bounded charge domain by job count and horizon.
int: relief_limit=0;
include "robust_core.mzn";
include "handover.mzn";
include "observed_prefix.mzn";
int: cost_limit;
int: phase;
int: fixed_moves;
int: fixed_cost;
constraint assert(phase in 1..3 /\ cost_limit in 0..1000000000 /\
    fixed_moves in 0..change_budget /\ fixed_cost in 0..cost_bound,"invalid stability phase");
var 0..n: moves=sum(j in Pending)(bool2int(changed[j]));
var 0..cost_bound: cost=if objective_mode=1 then worst_charge else weighted_charge endif;
constraint cost<=cost_limit;
constraint phase>=2 -> moves=fixed_moves;
constraint phase=3 -> cost=fixed_cost;
var 0..1000000000: objective=if phase=1 then moves elseif phase=2 then cost else makespan endif;
solve minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),
        ",\"scenario_charges\":",show(scenario_charges),",\"worst_charge\":",show(worst_charge),
        ",\"weighted_charge\":",show(weighted_charge),",\"peak_load\":",show(peak_load),
        ",\"makespan\":",show(makespan),",\"moves\":",show(moves),
        ",\"objective\":",show(objective),"}\n"];
