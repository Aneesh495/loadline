% Necessary energy-window cuts over any nonempty eligible-pool subset.
% A positive deficit proves infeasibility. Lack of a cut proves nothing
% about full scheduling feasibility (precedence, fragmentation, etc.).
int: n;
int: horizon;
int: pools;
int: scenarios;
set of int: Jobs=1..n;
set of int: Slots=1..horizon;
set of int: Pools=1..pools;
set of int: Scenarios=1..scenarios;
array[Jobs] of int: duration;
array[Jobs] of int: release;
array[Jobs] of int: deadline;
array[Jobs] of int: cpu;
array[Jobs] of int: memory;
array[Jobs] of int: power;
array[Jobs,Pools] of int: eligible;
array[Scenarios,Slots] of int: scenario_power_capacity;
array[Scenarios,Pools,Slots] of int: scenario_pool_cpu_capacity;
array[Scenarios,Pools,Slots] of int: scenario_pool_memory_capacity;
constraint assert(n>=1 /\ n<=40 /\ horizon>=1 /\ horizon<=96 /\
    pools>=1 /\ pools<=8 /\ scenarios>=1 /\ scenarios<=8,"invalid cut dimensions");
constraint assert(forall(j in Jobs)(duration[j]>=1 /\ release[j]>=1 /\
    release[j]+duration[j]<=deadline[j] /\ deadline[j]<=horizon+1 /\
    cpu[j] in 1..1000 /\ memory[j] in 1..1000 /\ power[j] in 1..1000),"invalid job bounds");
constraint assert(forall(j in Jobs,k in Pools)(eligible[j,k] in 0..1),"invalid eligibility");
constraint assert(forall(s in Scenarios,t in Slots)(scenario_power_capacity[s,t] in 0..1000),"invalid power bounds");
constraint assert(forall(s in Scenarios,k in Pools,t in Slots)(
    scenario_pool_cpu_capacity[s,k,t] in 0..1000 /\
    scenario_pool_memory_capacity[s,k,t] in 0..1000),"invalid pool bounds");

array[0..horizon] of int: power_prefix=array1d(0..horizon,[sum(t in 1..u)(min(s in Scenarios)(scenario_power_capacity[s,t]))|u in 0..horizon]);
array[Pools,0..horizon] of int: cpu_prefix=array2d(Pools,0..horizon,
    [sum(t in 1..u)(min(s in Scenarios)(scenario_pool_cpu_capacity[s,k,t]))|k in Pools,u in 0..horizon]);
array[Pools,0..horizon] of int: memory_prefix=array2d(Pools,0..horizon,
    [sum(t in 1..u)(min(s in Scenarios)(scenario_pool_memory_capacity[s,k,t]))|k in Pools,u in 0..horizon]);
var 1..horizon: left;
var 1..horizon: right;
constraint left<=right;
var 1..3: resource; % global power, eligible-subset CPU, eligible-subset memory
array[Pools] of var bool: selected;
array[Pools] of var 0..1: selected_bits=[bool2int(selected[k])|k in Pools];
constraint (resource=1)<->(sum(selected_bits)=0);
function var int: overlap(int: start,int: dur,var int: l,var int: r)=
    max(0,min(start+dur,r+1)-max(start,l));
% Overlap as a function of start is unimodal: its minimum in a closed
% feasible start interval is attained at one of the two endpoints.
array[Jobs] of var 0..horizon: mandatory_slots=[
    min(overlap(release[j],duration[j],left,right),
        overlap(deadline[j]-duration[j],duration[j],left,right))|j in Jobs];
array[Jobs] of var bool: forced=[
    resource=1 \/ forall(k in Pools)(eligible[j,k]=0 \/ selected[k])|j in Jobs];
array[Jobs] of var 0..1: forced_bits=[bool2int(forced[j])|j in Jobs];
array[Jobs] of var 0..horizon: contributing=[if forced[j] then mandatory_slots[j] else 0 endif|j in Jobs];
var 0..3840000: demand=
    if resource=1 then sum(j in Jobs)(power[j]*mandatory_slots[j])
    elseif resource=2 then sum(j in Jobs)(cpu[j]*contributing[j])
    else sum(j in Jobs)(memory[j]*contributing[j]) endif;
var 0..768000: capacity=
    if resource=1 then power_prefix[right]-power_prefix[left-1]
    elseif resource=2 then sum(k in Pools)(if selected[k] then cpu_prefix[k,right]-cpu_prefix[k,left-1] else 0 endif)
    else sum(k in Pools)(if selected[k] then memory_prefix[k,right]-memory_prefix[k,left-1] else 0 endif) endif;
var -768000..3840000: deficit=demand-capacity;
solve maximize deficit;
output ["{\"left\":",show(left),",\"right\":",show(right),",\"resource\":",show(resource),
        ",\"pools\":",show(selected_bits),",\"mandatory_slots\":",show(mandatory_slots),
        ",\"forced_jobs\":",show(forced_bits),",\"demand\":",show(demand),
        ",\"capacity\":",show(capacity),",\"deficit\":",show(deficit),"}\n"];
