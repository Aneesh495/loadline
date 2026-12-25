% Rolling re-optimization on a shared absolute slot calendar.
% A job begun before cutover is immutable, even if it crosses the frontier.
% The original pool optimizer remains the authority for every slot and cost.
include "pools.mzn";
include "handover.mzn";
