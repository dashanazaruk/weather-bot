import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

BG = "#1c1c1e"
GRID = "#3a3a3c"
TEXT = "#d1d1d6"
TEMP = "#4fa3ff"
FEELS = "#8e8e93"
RAIN = "#5ac8fa"


def render_hourly_chart(hourly: dict, now_hour: float) -> bytes:
    hours, temps, feels, pops = hourly["hours"], hourly["temp"], hourly["feels"], hourly["pop"]

    fig, ax = plt.subplots(figsize=(8, 4), dpi=120)
    fig.patch.set_facecolor(BG)

    ax_rain = ax.twinx()
    ax_rain.bar(hours, pops, width=0.8, color=RAIN, alpha=0.2)
    ax_rain.set_ylim(0, 100)
    ax_rain.set_yticks([])
    ax_rain.set_facecolor(BG)
    ax.set_zorder(ax_rain.get_zorder() + 1)
    ax.patch.set_visible(False)

    ax.plot(hours, temps, color=TEMP, linewidth=2.6, label="Фактична")
    ax.plot(hours, feels, color=FEELS, linewidth=2, linestyle="--", label="Відчувається як")

    low, high = min(temps + feels), max(temps + feels)
    pad = max(2, (high - low) * 0.15)
    ax.set_ylim(low - pad, high + pad * 1.6)

    ax.axvline(now_hour, color=TEXT, linewidth=1, alpha=0.5)
    ax.text(now_hour, high + pad * 1.25, " зараз", color=TEXT, fontsize=9, va="center")

    i_min, i_max = temps.index(min(temps)), temps.index(max(temps))
    for i, va, dy in ((i_max, "bottom", 6), (i_min, "top", -6)):
        ax.annotate(
            f"{round(temps[i]):+d}°".replace("+0", "0"), (hours[i], temps[i]),
            textcoords="offset points", xytext=(0, dy), ha="center", va=va,
            color=TEMP, fontsize=10, fontweight="bold",
        )

    ax.set_xlim(-0.5, 23.5)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:+.0f}°".replace("+0", "0")))
    ax.grid(color=GRID, linewidth=0.8)
    ax.tick_params(colors=TEXT, labelsize=9)
    for axis in (ax, ax_rain):
        for spine in axis.spines.values():
            spine.set_visible(False)

    handles = ax.get_legend_handles_labels()[0] + [Patch(color=RAIN, alpha=0.35, label="Ймовірність опадів")]
    ax.legend(handles=handles, loc="upper left", frameon=False, labelcolor=TEXT, fontsize=9, ncol=3)

    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()
