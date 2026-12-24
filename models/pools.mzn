% Loadline heterogeneous compute pools; one eligible pool per nonpreemptive job.
% CPU and memory are independently constrained per pool; power is global.
int: n;
int: horizon;
int: pools;
int: edges;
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
array[Pools,Slots] of int: pool_cpu_capacity;
array[Pools,Slots] of int: pool_memory_capacity;
array[Jobs,Pools] of int: eligible;
array[Slots] of int: power_capacity;
array[Slots] of int: tariff;
array[Edges] of int: predecessor;
array[Edges] of int: successor;
constraint assert(n>=1 /\ n<=40 /\ horizon>=1 /\ horizon<=96 /\ pools>=1 /\ pools<=8 /\ edges>=0 /\ edges<=n*n,"invalid dimensions");
constraint assert(forall(j in Jobs)(duration[j]>=1 /\ duration[j]<=horizon /\ release[j]>=1 /\
    deadline[j]<=horizon+1 /\ release[j]+duration[j]<=deadline[j] /\
    cpu[j]>=1 /\ cpu[j]<=1000 /\ memory[j]>=1 /\ memory[j]<=1000 /\ power[j]>=1 /\ power[j]<=1000),
    "invalid job window or resource demands");
constraint assert(forall(j in Jobs,k in Pools)(eligible[j,k]>=0 /\ eligible[j,k]<=1),"invalid eligibility");
constraint assert(forall(k in Pools,t in Slots)(pool_cpu_capacity[k,t]>=0 /\ pool_cpu_capacity[k,t]<=1000 /\
    pool_memory_capacity[k,t]>=0 /\ pool_memory_capacity[k,t]<=1000),"invalid pool capacity");
constraint assert(forall(t in Slots)(power_capacity[t]>=0 /\ power_capacity[t]<=1000 /\ tariff[t]>=0 /\ tariff[t]<=1000),"invalid power/tariff");
constraint assert(forall(e in Edges)(predecessor[e] in Jobs /\ successor[e] in Jobs /\ predecessor[e]!=successor[e]),"invalid edge");
int: charge_bound=sum(t in Slots)(power_capacity[t]*tariff[t]);
constraint assert(charge_bound*(horizon+1)+horizon<=1000000000,"objective exceeds supported exact domain");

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
constraint forall(k in Pools,t in Slots)(
    sum(j in Jobs)(cpu[j]*bool2int(resident[j,k,t]))<=pool_cpu_capacity[k,t] /\
    sum(j in Jobs)(memory[j]*bool2int(resident[j,k,t]))<=pool_memory_capacity[k,t]);
array[Slots] of var 0..1000: load;
constraint forall(t in Slots)(load[t]=sum(j in Jobs)(power[j]*bool2int(active[j,t])) /\ load[t]<=power_capacity[t]);
var 0..charge_bound: charge=sum(t in Slots)(load[t]*tariff[t]);
var 1..horizon: makespan=max(j in Jobs)(finish[j]-1);
var 0..1000000000: objective=charge*(horizon+1)+makespan;
solve minimize objective;
output ["{\"starts\":",show(start),",\"pools\":",show(assigned),",\"load\":",show(load),",\"charge\":",show(charge),
        ",\"makespan\":",show(makespan),",\"objective\":",show(objective),"}\n"];
