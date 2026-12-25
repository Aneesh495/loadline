% Native scenario resolution and observed-prefix charging.
int: relief_limit=0;
include "robust_core.mzn";
include "handover.mzn";
include "observed_prefix.mzn";
array[Slots] of int: observed_tariff;
array[Slots] of int: observed_power_capacity;
array[Pools,Slots] of int: observed_pool_cpu_capacity;
array[Pools,Slots] of int: observed_pool_memory_capacity;
constraint assert(forall(s in Scenarios,t in Slots where t<cutover)(
    scenario_tariff[s,t]=observed_tariff[t] /\
    scenario_power_capacity[s,t]=observed_power_capacity[t]),
    "forecast rewrites resolved global calendar");
constraint assert(forall(s in Scenarios,k in Pools,t in Slots where t<cutover)(
    scenario_pool_cpu_capacity[s,k,t]=observed_pool_cpu_capacity[k,t] /\
    scenario_pool_memory_capacity[s,k,t]=observed_pool_memory_capacity[k,t]),
    "forecast rewrites resolved pool calendar");
var 0..worst_bound: executed_charge=sum(t in Slots where t<cutover)(load[t]*observed_tariff[t]);
var 0..cost_bound: cost=if objective_mode=1 then worst_charge else weighted_charge endif;
var 0..1000000000: objective=cost*(horizon+1)+makespan;
solve :: seq_search([int_search(start,first_fail,indomain_min,complete),
                     int_search(assigned,first_fail,indomain_min,complete)]) minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),
        ",\"scenario_charges\":",show(scenario_charges),",\"worst_charge\":",show(worst_charge),
        ",\"weighted_charge\":",show(weighted_charge),",\"peak_load\":",show(peak_load),
        ",\"makespan\":",show(makespan),",\"objective\":",show(objective),
        ",\"executed_charge\":",show(executed_charge),"}\n"];
