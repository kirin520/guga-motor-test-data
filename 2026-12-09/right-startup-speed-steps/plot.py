import json
from pathlib import Path
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fonts
import matplotlib.pyplot as plt
import numpy as np

from analyze import ROOT, load_log, sample_series

yahei = Path("C:/Windows/Fonts/msyh.ttc")
if yahei.is_file():
    fonts.fontManager.addfont(yahei)
    plt.rcParams["font.family"] = fonts.FontProperties(fname=yahei).get_name()
plt.rcParams.update({"axes.unicode_minus": False, "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.labelcolor": "#364153",
                     "xtick.color": "#465368", "ytick.color": "#465368", "text.color": "#172236"})

POS = "#1466BB"
NEG = "#9C3A15"
data = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
fig, axes = plt.subplots(2, 2, figsize=(11.7, 7.6), constrained_layout=True)
fig.suptitle("右轮架空实测｜前馈＋PI 与固定测速窗口", fontsize=17,
             fontweight="bold", x=0.07, ha="left")


def series(trial, anchor):
    raw = load_log(ROOT / trial["trial"] / "feedback.jsonl")
    rows = sample_series(raw, trial["direction"], anchor)
    result = np.array([(r["ms"] / 1000, r["mt"]) for r in rows])
    return result[:, 0], result[:, 1]


def group(ax, trials, color, target_at, bounds, label):
    if not trials:
        return
    grid = np.arange(*bounds, 0.01)
    curves = []
    for trial, anchor in trials:
        x, y = series(trial, anchor)
        mask = (x >= bounds[0]) & (x <= bounds[1])
        ax.plot(x[mask], y[mask], color=color, lw=0.9, alpha=0.23)
        curves.append(np.interp(grid, x, y))
    ax.plot(grid, np.median(curves, axis=0), lw=1.8, color=color, label=f"{label} (n={len(trials)})")
    ax.axhline(target_at, color="#718096", lw=0.8, ls="--", zorder=0)


def base(ax, title, xlim, ylim):
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", pad=12)
    ax.set(xlim=xlim, ylim=ylim, ylabel="MT 输出轴轮速幅值（rpm）",
           xlabel="自节点接受目标起（s）")
    ax.axvline(0, color="#718096", lw=0.8, ls=":")
    ax.grid(axis="y", color="#DFE5ED", linewidth=0.6, alpha=0.95)
    ax.set_axisbelow(True)


for ax, sign, clr, title in zip(axes[0], (1, -1), (POS, NEG), ("+10 rpm 静止起动", "−10 rpm 静止起动")):
    base(ax, title, (-0.15, 5.0), (-0.7, 25.5))
    items = [(t, t["startup"]["targetAcceptedUs"]) for t in data["trials"]
             if "startup" in t and t["case"] == "startup" and t["direction"] == sign and not t["interrupted"]]
    group(ax, items, clr, 10, (-0.15, 5.0), "中位数")
    if items:
        ax.legend(loc="upper right", frameon=False)

for index, ax in enumerate(axes[1]):
    old, new = (10, 20) if index == 0 else (20, 10)
    base(ax, f"转动中 {old} → {new} rpm", (-0.33, 2.2), (0, 27))
    for sign, color, label in ((1, POS, "正转"), (-1, NEG, "反转")):
        items = [(t, t["steps"][index]["targetAcceptedUs"]) for t in data["trials"]
                 if "steps" in t and t["direction"] == sign and not t["interrupted"]]
        group(ax, items, color, new, (-0.33, 2.2), label)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="upper right", frameon=False)

fig.savefig(ROOT / "right-startup-and-speed-steps.png", dpi=156, facecolor="#FFFFFF")
