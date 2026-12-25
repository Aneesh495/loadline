% A common feasible rolling schedule over all finite prospective scenarios.
include "robust.mzn";
include "handover.mzn";
% The elapsed prefix is already observed, not a scenario-dependent future.
constraint assert(forall(s in Scenarios,t in Slots where t<cutover)(
    scenario_power_capacity[s,t]=scenario_power_capacity[1,t] /\
    scenario_tariff[s,t]=scenario_tariff[1,t]),"scenario changes executed global calendar");
constraint assert(forall(s in Scenarios,k in Pools,t in Slots where t<cutover)(
    scenario_pool_cpu_capacity[s,k,t]=scenario_pool_cpu_capacity[1,k,t] /\
    scenario_pool_memory_capacity[s,k,t]=scenario_pool_memory_capacity[1,k,t]),
    "scenario changes executed pool calendar");
