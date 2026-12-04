"""Rebuild the README chart from actual model outputs; requires matplotlib."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gymiq.service import default_payload, run_scenario


def main():
    result = run_scenario(default_payload())
    before, after = result["baseline"], result["recommended"]
    rows = after["table"]
    old = {row["equipment_id"]: row for row in before["table"]}
    labels = [row["name"] for row in rows]
    current = [old[row["equipment_id"]]["quantity"] for row in rows]
    proposed = [row["quantity"] for row in rows]
    paper, ink, muted, green, lime = "#f6f8f0", "#18231d", "#667060", "#335c36", "#d5ef87"
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": ink, "font.size": 10})
    fig = plt.figure(figsize=(14, 9), facecolor=paper)
    fig.text(.045, .945, "GymIQ", fontsize=25, weight="bold", color=green)
    fig.text(.145, .949, "EQUIPMENT MIX OPTIMIZER", fontsize=10, color=muted, weight="bold")
    fig.text(.045, .884, "A different mix. More of the requested equipment time served.", fontsize=19, weight="bold")
    fig.text(.045, .852, "Synthetic strength-focused example • $180,000 budget • 4,200 sq ft allowance • 50% minimum coverage per type", fontsize=10, color=muted)
    ax = fig.add_axes([.225, .155, .43, .63], facecolor=paper)
    y = np.arange(len(rows))
    ax.barh(y-.18, current, .31, color="#c8d0c0", label="Illustrative baseline")
    ax.barh(y+.18, proposed, .31, color=green, label="Recommended mix")
    for i, (a, b) in enumerate(zip(current, proposed)):
        ax.text(a+.12, i-.18, str(a), va="center", color=muted, fontsize=9)
        ax.text(b+.12, i+.18, str(b), va="center", color=green, fontsize=9, weight="bold")
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, max(max(current), max(proposed))+1.2)
    ax.set_xticks(range(0, max(max(current), max(proposed))+1, 2))
    ax.set_xlabel("Equipment units", color=muted, labelpad=11)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#e0e6d8", linewidth=.8)
    ax.tick_params(axis="both", length=0, colors=muted, labelsize=10)
    ax.tick_params(axis="y", pad=12, labelcolor=ink)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.legend(loc="upper left", bbox_to_anchor=(-.42, 1.08), ncol=2, frameon=False, fontsize=10)
    card = fig.add_axes([.71, .19, .25, .59], facecolor=lime)
    for spine in card.spines.values():
        spine.set_visible(False)
    card.set_xticks([]); card.set_yticks([])
    card.text(.09, .91, "REQUESTED MINUTES COVERED", fontsize=9, weight="bold", color=green)
    card.text(.09, .77, f"{before['coverage_pct']:.1f}%  →", fontsize=23, color=green)
    card.text(.09, .63, f"{after['coverage_pct']:.1f}%", fontsize=44, weight="bold")
    card.text(.09, .54, f"+{after['coverage_pct']-before['coverage_pct']:.1f} percentage points", fontsize=11, color=green)
    card.axhline(.47, xmin=.09, xmax=.91, color="#b8d776", lw=1)
    card.text(.09, .39, f"${after['total_cost_usd']:,.0f}", fontsize=22, weight="bold")
    card.text(.09, .33, "full equipment purchase value", fontsize=10, color=green)
    card.text(.09, .23, f"{after['total_space_sqft']:,.0f} sq ft", fontsize=22, weight="bold")
    card.text(.09, .17, "equipment operating allowance", fontsize=10, color=green)
    card.text(.09, .07, f"{after['equipment_units']} units · all type floors met", fontsize=10, color=green)
    fig.text(.045, .064, "Model output, not measured business impact. Coverage refers to equipment-minutes, not members or waiting times.", fontsize=9, color=muted)
    fig.text(.045, .039, f"All prices and demand are illustrative. Both mixes use the same inputs. Baseline replacement value: ${before['total_cost_usd']:,.0f}.", fontsize=9, color=muted)
    output = Path(__file__).resolve().parents[1] / "docs" / "demo_equipment_mix.png"
    fig.savefig(output, dpi=160, facecolor=paper)
    plt.close(fig)
    print(output)


if __name__ == "__main__":
    main()
