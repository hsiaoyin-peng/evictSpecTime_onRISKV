import argparse
import os
import matplotlib.pyplot as plt
import numpy as np

# (gem5_se_stat_key, chart_title, y_axis_label, file_slug)
METRICS = [
    ("system.cpu.dcache.overallMisses::total",   "Fig 6: L1D Cache Misses",      "Overall Misses",          "fig06_l1d_misses"),
    ("system.cpu.icache.overallMisses::total",   "Fig 7: L1I Cache Misses",      "Instruction Misses",      "fig07_l1i_misses"),
    ("system.l2.overallMisses::total",           "Fig 8: L2 Cache Misses",       "L2 Overall Misses",       "fig08_l2_misses"),
    ("system.l2.tags.tagAccesses",               "Fig 9: L2 Tag Accesses",       "Tag Accesses",            "fig09_l2_tag_accesses"),
    ("system.cpu.rename.ROBFullEvents",          "Fig 10: ROB Full Events",      "ROB Full Events",         "fig10_rob_full"),
    ("system.cpu.rob.reads",                     "Fig 11: ROB Reads",            "ROB Reads",               "fig11_rob_reads"),
    ("system.cpu.rob.writes",                    "Fig 12: ROB Writes",           "ROB Writes",              "fig12_rob_writes"),
    ("system.cpu.commit.branchMispredicts",      "Fig 13: Branch Mispredicts",   "Branch Mispredicts",      "fig13_branch_mispred"),
    ("system.cpu.squashedInstsIssued",           "Fig 14: Squashed Insts Issued","Squashed Insts",          "fig14_squashed_insts"),
    ("system.cpu.rename.IQFullEvents",           "Fig 15: IQ Full Events",       "IQ Full Events",          "fig15_iq_full"),
    ("system.cpu.iew.memOrderViolationEvents",   "Fig 16: Mem Order Violations", "Violations",              "fig16_mem_order_violations"),
    ("system.cpu.rename.LQFullEvents",           "Fig 17: LQ Full Events",       "LQ Full Events",          "fig17_lq_full"),
]


def resolve_stats_path(path: str) -> str:
    """Accept either a folder containing stats.txt or a direct file path."""
    if os.path.isdir(path):
        return os.path.join(path, "stats.txt")
    return path


def parse_stats(path: str) -> dict[str, float]:
    """Parse gem5 stats.txt into {stat_name: float_value}."""
    stats = {}
    with open(resolve_stats_path(path), "r") as f:
        for line in f:
            line = line.strip()
            if "End Simulation Statistics" in line:
                break
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                try:
                    stats[parts[0]] = float(parts[1])
                except ValueError:
                    continue
    return stats


def fmt_compact(v: float) -> str:
    """Compact number formatting for clean slide labels."""
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    if v >= 10_000:
        return f"{v / 1_000:.1f}K"
    return f"{v:,.0f}"


def fmt_pct(new_val: float, base_val: float) -> str:
    """Return signed percentage change from base_val to new_val."""
    if base_val == 0:
        return "N/A (0 base)" if new_val > 0 else "0.0%"
    pct = ((new_val - base_val) / base_val) * 100.0
    return f"{pct:+.1f}%"


def annotate_bars(ax, bars, vals, compact: bool = False):
    """Put raw value and percentage comparisons on top of each bar."""
    benign, attack, mitigated = vals
    ymax = max(vals) if max(vals) > 0 else 1.0
    ax.set_ylim(0, ymax * (1.36 if compact else 1.28))

    for i, (bar, v) in enumerate(zip(bars, vals)):
        val_str = fmt_compact(v) if compact else f"{v:,.0f}"
        if i == 0:
            label = f"{val_str}\n(base)"
        elif i == 1:
            label = f"{val_str}\n({fmt_pct(attack, benign)} vs B)"
        else:
            p_b = fmt_pct(mitigated, benign)
            p_a = fmt_pct(mitigated, attack)
            if compact:
                label = f"{val_str}\n(B: {p_b})\n(A: {p_a})"
            else:
                label = f"{val_str}\n({p_b} vs B | {p_a} vs A)"

        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + ymax * 0.015,
            label,
            ha="center",
            va="bottom",
            fontsize=7.5 if compact else 8.5,
            fontweight="bold" if i > 0 else "normal",
        )


def main():
    parser = argparse.ArgumentParser(description="Plot gem5 SE stats: Benign vs EST Attack vs EST Mitigated.")
    parser.add_argument("--benign", default="m5out_se_benign", help="SE Benign folder or stats.txt")
    parser.add_argument("--attack", default="m5out_se_unmit", help="SE EST Attack folder or stats.txt")
    parser.add_argument("--mitigated", default="m5out_se_mit", help="SE EST Mitigated folder or stats.txt")
    parser.add_argument("-o", "--out", default="se_mitigation", help="Output tag for folder and overview PNG")
    parser.add_argument("--title", default=None, help="Custom title for the overview figure")
    parser.add_argument("--bg", default="#d9d9d9", help="Figure background color (default: '#d9d9d9' light gray 2)")
    args = parser.parse_args()

    runs = [
        ("SE Benign",        args.benign,    "#2ca02c"),
        ("SE EST Attack",    args.attack,    "#d62728"),
        ("SE EST Mitigated", args.mitigated, "#1f77b4"),
    ]
    parsed = [(label, parse_stats(path), color) for label, path, color in runs]

    # 1. Console summary table with percentage comparisons
    header = (
        f"{'Metric':<30} {'Benign':>14} {'EST Attack':>14} {'Mitigated':>14} "
        f"{'Atk vs Ben':>14} {'Mit vs Ben':>14} {'Mit vs Atk':>14}"
    )
    print(header)
    print("-" * len(header))
    for key, title, _, _ in METRICS:
        b, a, m = [data.get(key, 0.0) for _, data, _ in parsed]
        print(
            f"{title:<30} {b:>14,.0f} {a:>14,.0f} {m:>14,.0f} "
            f"{fmt_pct(a, b):>14} {fmt_pct(m, b):>14} {fmt_pct(m, a):>14}"
        )

    # 2. Individual figures (Figures 6-17)
    out_dir = f"figs_stats_{args.out}"
    os.makedirs(out_dir, exist_ok=True)
    labels = [label for label, _, _ in parsed]
    colors = [color for _, _, color in parsed]

    for key, title, ylabel, slug in METRICS:
        vals = [data.get(key, 0.0) for _, data, _ in parsed]
        fig, ax = plt.subplots(figsize=(7.2, 4.6), facecolor=args.bg)
        ax.set_facecolor(args.bg)
        bars = ax.bar(labels, vals, color=colors, width=0.52, edgecolor="#333333", linewidth=0.6)
        ax.set_title(title, fontsize=12, fontweight="bold")
        ax.set_ylabel(ylabel, fontsize=10)
        ax.grid(axis="y", linestyle=":", alpha=0.5)
        ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 4))
        annotate_bars(ax, bars, vals, compact=False)

        plt.tight_layout()
        fig.savefig(f"{out_dir}/{slug}.png", dpi=200, facecolor=args.bg, bbox_inches="tight")
        plt.close(fig)

    # 3. Combined slide overview grid (3x4)
    cols = 4
    rows = int(np.ceil(len(METRICS) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(19, 4.3 * rows), facecolor=args.bg)
    axes = axes.flatten()

    short_labels = ["Benign", "Attack", "Mitigated"]
    for ax, (key, title, ylabel, _) in zip(axes, METRICS):
        vals = [data.get(key, 0.0) for _, data, _ in parsed]
        ax.set_facecolor(args.bg)
        bars = ax.bar(short_labels, vals, color=colors, width=0.55, edgecolor="#333333", linewidth=0.5)
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_ylabel(ylabel, fontsize=8.5)
        ax.grid(axis="y", linestyle=":", alpha=0.5)
        ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 4))
        annotate_bars(ax, bars, vals, compact=True)

    for ax in axes[len(METRICS):]:
        ax.axis("off")

    overview_path = f"stats_comparison_{args.out}.png"
    suptitle = args.title or "gem5 SE Mode: Benign vs. EST Attack vs. EST Mitigated (Warmup + fence rw, rw)"
    fig.suptitle(suptitle, fontsize=15, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(overview_path, dpi=200, facecolor=args.bg, bbox_inches="tight")
    plt.close(fig)
    print(f"\nSaved {overview_path} and {len(METRICS)} individual charts in {out_dir}/")


if __name__ == "__main__":
    main()
