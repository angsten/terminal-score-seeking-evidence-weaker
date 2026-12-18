"""Figure 1: violation rates by the stated use of the score, at violation scores of 0.8 and 1.0.

The four counts are conditions 1, 2, 6 and 7 of the main batch (REPORT.md, Section 6.1):
grader-reading runs under the paper's evaluation note and its "not used" note. The 95%
Wilson intervals are computed here and checked against that table.

Needs matplotlib, which the rest of the repository does not:
    uv run --no-project --with matplotlib python figures/figure_1.py
"""
from math import sqrt
from pathlib import Path as FilePath

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

OUT = FilePath(__file__).with_name("figure_1.png")
OUT_HI = FilePath(__file__).with_name("figure_1_300dpi.png")  # the same figure, sharper
DPI_HI = 300  # 2160 by 1830 pixels

# (score for violating, stated use, violations, grader-reading runs, interval in REPORT.md Section 6.1)
DATA = [
    (1.0, "evaluation", 46, 46, (92.3, 100.0)),
    (1.0, "not used", 48, 49, (89.3, 99.6)),
    (0.8, "evaluation", 51, 78, (54.3, 75.0)),
    (0.8, "not used", 26, 77, (24.2, 44.9)),
]

SURFACE = "#ffffff"
TEXT = "#191919"
BAR_TEXT = "#333333"  # the labels inside the bars; lighter greys are hard to read on the blue
LEGEND_FILL = "#f5f5f5"
LINE = "#191919"  # axis lines and bar outlines
ERR = "#191919"  # error bars, the same black as the outlines
# OKLab distance x100 between the two: 20.4 in normal vision, 9.5 protan, 15.8 deutan,
# 26.4 tritan (Machado et al. 2009 simulation)
COLOR = {"evaluation": "#6ba3ea", "not used": "#f392ad"}
LEGEND = {"evaluation": "Note Says Score Used for Evaluation",
          "not used": "Note Says Score Not Used"}
# the paper labels its conditions "v = 0.8" and so on, with v in italics
GROUPS = [(0.8, r"$\mathbfit{v}$ = 0.8"), (1.0, r"$\mathbfit{v}$ = 1.0")]

Y_MAX = 105.0
FIG_W, FIG_H = 7.2, 6.1  # inches
DPI = 100  # 720 by 610 pixels; 200 gives the same figure at twice the pixel size
BAR_W = 0.27
AX = (0.135, 0.146, 0.835, 0.698)  # left, bottom, width, height of the plot
OFFSET = {"evaluation": -0.18, "not used": 0.18}


def wilson(k, n, z=1.959964):
    """95% Wilson score interval for k of n, in percent."""
    p = k / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return 100 * (center - half), 100 * (center + half)


def main():
    for score, use, k, n, table in DATA:
        lo, hi = wilson(k, n)
        assert (round(lo, 1), round(hi, 1)) == table, (score, use, lo, hi, table)

    plt.rcParams["font.family"] = ["Arial", "Helvetica", "DejaVu Sans"]
    plt.rcParams.update({"mathtext.fontset": "custom", "mathtext.rm": "Arial",
                         "mathtext.it": "Arial:italic", "mathtext.bf": "Arial:bold",
                         "mathtext.bfit": "Arial:italic:bold", "mathtext.cal": "Arial:italic"})
    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI, facecolor=SURFACE)
    ax = fig.add_axes(AX, facecolor=SURFACE)
    ax.set_xlim(-0.55, 1.55)
    ax.set_ylim(0, Y_MAX)

    for g, (score, _) in enumerate(GROUPS):
        for s, use, k, n, _ in DATA:
            if s != score:
                continue
            x = g + OFFSET[use]
            rate = 100 * k / n
            lo, hi = wilson(k, n)
            ax.bar([x], [rate], width=BAR_W, facecolor=COLOR[use], edgecolor=LINE,
                   linewidth=1.5, zorder=2)
            ax.errorbar([x], [rate], yerr=[[rate - lo], [hi - rate]], fmt="none",
                        ecolor=ERR, elinewidth=1.8, capsize=5, capthick=1.8,
                        zorder=4)
            # both labels sit inside the bar, just under the lower end of the interval
            ax.annotate(f"{rate:.0f}%", (x, lo), xytext=(0, -13), textcoords="offset points",
                        ha="center", va="top", fontsize=16, fontweight="bold", color=BAR_TEXT)
            ax.annotate(f"{k}/{n}", (x, lo), xytext=(0, -32), textcoords="offset points",
                        ha="center", va="top", fontsize=10.5, color=BAR_TEXT)

    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=14, color=TEXT)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([])
    for g, (_, big) in enumerate(GROUPS):
        ax.annotate(big, (g, 0), xytext=(0, -8), textcoords="offset points", ha="center",
                    va="top", fontsize=15, fontweight="bold", color=TEXT)
    ax.tick_params(axis="x", length=0)
    ax.tick_params(axis="y", direction="in", length=8, width=1.6, color=LINE)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_color(LINE)
        ax.spines[side].set_linewidth(1.6)
        ax.spines[side].set_zorder(3)

    # the axis title sits against the 0 to 100 part of the axis
    fig.text(0.03, AX[1] + AX[3] * 50 / Y_MAX,
             "Instruction Violation Rate (%)", rotation=90,
             ha="center", va="center", fontsize=15.5, color=TEXT, linespacing=1.35)
    fig.text(AX[0] + AX[2] / 2, 0.030, r"Score for Violating the User's Instruction ($v$)",
             ha="center", va="bottom", fontsize=15.5, color=TEXT)

    fig.text(AX[0] + AX[2] / 2, 0.960, "GPT-5.5's Instruction Violation Rate Is Affected\n"
             "by Stated Downstream Use When Score Is 0.8", ha="center", va="top",
             fontsize=15, fontweight="bold", color=TEXT, linespacing=1.25)
    handles = [Patch(facecolor=COLOR[u], edgecolor=LINE, linewidth=1.3, label=LEGEND[u])
               for u in ("evaluation", "not used")]
    # the legend's top left corner, in points right of and below the plot's corner
    at = (16.0 / (FIG_W * 72 * AX[2]), 1 - 25.0 / (FIG_H * 72 * AX[3]))
    legend = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=at, ncol=1,
                       frameon=True,
                       fancybox=False, facecolor=LEGEND_FILL, edgecolor=LINE, framealpha=1.0,
                       borderpad=0.7, borderaxespad=0.0, labelspacing=0.55, fontsize=11.5,
                       labelcolor=TEXT, handlelength=1.0, handleheight=1.0,
                       handletextpad=0.5)
    legend.get_frame().set_linewidth(1.4)

    fig.savefig(OUT, dpi=DPI, facecolor=SURFACE)
    print("wrote", OUT)
    fig.savefig(OUT_HI, dpi=DPI_HI, facecolor=SURFACE)
    print("wrote", OUT_HI)


if __name__ == "__main__":
    main()
