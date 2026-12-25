% Native three-objective robust Pareto search. Each completed point excludes
% its entire dominated orthant. Three bounded scalar phases implement exact
% lexicographic minimization without large coefficient multiplication.
int: relief_limit=0;
include "robust_core.mzn";
int: cut_count;
set of int: Cuts=1..cut_count;
array[Cuts] of int: cut_cost;
array[Cuts] of int: cut_peak;
array[Cuts] of int: cut_span;
int: phase;
int: fixed_cost;
int: fixed_peak;
var 0..cost_bound: cost=if objective_mode=1 then worst_charge else weighted_charge endif;
constraint assert(cut_count>=0 /\ cut_count<=32 /\ phase in 1..3,"invalid Pareto search dimensions");
constraint assert(forall(k in Cuts)(cut_cost[k]>=0 /\ cut_cost[k]<=cost_bound /\
    cut_peak[k]>=1 /\ cut_peak[k]<=1000 /\ cut_span[k]>=1 /\ cut_span[k]<=horizon),"invalid dominance cut");
constraint assert(fixed_cost>=0 /\ fixed_cost<=cost_bound /\ fixed_peak>=0 /\ fixed_peak<=1000,"invalid phase target");
constraint forall(k in Cuts)(cost<cut_cost[k] \/ peak_load<cut_peak[k] \/ makespan<cut_span[k]);
constraint phase>=2 -> cost=fixed_cost;
constraint phase=3 -> peak_load=fixed_peak;
var 0..1000000000: objective=if phase=1 then cost elseif phase=2 then peak_load else makespan endif;
solve minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),
        ",\"scenario_charges\":",show(scenario_charges),",\"worst_charge\":",show(worst_charge),
        ",\"weighted_charge\":",show(weighted_charge),",\"peak_load\":",show(peak_load),
        ",\"makespan\":",show(makespan),",\"objective\":",show(objective),"}\n"];
