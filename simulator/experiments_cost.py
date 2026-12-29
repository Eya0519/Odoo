import copy
import statistics

import matplotlib.pyplot as plt

from simulator import (
    build_scenario, plan_initial, right_shift, edd, shiftsmart,
    late_orders, total_tardiness,
)
from experiments_urgent import add_urgent_order

# Penalty per hour of lateness, by priority (0 normal, 1 high, 2 urgent).
# FIXED BEFORE RUNNING THE COMPARISON. Do not change them to favour ShiftSmart.
PENALTY_SETS = {
    "moderate (1, 3, 10)": {0: 1, 1: 3, 2: 10},
    "mild (1, 2, 4)":      {0: 1, 1: 2, 2: 4},
    "strong (1, 5, 20)":   {0: 1, 1: 5, 2: 20},
}

N_SCENARIOS = 30
TEST_SEEDS = range(1, N_SCENARIOS + 1)


def weighted_tardiness(orders, penalties):
    """Cost of lateness: sum of penalty(priority) x hours late."""
    return sum(penalties[o.priority] * max(0, o.end - o.due) for o in orders)


METHODS = {
    "B1 right-shift":      (right_shift, {}),
    "B2 EDD":              (edd, {}),
    "ShiftSmart w1=0":     (shiftsmart, {"w1": 0, "w2": 2, "w3": 0}),
    "ShiftSmart w1=1":     (shiftsmart, {"w1": 1, "w2": 2, "w3": 0}),
    "ShiftSmart w1=3":     (shiftsmart, {"w1": 3, "w2": 2, "w3": 0}),
}


def run_all(seeds, with_urgent=True):
    """Returns {method: {"hours": [...], "cost": {set_name: [...]}}}."""
    res = {m: {"hours": [], "cost": {s: [] for s in PENALTY_SETS}} for m in METHODS}
    for seed in seeds:
        machines, orders, breakdown = build_scenario(seed)
        plan_initial(machines, orders)
        if with_urgent:
            add_urgent_order(orders, breakdown)
        for name, (fn, kwargs) in METHODS.items():
            o = copy.deepcopy(orders)
            fn(machines, o, breakdown, **kwargs)
            res[name]["hours"].append(total_tardiness(o))
            for s, pen in PENALTY_SETS.items():
                res[name]["cost"][s].append(weighted_tardiness(o, pen))
    return res


def show(title, res):
    print(title)
    print(f"{'Method':<18}{'Hours':>9}", end="")
    for s in PENALTY_SETS:
        print(f"{'Cost ' + s.split()[0]:>16}", end="")
    print()
    for name in METHODS:
        print(f"{name:<18}{statistics.mean(res[name]['hours']):>9.1f}", end="")
        for s in PENALTY_SETS:
            print(f"{statistics.mean(res[name]['cost'][s]):>16.1f}", end="")
        print()
    print()


def wilcoxon_vs_edd(res, method, set_name):
    """Paired Wilcoxon test on cost: method versus EDD, same scenarios."""
    try:
        from scipy.stats import wilcoxon
    except ImportError:
        return "scipy not installed (pip install scipy)"
    a = res[method]["cost"][set_name]
    b = res["B2 EDD"]["cost"][set_name]
    if all(x == y for x, y in zip(a, b)):
        return "identical results, no test"
    stat, p = wilcoxon(a, b)
    better = sum(1 for x, y in zip(a, b) if x < y)
    worse = sum(1 for x, y in zip(a, b) if x > y)
    return f"better in {better}, worse in {worse}, equal in {len(a)-better-worse} scenarios, p = {p:.3f}"


SHORT = {
    "B1 right-shift": "B1",
    "B2 EDD": "EDD",
    "ShiftSmart w1=0": "SS w1=0",
    "ShiftSmart w1=1": "SS w1=1",
    "ShiftSmart w1=3": "SS w1=3",
}


def show_chart(res):
    """Left: mean cost for each penalty set (log scale, because B1 is far higher).
    Right: spread of the cost over the 30 scenarios, moderate penalties, without B1."""
    names = list(METHODS)
    sets = list(PENALTY_SETS)
    colors = ["#9E9E9E", "#4C78A8", "#72B7B2", "#F58518", "#E45756"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    shown = names[1:]  # B1 is far higher, it is written in a note instead
    width = 0.2
    for i, m in enumerate(shown):
        vals = [statistics.mean(res[m]["cost"][s]) for s in sets]
        xs = [j + (i - 1.5) * width for j in range(len(sets))]
        ax1.bar(xs, vals, width, label=SHORT[m], color=colors[i + 1])
        for x, v in zip(xs, vals):
            ax1.text(x, v, f"{v:.0f}", ha="center", va="bottom", fontsize=8)
    ax1.set_xticks(range(len(sets)))
    ax1.set_xticklabels([s.split(" (")[0] + "\n(" + s.split("(")[1] for s in sets])
    ax1.set_ylabel("Mean weighted tardiness (cost)")
    ax1.set_title("Mean cost by penalty set (lower is better)")
    b1 = [statistics.mean(res["B1 right-shift"]["cost"][s]) for s in sets]
    ax1.set_xlabel("B1 is off the chart: " + " / ".join(f"{v:.0f}" for v in b1))
    ax1.legend(loc="upper center")

    moderate = "moderate (1, 3, 10)"
    data = [res[m]["cost"][moderate] for m in shown]
    ax2.boxplot(data)
    ax2.set_xticklabels([SHORT[m] for m in shown])
    ax2.set_ylabel("Cost per scenario")
    ax2.set_title("Spread over 30 scenarios, penalties (1, 3, 10), without B1")

    fig.suptitle("Weighted tardiness with an urgent order arriving at the breakdown")
    fig.tight_layout()
    fig.savefig("chart_cost.png", dpi=150)
    plt.show()


if __name__ == "__main__":
    res = run_all(TEST_SEEDS, with_urgent=True)
    show(f"Weighted tardiness (cost), {N_SCENARIOS} scenarios with an urgent order", res)

    print("Paired Wilcoxon test versus EDD, on cost (lower = better):")
    for s in PENALTY_SETS:
        print(f"  Penalties {s}:")
        for m in ("ShiftSmart w1=0", "ShiftSmart w1=1", "ShiftSmart w1=3"):
            print(f"    {m}: {wilcoxon_vs_edd(res, m, s)}")

    show_chart(res)
