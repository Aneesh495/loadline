% Finite scenario minimax or weighted absolute cost.
int: relief_limit=0;
include "robust_core.mzn";
var 0..cost_bound: cost=if objective_mode=1 then worst_charge else weighted_charge endif;
var 0..1000000000: objective=cost*(horizon+1)+makespan;
solve :: seq_search([int_search(start,first_fail,indomain_min,complete),
                     int_search(assigned,first_fail,indomain_min,complete)]) minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),
        ",\"scenario_charges\":",show(scenario_charges),",\"worst_charge\":",show(worst_charge),
        ",\"weighted_charge\":",show(weighted_charge),",\"peak_load\":",show(peak_load),
        ",\"makespan\":",show(makespan),",\"objective\":",show(objective),"}\n"];
