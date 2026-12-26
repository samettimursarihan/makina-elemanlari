"""Dişli ve kayış çizimlerinin (PNG) ortak parçaları: renkler, dosyaya kaydetme, boş eksen, başlık, ölçü oku."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .plotting import COLOR_Y, COLOR_Z, TEXT  # noqa: E402

DPI = 150
EDGES, FACES = (COLOR_Y, COLOR_Z), ("#dce9fa", "#fde6da")        # küçük (pinyon), büyük (çark)
PITCH_LINE, BASE_LINE = (0, (8, 2.5, 1.5, 2.5)), (0, (4, 3))      # yuvarlanma dairesi kesik noktalı, temel daire kesik


def save_figure(fig, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
    return path


def bare_axes(ax) -> None:
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)


def figure_title(fig, text: str) -> None:
    fig.text(0.012, 1 - 0.12 / fig.get_figheight(), text, color=TEXT, fontsize=12, ha="left", va="top")


def dimension_arrow(ax, start: tuple[float, float], end: tuple[float, float]) -> None:
    ax.annotate("", end, xytext=start, arrowprops={"arrowstyle": "<|-|>", "color": TEXT, "lw": 1.0, "mutation_scale": 11,
                                                   "shrinkA": 0, "shrinkB": 0}, zorder=6)
