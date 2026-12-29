"""ShiftSmart engine: pure Python, no Odoo imports.

All times are floats in HOURS, measured from t0 (the moment of the breakdown).
The logic is the same as ShiftSmart v2 in the simulator, so the Odoo module
and the experiments use exactly the same algorithm.
"""
import math
import statistics
from dataclasses import dataclass, field
from typing import List


@dataclass
class Op:
    id: int
    duration: float          # hours
    due: float               # hours from t0
    priority: int            # 0 normal, 1 high, 2 urgent
    machine: int             # current work center id
    eligible: List[int] = field(default_factory=list)   # work centers that can take it
    orig_start: float = 0.0
    start: float = 0.0
    end: float = 0.0


def replan(ops, free_at, broken, breakdown_hours, method="shiftsmart",
           w1=1.0, k=0.5, w3=1.0):
    """Place every op, return the ops with start/end/machine filled in.

    free_at         : {work center id: hour at which it becomes free}
    broken          : id of the work center that is down
    breakdown_hours : the breakdown lasts from hour 0 to this hour
    method          : "shiftsmart" (new plan) or "rightshift" (what Odoo does today)
    """
    free_at = dict(free_at)
    free_at[broken] = max(free_at.get(broken, 0.0), breakdown_hours)
    todo = list(ops)
    pbar = statistics.mean(o.duration for o in todo) if todo else 1.0

    def index(o, now):
        if method == "rightshift":
            return -o.orig_start                     # keep the original order
        slack = o.due - now - o.duration
        urgency = math.exp(-max(slack, 0.0) / (k * pbar))
        return (1 + w1 * o.priority) * urgency * (1.0 / o.duration) ** w3

    while todo:
        now = min(free_at.values())
        todo.sort(key=lambda o: (index(o, now), o.priority, -o.due), reverse=True)
        o = todo.pop(0)
        candidates = [o.machine] if method == "rightshift" else (o.eligible or [o.machine])
        best = min(candidates, key=lambda m: free_at[m] + o.duration)
        o.machine = best
        o.start = free_at[best]
        o.end = o.start + o.duration
        free_at[best] = o.end
    return ops


def tardiness(ops):
    return sum(max(0.0, o.end - o.due) for o in ops)


def late_count(ops):
    return sum(1 for o in ops if o.end > o.due + 1e-9)


def cost(ops, penalties):
    return sum(penalties[o.priority] * max(0.0, o.end - o.due) for o in ops)
