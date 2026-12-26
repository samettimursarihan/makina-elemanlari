"""Çizimlerdeki yazıların yeri: her yazı, çizgilere ve öteki yazılara değmeyen ilk yere konur."""

from __future__ import annotations

from collections.abc import Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.path import Path as Curve  # noqa: E402
from matplotlib.transforms import Bbox  # noqa: E402

from shaft_sizing.drawing import bare_axes  # noqa: E402
from shaft_sizing.plotting import TEXT, TEXT_2  # noqa: E402

GAP = 0.03                       # [inç] yazının çevresinde boş kalan yer
Place = tuple[float, float, str, str]        # x, y (eksenin birimiyle), yatay ve düşey hizalama


class Labels:
    """Bir eksendeki çizgileri ve yazıları izler. Eksenin sınırları önceden konmuş olmalıdır."""

    def __init__(self, ax):
        self.ax, self.fig = ax, ax.figure
        self._curves: list[Curve] = []
        self._boxes: list[Bbox] = []

    def block(self, x, y) -> None:
        """Üzerine yazı konmayacak çizgi."""
        points = np.column_stack(np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)))
        self._curves.append(Curve(self.ax.transData.transform(points)))

    def line(self, x, y, **style) -> None:
        self.ax.plot(x, y, **style)
        self.block(x, y)

    def fill(self, x, y, **style) -> None:
        self.ax.fill(x, y, **style)
        self.block(np.append(x, x[0]), np.append(y, y[0]))

    def arrow(self, start, end, both: bool = False, color: str = TEXT, lw: float = 1.0, scale: float = 11) -> None:
        self.ax.annotate("", end, xytext=start, zorder=7, arrowprops={
            "arrowstyle": "<|-|>" if both else "-|>", "color": color, "lw": lw, "mutation_scale": scale, "shrinkA": 0, "shrinkB": 0})
        self.block(*zip(start, end))

    def _box(self, text) -> Bbox:
        return text.get_window_extent(self.fig.canvas.get_renderer()).padded(GAP * self.fig.dpi)

    def text(self, x: float, y: float, words: str, ha: str = "center", va: str = "center", **style):
        style = {"fontsize": 9.5, "color": TEXT, "zorder": 8, **style}
        text = self.ax.text(x, y, words, ha=ha, va=va, **style)
        self._boxes.append(self._box(text))
        return text

    def _free(self, box: Bbox) -> bool:
        return (not any(box.overlaps(other) for other in self._boxes)
                and not any(curve.intersects_bbox(box, filled=False) for curve in self._curves))

    def place(self, words: str, places: Iterable[Place], **style):
        """Yazıyı ilk boş yere koyar; hepsi doluysa sonuncuda kalır."""
        style = {"fontsize": 9.5, "color": TEXT, "zorder": 8, **style}
        text = self.ax.text(0, 0, words, **style)
        for x, y, ha, va in places:
            text.set(position=(x, y), ha=ha, va=va)
            box = self._box(text)
            if self._free(box):
                break
        self._boxes.append(box)
        return text


def sheet(width: float, height: float):
    """Birimi inç olan boş çizim yaprağı: (şekil, Labels)."""
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes((0, 0, 1, 1))
    bare_axes(ax)
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    return fig, Labels(ax)


def spread(values: list[float], gap: float, low: float, high: float) -> list[float]:
    """Artan değerleri, aralarında en az gap kalacak ve [low, high] içinde duracak biçimde ayırır."""
    placed: list[float] = []
    for value in values:
        placed.append(max(value, placed[-1] + gap if placed else low))
    limit = high
    for k in range(len(placed) - 1, -1, -1):
        placed[k] = min(placed[k], limit)
        limit = placed[k] - gap
    return placed


def top_labels(ax, marks: list[tuple[float, str]], gap: float = 0.17) -> None:
    """Eksenin üstüne, yerlerini gösteren çizgilerle yazılar. marks: artan (x [eksenin birimiyle], yazı); gap: yazıların
    aralığı, eksen genişliğinin katı."""
    low, high = ax.get_xlim()
    where = [(x - low) / (high - low) for x, _ in marks]
    for x, place, (_, words) in zip(where, spread(where, gap, gap / 2, 1 - gap / 2), marks):
        ax.plot([x, x, place, place], [1, 1.015, 1.045, 1.055], transform=ax.transAxes, color=TEXT_2, lw=0.7, clip_on=False)
        ax.text(place, 1.065, words, transform=ax.transAxes, ha="center", va="bottom", fontsize=9.5, color=TEXT)
