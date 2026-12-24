% Loadline: indivisible batch jobs under time-varying resource envelopes.
% Slots are one-based. Each job holds its requested resources over [start,end).
int: n;
int: horizon;
int: edges;
set of int: Jobs = 1..n;
set of int: Slots = 1..horizon;
set of int: Edges = 1..edges;
array[Jobs] of int: duration;
array[Jobs] of int: release;
array[Jobs] of int: deadline;
array[Jobs] of int: cpu;
array[Jobs] of int: memory;
array[Jobs] of int: power;
array[Slots] of int: cpu_capacity;
array[Slots] of int: memory_capacity;
array[Slots] of int: power_capacity;
array[Slots] of int: tariff;
array[Edges] of int: predecessor;
array[Edges] of int: successor;

constraint assert(n >= 1 /\ n <= 40 /\ horizon >= 1 /\ horizon <= 96 /\ edges >= 0 /\ edges <= n*n,
    "invalid bounded instance dimensions");
constraint assert(forall(j in Jobs)(
    duration[j] >= 1 /\ duration[j] <= horizon /\ release[j] >= 1 /\ deadline[j] <= horizon+1 /\
    release[j]+duration[j] <= deadline[j] /\
    cpu[j] >= 1 /\ cpu[j] <= 1000 /\ memory[j] >= 1 /\ memory[j] <= 1000 /\
    power[j] >= 1 /\ power[j] <= 1000), "invalid job window or resource demand");
constraint assert(forall(t in Slots)(
    cpu_capacity[t] >= 0 /\ cpu_capacity[t] <= 1000 /\
    memory_capacity[t] >= 0 /\ memory_capacity[t] <= 1000 /\
    power_capacity[t] >= 0 /\ power_capacity[t] <= 1000 /\
    tariff[t] >= 0 /\ tariff[t] <= 1000), "invalid resource capacity or tariff");
constraint assert(forall(e in Edges)(
    predecessor[e] in Jobs /\ successor[e] in Jobs /\ predecessor[e] != successor[e]),
    "invalid precedence edge");

% This conservative upper bound keeps the exact scalar lexicographic objective
% within the supported solver integer range, including the completion tie-break.
int: charge_bound = sum(t in Slots)(power_capacity[t] * tariff[t]);
constraint assert(charge_bound * (horizon+1) + horizon <= 1000000000,
    "objective exceeds supported exact solver domain");

array[Jobs] of var 1..horizon: start;
array[Jobs] of var 2..horizon+1: finish = [start[j]+duration[j] | j in Jobs];
constraint forall(j in Jobs)(start[j] >= release[j] /\ finish[j] <= deadline[j]);
constraint forall(e in Edges)(finish[predecessor[e]] <= start[successor[e]]);

array[Jobs,Slots] of var bool: active;
constraint forall(j in Jobs,t in Slots)(active[j,t] <-> (start[j] <= t /\ t < finish[j]));
constraint forall(t in Slots)(
    sum(j in Jobs)(cpu[j] * bool2int(active[j,t])) <= cpu_capacity[t] /\
    sum(j in Jobs)(memory[j] * bool2int(active[j,t])) <= memory_capacity[t]);

array[Slots] of var 0..1000: load;
constraint forall(t in Slots)(
    load[t] = sum(j in Jobs)(power[j] * bool2int(active[j,t])) /\ load[t] <= power_capacity[t]);
var 0..charge_bound: charge = sum(t in Slots)(load[t]*tariff[t]);
% Makespan counts elapsed slots through the last job completion; it is <= H.
var 1..horizon: makespan = max(j in Jobs)(finish[j]-1);
var 0..1000000000: objective = charge*(horizon+1)+makespan;

solve minimize objective;
output ["{\"starts\":",show(start),",\"load\":",show(load),
        ",\"charge\":",show(charge),",\"makespan\":",show(makespan),
        ",\"objective\":",show(objective),"}\n"];
