% Robust here-and-now heterogeneous plan: same starts and pool assignments
% must satisfy every explicitly supplied finite scenario. Scenario weights
% are positive integers; weighted charge is its exact numerator.
int: n;
int: horizon;
int: pools;
int: edges;
int: scenarios;
int: objective_mode; % 1=minimax charge, 2=weighted charge
% Each wrapper declares a bounded relief_limit (zero for ordinary plans).
set of int: Scenarios=1..scenarios;
array[Scenarios] of int: weights;
set of int: Jobs=1..n;
set of int: Slots=1..horizon;
set of int: Pools=1..pools;
set of int: Edges=1..edges;
array[Jobs] of int: duration;
array[Jobs] of int: release;
array[Jobs] of int: deadline;
array[Jobs] of int: cpu;
array[Jobs] of int: memory;
array[Jobs] of int: power;
array[Scenarios,Pools,Slots] of int: scenario_pool_cpu_capacity;
array[Scenarios,Pools,Slots] of int: scenario_pool_memory_capacity;
array[Jobs,Pools] of int: eligible;
array[Scenarios,Slots] of int: scenario_power_capacity;
array[Scenarios,Slots] of int: scenario_tariff;
array[Edges] of int: predecessor;
array[Edges] of int: successor;
constraint assert(n>=1 /\ n<=40 /\ horizon>=1 /\ horizon<=96 /\ pools>=1 /\ pools<=8 /\ edges>=0 /\ edges<=n*n /\ scenarios>=1 /\ scenarios<=8 /\ objective_mode in 1..2,"invalid dimensions");
constraint assert(forall(j in Jobs)(duration[j]>=1 /\ duration[j]<=horizon /\ release[j]>=1 /\
    deadline[j]<=horizon+1 /\ release[j]+duration[j]<=deadline[j] /\
    cpu[j]>=1 /\ cpu[j]<=1000 /\ memory[j]>=1 /\ memory[j]<=1000 /\ power[j]>=1 /\ power[j]<=1000),
    "invalid job window or resource demands");
constraint assert(forall(j in Jobs,k in Pools)(eligible[j,k]>=0 /\ eligible[j,k]<=1),"invalid eligibility");
constraint assert(forall(s in Scenarios,k in Pools,t in Slots)(
    scenario_pool_cpu_capacity[s,k,t]>=0 /\ scenario_pool_cpu_capacity[s,k,t]<=1000 /\
    scenario_pool_memory_capacity[s,k,t]>=0 /\ scenario_pool_memory_capacity[s,k,t]<=1000),"invalid pool capacity");
constraint assert(forall(s in Scenarios,t in Slots)(scenario_power_capacity[s,t]>=0 /\
    scenario_power_capacity[s,t]<=1000 /\ scenario_tariff[s,t]>=0 /\ scenario_tariff[s,t]<=1000),"invalid power/tariff");
constraint assert(relief_limit>=0 /\ relief_limit<=1000,"invalid power relief bound");
constraint assert(forall(s in Scenarios)(weights[s]>=1 /\ weights[s]<=100),"invalid scenario weights");
constraint assert(forall(e in Edges)(predecessor[e] in Jobs /\ successor[e] in Jobs /\ predecessor[e]!=successor[e]),"invalid edge");
array[Scenarios] of int: charge_bounds=[sum(t in Slots)(min(1000,scenario_power_capacity[s,t]+relief_limit)*scenario_tariff[s,t])|s in Scenarios];
int: worst_bound=max(charge_bounds);
int: weighted_bound=sum(s in Scenarios)(weights[s]*charge_bounds[s]);
int: cost_bound=if objective_mode=1 then worst_bound else weighted_bound endif;
constraint assert(weighted_bound<=1000000000 /\ cost_bound*(horizon+1)+horizon<=1000000000,
    "objective exceeds supported exact domain");

array[Jobs] of var 1..horizon: start;
array[Jobs] of var 2..horizon+1: finish=[start[j]+duration[j]|j in Jobs];
array[Jobs,Pools] of var bool: chosen;
array[Jobs] of var 1..pools: assigned;
constraint forall(j in Jobs)(sum(k in Pools)(bool2int(chosen[j,k]))=1 /\
    assigned[j]=sum(k in Pools)(k*bool2int(chosen[j,k])) /\ start[j]>=release[j] /\ finish[j]<=deadline[j]);
constraint forall(j in Jobs,k in Pools)(bool2int(chosen[j,k])<=eligible[j,k]);
constraint forall(e in Edges)(finish[predecessor[e]]<=start[successor[e]]);
array[Jobs,Slots] of var bool: active;
constraint forall(j in Jobs,t in Slots)(active[j,t]<->(start[j]<=t /\ t<finish[j]));
array[Jobs,Pools,Slots] of var bool: resident;
constraint forall(j in Jobs,k in Pools,t in Slots)(resident[j,k,t]<->(active[j,t] /\ chosen[j,k]));
% Shared assignments and starts obey the intersection of all scenario capacities.
constraint forall(k in Pools,t in Slots)(
    sum(j in Jobs)(cpu[j]*bool2int(resident[j,k,t]))<=min(s in Scenarios)(scenario_pool_cpu_capacity[s,k,t]) /\
    sum(j in Jobs)(memory[j]*bool2int(resident[j,k,t]))<=min(s in Scenarios)(scenario_pool_memory_capacity[s,k,t]));
array[Slots] of var 0..1000: load;
constraint forall(t in Slots)(load[t]=sum(j in Jobs)(power[j]*bool2int(active[j,t])));
% Exact minimum uniform supplement needed by this fixed schedule.
var 0..relief_limit: relief=max([0]++[load[t]-min(s in Scenarios)(scenario_power_capacity[s,t])|t in Slots]);
% Native placement-cost elements expose each job's full tariff contribution
% directly to the optimizer. The equivalent load expression is retained as
% a redundant propagation constraint, not a different objective.
array[Scenarios,Jobs,Slots] of int: placement_charge=array3d(Scenarios,Jobs,Slots,
    [power[j]*sum(t in Slots where r<=t /\ t<r+duration[j])(scenario_tariff[s,t])
     |s in Scenarios,j in Jobs,r in Slots]);
array[Scenarios] of var 0..worst_bound: scenario_charges=
    [sum(j in Jobs)(placement_charge[s,j,start[j]])|s in Scenarios];
constraint forall(s in Scenarios)(scenario_charges[s]=sum(t in Slots)(load[t]*scenario_tariff[s,t]));
var 0..worst_bound: worst_charge=max(scenario_charges);
% For any common start assignment the worst scenario is at least the
% average scenario charge. The minimum aggregate charge of each job is a
% valid separate relaxation, even when precedence and capacities couple jobs.
% Evaluate the integer bound as a parameter; an oversized floor means UNSAT,
% never arithmetic packed into an unsupported solver variable domain.
int: aggregate_floor=sum(j in Jobs)(
    min([sum(s in Scenarios)(placement_charge[s,j,r]) |
         r in release[j]..deadline[j]-duration[j]]));
constraint if aggregate_floor>scenarios*worst_bound then false
           else worst_charge>=(aggregate_floor+scenarios-1) div scenarios endif;
var 0..weighted_bound: weighted_charge=sum(s in Scenarios)(weights[s]*scenario_charges[s]);
var 0..1000: peak_load=max(load);
var 1..horizon: makespan=max(j in Jobs)(finish[j]-1);
