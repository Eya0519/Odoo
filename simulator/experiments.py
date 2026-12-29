import copy
import statistics

import matplotlib.pyplot as plt

from simulator import (
    build_scenario, plan_initial, right_shift, edd, shiftsmart,
    late_orders, total_tardiness,
)

N_SCENARIOS = 30  # number of different random scenarios (seeds 1..30)


def run_one(seed):
    """Run B1, B2 and ShiftSmart on the same scenario. Returns (late, tardiness) for each."""
    machines, orders, breakdown = build_scenario(seed)
    plan_initial(machines, orders)

    o1 = copy.deepcopy(orders)
    o2 = copy.deepcopy(orders)
    o3 = copy.deepcopy(orders)

    right_shift(machines, o1, breakdown)
    edd(machines, o2, breakdown)
    shiftsmart(machines, o3, breakdown, w1=0, w2=2, w3=0)

    return {
        "B1 right-shift": (late_orders(o1), total_tardiness(o1)),
        "B2 EDD": (late_orders(o2), total_tardiness(o2)),
        "ShiftSmart": (late_orders(o3), total_tardiness(o3)),
    }


if __name__ == "__main__":
    names = ["B1 right-shift", "B2 EDD", "ShiftSmart"]
    late = {n: [] for n in names}
    tardy = {n: [] for n in names}

    for seed in range(1, N_SCENARIOS + 1):
        res = run_one(seed)
        for n in names:
            late[n].append(res[n][0])
            tardy[n].append(res[n][1])

    print(f"Results over {N_SCENARIOS} scenarios (M2 down 4 h at hour 10)")
    print(f"{'Method':<16}{'Late orders (mean)':>20}{'Tardiness h (mean)':>22}{'Std dev':>10}")
    for n in names:
        print(f"{n:<16}{statistics.mean(late[n]):>20.1f}"
              f"{statistics.mean(tardy[n]):>22.1f}{statistics.stdev(tardy[n]):>10.1f}")

    # In how many scenarios is ShiftSmart at least as good as EDD / better than B1?
    ss_vs_edd = sum(1 for a, b in zip(tardy["ShiftSmart"], tardy["B2 EDD"]) if a <= b)
    ss_vs_b1 = sum(1 for a, b in zip(tardy["ShiftSmart"], tardy["B1 right-shift"]) if a < b)
    print(f"ShiftSmart <= EDD in {ss_vs_edd}/{N_SCENARIOS} scenarios")
    print(f"ShiftSmart < B1 in {ss_vs_b1}/{N_SCENARIOS} scenarios")

    # Chart: mean values with standard deviation bars
    means_late = [statistics.mean(late[n]) for n in names]
    means_tardy = [statistics.mean(tardy[n]) for n in names]
    std_tardy = [statistics.stdev(tardy[n]) for n in names]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax1.bar(names, means_late, color="#4C78A8")
    ax1.set_title("Late orders, mean over scenarios")
    ax1.set_ylabel("Number of orders")
    ax2.bar(names, means_tardy, yerr=std_tardy, capsize=6, color="#E45756")
    ax2.set_title("Total tardiness (h), mean +/- std dev")
    ax2.set_ylabel("Hours")
    for ax, vals in ((ax1, means_late), (ax2, means_tardy)):
        for i, v in enumerate(vals):
            ax.text(i, v, f"{v:.1f}", ha="center", va="bottom")
    fig.suptitle(f"ShiftSmart prototype over {N_SCENARIOS} scenarios")
    fig.tight_layout()
    plt.show()
