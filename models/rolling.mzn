% Rolling re-optimization on a shared absolute slot calendar.
% A job begun before cutover is immutable, even if it crosses the frontier.
% The original pool optimizer remains the authority for every slot and cost.
include "pools.mzn";
int: cutover;
int: change_budget;
array[Jobs] of int: previous_starts;
array[Jobs] of int: previous_pools;
constraint assert(cutover in 1..horizon+1 /\ change_budget in 0..n,
                  "invalid rolling cutover or change budget");
constraint assert(forall(j in Jobs)(
    previous_starts[j]>=release[j] /\ previous_starts[j]+duration[j]<=deadline[j] /\
    previous_pools[j] in Pools), "invalid prior job window or pool");
constraint assert(forall(j in Jobs)(eligible[j,previous_pools[j]]=1),
                  "prior assignment is not eligible");
constraint assert(forall(e in Edges)(
    previous_starts[predecessor[e]]+duration[predecessor[e]]<=previous_starts[successor[e]]),
    "prior dependency violated");
set of int: Committed={j | j in Jobs where previous_starts[j]<cutover};
set of int: Pending=Jobs diff Committed;
constraint forall(j in Committed)(start[j]=previous_starts[j] /\ assigned[j]=previous_pools[j]);
constraint forall(j in Pending)(start[j]>=cutover);
array[Jobs] of var bool: changed;
constraint forall(j in Committed)(not changed[j]);
constraint forall(j in Pending)(changed[j]<->(start[j]!=previous_starts[j] \/ assigned[j]!=previous_pools[j]));
constraint sum(j in Pending)(bool2int(changed[j]))<=change_budget;
