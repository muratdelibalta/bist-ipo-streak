"""Figure 1 of the progress report: the two decision times on the IPO timeline. A schematic, no data.

At t0 the offer documents are public (block O) with the recent market as of that time, R(t0); at t1 the allocation
results add demand (block D) and the recent market is taken again, R(t1). The class of the streak is known at the
close of the tenth trading day. The gaps are the medians of the dataset (t0 to t1: 7.9 days; t1 to the first trading
day: about 3 days).

    uv run python paper/progress_report/fig_pipeline.py      ->  paper/progress_report/fig_pipeline.{pdf,png}
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RED = "#b2182b"
GREY = "#555555"
OUT = Path(__file__).resolve().parent / "fig_pipeline"


def main() -> None:
    plt.rcParams.update({"font.size": 7, "font.family": "serif", "savefig.bbox": "tight",
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    fs, nl = 7, "\n"
    fig, ax = plt.subplots(figsize=(3.45, 1.45))
    ax.set_xlim(-0.2, 10.2)
    ax.set_ylim(-0.3, 3.4)
    ax.axis("off")

    y = 1.9
    ax.annotate("", xy=(10.05, y), xytext=(0.0, y), arrowprops=dict(arrowstyle="->", lw=0.8))
    marks = [(0.9, f"offer{nl}documents", "t0", f"O, R(t0)"),
             (2.95, f"subscription{nl}period", "", ""),
             (5.3, f"allocation{nl}results", "t1", f"+ D, R(t1)"),
             (7.05, f"first{nl}trade", "", ""),
             (9.3, f"10th trading{nl}day", "", f"class{nl}known")]
    for x, lab, t, below in marks:
        ax.plot([x, x], [y - 0.12, y + 0.12], color="black", lw=0.8)
        ax.text(x, y + 0.22, lab, ha="center", va="bottom", fontsize=fs, linespacing=1.0)
        if t:
            ax.text(x, y - 0.2, t, ha="center", va="top", fontsize=fs + 1, fontweight="bold", color=RED)
            ax.text(x, y - 0.72, below, ha="center", va="top", fontsize=fs, color=RED)
        elif below:
            ax.text(x, y - 0.2, below, ha="center", va="top", fontsize=fs, linespacing=1.0)

    # gaps between the events (medians of the dataset)
    yb = 0.05
    for x0, x1, lab in ((0.9, 5.3, "median 7.9 days"), (5.3, 7.05, f"about{nl}3 days"), (7.05, 9.3, f"10 trading{nl}days")):
        ax.annotate("", xy=(x1, yb), xytext=(x0, yb), arrowprops=dict(arrowstyle="<->", lw=0.6, color=GREY))
        ax.text((x0 + x1) / 2, yb + 0.08, lab, ha="center", va="bottom", fontsize=fs - 0.5, color=GREY, linespacing=1.0)

    fig.savefig(OUT.with_suffix(".pdf"), metadata={"CreationDate": None})
    fig.savefig(OUT.with_suffix(".png"), dpi=300)
    plt.close(fig)
    print("written", OUT.with_suffix(".pdf"), OUT.with_suffix(".png"))


if __name__ == "__main__":
    main()
