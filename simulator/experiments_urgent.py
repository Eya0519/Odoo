import copy
import statistics
import time

import matplotlib.pyplot as plt

from simulator import (
    WorkOrder, build_scenario, plan_initial, right_shift, edd, shiftsmart,
    late_orders, total_tardiness,
)

N_SCENARIOS = 30
URGENT_ID = 999


def add_urgent_order(orders, breakdown):
    """An urgent order (priority 2, 3 h) arrives at the moment of the breakdown.
    Its deadline is 8 h later. It is added to the end of the order list, like a
    new order created in Odoo."""
    urgent = WorkOrder(
        id=URGENT_ID, duration=3, due=breakdown.start + 8, priority=2,
        machine="M1", start=breakdown.start, end=breakdown.start + 3,
    )
    orders.append(urgent)


def urgent_delay(orders):
    """Hours of lateness of the urgent order."""
    for o in orders:
        if o.id == URGENT_ID:
            return max(0, o.end - o.due)
    return 0


def utilization(orders, machines):
    """Share of machine time spent working, until the last order ends."""
    busy = sum(o.duration for o in orders)
    makespan = max(o.end for o in orders)
    return 100 * busy / (len(machines) * makespan)


def run_method(method, machines, orders, breakdown, **kwargs):
    copy_orders = copy.deepcopy(orders)
    t0 = time.perf_counter()
    method(machines, copy_orders, breakdown, **kwargs)
    elapsed_ms = 1000 * (time.perf_counter() - t0)
    return {
        "late": late_orders(copy_orders),
        "tardiness": total_tardiness(copy_orders),
        "urgent": urgent_delay(copy_orders),
        "util": utilization(copy_orders, machines),
        "ms": elapsed_ms,
    }


def run_one(seed, ss_weights):
    machines, orders, breakdown = build_scenario(seed)
    plan_initial(machines, orders)
    add_urgent_order(orders, breakdown)
    return {
        "B1 right-shift": run_method(right_shift, machines, orders, breakdown),
        "B2 EDD": run_method(edd, machines, orders, breakdown),
        "ShiftSmart": run_method(shiftsmart, machines, orders, breakdown, **ss_weights),
    }


def run_all(ss_weights, seeds):
    names = ["B1 right-shift", "B2 EDD", "ShiftSmart"]
    keys = ["late", "tardiness", "urgent", "util", "ms"]
    data = {n: {k: [] for k in keys} for n in names}
    for seed in seeds:
        res = run_one(seed, ss_weights)
        for n in names:
            for k in keys:
                data[n][k].append(res[n][k])
    return names, data


def print_table(title, names, data):
    print(title)
    print(f"{'Method':<16}{'Late':>7}{'Tardiness h':>13}{'Urgent delay h':>16}{'Utilization %':>15}{'Time ms':>10}")
    for n in names:
        d = data[n]
        print(f"{n:<16}{statistics.mean(d['late']):>7.1f}"
              f"{statistics.mean(d['tardiness']):>13.1f}"
              f"{statistics.mean(d['urgent']):>16.1f}"
              f"{statistics.mean(d['util']):>15.1f}"
              f"{statistics.mean(d['ms']):>10.2f}")
    print()


def show_chart(data0, data1):
    """Four panels comparing B1, EDD and the two ShiftSmart versions."""
    labels = ["B1", "EDD", "SS w1=0", "SS w1=3"]
    colors = ["#9E9E9E", "#4C78A8", "#72B7B2", "#E45756"]
    sources = [
        data0["B1 right-shift"], data0["B2 EDD"],
        data0["ShiftSmart"], data1["ShiftSmart"],
    ]

    def mean_of(key):
        return [statistics.mean(d[key]) for d in sources]

    panels = [
        ("Late orders (mean)", "late", False),
        ("Total tardiness, hours (mean)", "tardiness", False),
        ("Urgent order delay, hours (mean)", "urgent", False),
        ("Machine utilization, % (mean)", "util", False),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    for ax, (title, key, log) in zip(axes.flat, panels):
        vals = mean_of(key)
        ax.bar(labels, vals, color=colors)
        ax.set_title(title)
        if log:
            ax.set_yscale("log")
        for i, v in enumerate(vals):
            ax.text(i, v, f"{v:.1f}", ha="center", va="bottom")
    fig.suptitle("Scenarios with an urgent order arriving at the breakdown (30 scenarios)")
    fig.tight_layout()
    fig.savefig("chart_urgent.png", dpi=150)
    plt.show()


if __name__ == "__main__":
    seeds = range(1, N_SCENARIOS + 1)

    # Test 1: ShiftSmart ignoring priority (best setting so far)
    names, data0 = run_all({"w1": 0, "w2": 2, "w3": 0}, seeds)
    print_table(f"Urgent order, {N_SCENARIOS} scenarios, ShiftSmart w1=0 (priority ignored)", names, data0)

    # Test 2: ShiftSmart using priority
    _, data1 = run_all({"w1": 3, "w2": 2, "w3": 0}, seeds)
    print_table(f"Urgent order, {N_SCENARIOS} scenarios, ShiftSmart w1=3 (priority used)", names, data1)

    show_chart(data0, data1)
