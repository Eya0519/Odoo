"""ShiftSmart v2: multiplicative score, calibrated on separate seeds.

score = (1 + w1 * priority) * urgency * (1 / duration) ** w3
urgency = exp(-max(slack, 0) / (k * mean_duration))   -> 1 when late, near 0 when slack is large

Priority and urgency MULTIPLY: an order goes first when it is both expensive
to delay and close to its deadline.
"""
import copy
import itertools
import math
import statistics
import time

import matplotlib.pyplot as plt

from simulator import (
    build_scenario, plan_initial, right_shift, edd, late_orders, total_tardiness,
)
from experiments_urgent import add_urgent_order, utilization
from experiments_cost import PENALTY_SETS, weighted_tardiness

CALIB_SEEDS = range(101, 131)   # used ONLY to choose parameters
TEST_SEEDS = range(1, 31)       # used ONLY to evaluate
CALIB_PENALTIES = PENALTY_SETS["moderate (1, 3, 10)"]  # fixed in advance


def _reschedule(machines, orders, breakdown, index_fn):
    """Freeze started orders, then place the rest by decreasing index."""
    b_start = breakdown.start
    b_end = breakdown.start + breakdown.duration
    frozen = [o for o in orders if o.start < b_start]
    todo = [o for o in orders if o.start >= b_start]
    free_at = {m: 0 for m in machines}
    for o in frozen:
        free_at[o.machine] = max(free_at[o.machine], o.end)
    free_at[breakdown.machine] = max(free_at[breakdown.machine], b_end)
    pbar = statistics.mean(o.duration for o in todo) if todo else 1.0

    while todo:
        now = min(free_at.values())
        todo.sort(key=lambda o: (index_fn(o, now, pbar), o.priority, -o.due), reverse=True)
        o = todo.pop(0)
        best = min(machines, key=lambda m: free_at[m] + o.duration)
        o.machine = best
        o.start = free_at[best]
        o.end = o.start + o.duration
        free_at[best] = o.end


def shiftsmart2(machines, orders, breakdown, w1=1.0, k=1.0, w3=0.0):
    def index(o, now, pbar):
        slack = o.due - now - o.duration
        urgency = math.exp(-max(slack, 0) / (k * pbar))
        return (1 + w1 * o.priority) * urgency * (1 / o.duration) ** w3
    _reschedule(machines, orders, breakdown, index)


def atc(machines, orders, breakdown, k=1.0, pen=CALIB_PENALTIES):
    """Literature comparator: Apparent Tardiness Cost, weights = penalties."""
    def index(o, now, pbar):
        slack = max(0, o.due - now - o.duration)
        return (pen[o.priority] / o.duration) * math.exp(-slack / (k * pbar))
    _reschedule(machines, orders, breakdown, index)


def evaluate(method, kwargs, seeds):
    out = {"late": [], "hours": [], "util": [], "ms": [], "cost": {s: [] for s in PENALTY_SETS}}
    for seed in seeds:
        machines, orders, breakdown = build_scenario(seed)
        plan_initial(machines, orders)
        add_urgent_order(orders, breakdown)
        o = copy.deepcopy(orders)
        t0 = time.perf_counter()
        method(machines, o, breakdown, **kwargs)
        out["ms"].append(1000 * (time.perf_counter() - t0))
        out["util"].append(utilization(o, machines))
        out["late"].append(late_orders(o))
        out["hours"].append(total_tardiness(o))
        for s, pen in PENALTY_SETS.items():
            out["cost"][s].append(weighted_tardiness(o, pen))
    return out


def calibrate(method, grid):
    """Pick the parameters with the lowest mean cost on the calibration seeds."""
    best, best_cost = None, float("inf")
    for params in grid:
        r = evaluate(method, params, CALIB_SEEDS)
        c = statistics.mean(r["cost"]["moderate (1, 3, 10)"])
        if c < best_cost:
            best, best_cost = params, c
    return best, best_cost


def wilcoxon_text(a, b):
    try:
        from scipy.stats import wilcoxon
    except ImportError:
        return "scipy not installed (pip install scipy)"
    if all(x == y for x, y in zip(a, b)):
        return "identical results, no test"
    better = sum(1 for x, y in zip(a, b) if x < y)
    worse = sum(1 for x, y in zip(a, b) if x > y)
    p = wilcoxon(a, b).pvalue
    return f"better in {better}, worse in {worse}, equal in {len(a) - better - worse}, p = {p:.3f}"


def show_chart(res):
    """Four panels summarising the test on seeds 1-30."""
    names = list(res)
    short = {"B1 right-shift": "B1", "B2 EDD": "EDD", "ATC": "ATC",
             "ShiftSmart v2 (w1=0)": "SS v2\n(w1=0)", "ShiftSmart v2": "ShiftSmart\nv2"}
    colors = {"B1 right-shift": "#9E9E9E", "B2 EDD": "#4C78A8", "ATC": "#B279A2",
              "ShiftSmart v2 (w1=0)": "#72B7B2", "ShiftSmart v2": "#E45756"}
    sets = list(PENALTY_SETS)
    moderate = sets[0]

    fig, axes = plt.subplots(2, 2, figsize=(12, 8.5))
    (ax1, ax2), (ax3, ax4) = axes

    # 1. late orders
    vals = [statistics.mean(res[n]["late"]) for n in names]
    ax1.bar([short[n] for n in names], vals, color=[colors[n] for n in names])
    for i, v in enumerate(vals):
        ax1.text(i, v, f"{v:.1f}", ha="center", va="bottom")
    ax1.set_title("Late orders (mean, lower is better)")

    # 2. cost by penalty set, without B1
    shown = [n for n in names if n != "B1 right-shift"]
    width = 0.2
    for i, n in enumerate(shown):
        v = [statistics.mean(res[n]["cost"][s]) for s in sets]
        xs = [j + (i - 1.5) * width for j in range(len(sets))]
        ax2.bar(xs, v, width, label=short[n].replace("\n", " "), color=colors[n])
        for x, y in zip(xs, v):
            ax2.text(x, y, f"{y:.0f}", ha="center", va="bottom", fontsize=8)
    ax2.set_xticks(range(len(sets)))
    ax2.set_xticklabels([s.split(" (")[0] + "\n(" + s.split("(")[1] for s in sets])
    b1 = [statistics.mean(res["B1 right-shift"]["cost"][s]) for s in sets]
    ax2.set_xlabel("B1 is off the chart: " + " / ".join(f"{v:.0f}" for v in b1))
    ax2.legend(loc="upper center", fontsize=8)
    ax2.set_title("Mean cost by penalty set (lower is better)")

    # 3. scenario by scenario: EDD cost minus ShiftSmart v2 cost
    diff = [e - s for e, s in zip(res["B2 EDD"]["cost"][moderate], res["ShiftSmart v2"]["cost"][moderate])]
    ax3.hist(diff, bins=15, color="#E45756")
    ax3.axvline(0, color="black", linewidth=1)
    better = sum(1 for d in diff if d > 0)
    worse = sum(1 for d in diff if d < 0)
    ax3.set_title(f"Per scenario, EDD cost minus ShiftSmart v2 cost\n(right of 0 = ShiftSmart cheaper: {better} better, {worse} worse)")
    ax3.set_xlabel("Cost saved by ShiftSmart v2 in one scenario")
    ax3.set_ylabel("Number of scenarios")

    # 4. utilization
    vals = [statistics.mean(res[n]["util"]) for n in names]
    ax4.bar([short[n] for n in names], vals, color=[colors[n] for n in names])
    for i, v in enumerate(vals):
        ax4.text(i, v, f"{v:.1f}", ha="center", va="bottom")
    ax4.set_title("Machine utilization, % (mean)")

    fig.suptitle("ShiftSmart v2, tested on 30 new scenarios (urgent order at the breakdown)")
    fig.tight_layout()
    fig.savefig("chart_v2.png", dpi=150)
    plt.show()


if __name__ == "__main__":
    w1s, ks, w3s = [0, 0.5, 1, 2, 4], [0.1, 0.25, 0.5, 1, 2], [0, 0.5, 1, 2]

    print("Calibrating on seeds 101-130 (objective: cost with penalties 1, 3, 10)...")
    best_ss, c1 = calibrate(shiftsmart2, [dict(w1=a, k=b, w3=c) for a, b, c in itertools.product(w1s, ks, w3s)])
    best_ss0, c2 = calibrate(shiftsmart2, [dict(w1=0, k=b, w3=c) for b, c in itertools.product(ks, w3s)])
    best_atc, c3 = calibrate(atc, [dict(k=b) for b in ks + [4]])
    print("  ShiftSmart v2 best parameters:", best_ss, f"(calibration cost {c1:.1f})")
    print("  ShiftSmart v2 with w1 = 0    :", best_ss0, f"(calibration cost {c2:.1f})")
    print("  ATC best parameters          :", best_atc, f"(calibration cost {c3:.1f})")
    for label, best in (("ShiftSmart v2", best_ss), ("ATC", best_atc)):
        for name, grid in (("k", ks + [4] if label == "ATC" else ks), ("w3", w3s)):
            if name in best and best[name] in (min(grid), max(grid)):
                print(f"  Note: {label} best {name} = {best[name]} is at the edge of the grid, extend the grid.")
    print()

    methods = {
        "B1 right-shift": (right_shift, {}),
        "B2 EDD": (edd, {}),
        "ATC": (atc, best_atc),
        "ShiftSmart v2 (w1=0)": (shiftsmart2, best_ss0),
        "ShiftSmart v2": (shiftsmart2, best_ss),
    }
    res = {n: evaluate(fn, kw, TEST_SEEDS) for n, (fn, kw) in methods.items()}

    print("TEST on seeds 1-30 (never used for calibration), urgent order included")
    head = f"{'Method':<22}{'Late':>7}{'Hours':>9}{'Util %':>8}{'ms':>7}"
    for s in PENALTY_SETS:
        head += f"{'Cost ' + s.split()[0]:>16}"
    print(head)
    for n in methods:
        line = f"{n:<22}{statistics.mean(res[n]['late']):>7.1f}{statistics.mean(res[n]['hours']):>9.1f}{statistics.mean(res[n]['util']):>8.1f}{statistics.mean(res[n]['ms']):>7.2f}"
        for s in PENALTY_SETS:
            line += f"{statistics.mean(res[n]['cost'][s]):>16.1f}"
        print(line)
    print()

    print("Paired Wilcoxon test on cost, ShiftSmart v2 versus EDD and versus ATC:")
    for s in PENALTY_SETS:
        print(f"  Penalties {s}:")
        print("    vs EDD:", wilcoxon_text(res["ShiftSmart v2"]["cost"][s], res["B2 EDD"]["cost"][s]))
        print("    vs ATC:", wilcoxon_text(res["ShiftSmart v2"]["cost"][s], res["ATC"]["cost"][s]))

    show_chart(res)
