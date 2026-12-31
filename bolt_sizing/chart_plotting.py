"""Cıvata grafikleri (PNG): ön gerilme üçgeni ve emniyetler."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from matplotlib.ticker import NullLocator

from shaft_sizing.drawing import BASE_LINE, FACES, figure_title, save_figure
from shaft_sizing.labels import Labels, chart_axes, spread
from shaft_sizing.plotting import COLOR_RES, COLOR_Y, COLOR_Z, TEXT, TEXT_2
from shaft_sizing.report import fmt
from shaft_sizing.verdict import TOL, compare

from .design import bolt_force, load_levels
from .models import JointInput, JointResult
from .report import short_number, size_text

BOLT_COLOR, PARTS_COLOR, LOAD_COLOR = COLOR_Y, COLOR_Z, COLOR_RES


# ------------------------------------------------------------------ ön gerilme üçgeni

@dataclass(frozen=True)
class WorkingPoint:
    """Bir yük düzeyinde bağlantının durumu."""
    level: float                         # t: 1 ya da R
    load: float                          # t·Fiş
    stretch: float                       # x, cıvatanın uzaması
    bolt: float                          # B
    clamp: float                         # Fkal; parçalar ayrılınca 0
    separated: bool


@dataclass(frozen=True)
class Triangle:
    """En büyük Fiş'i alan cıvatanın üçgeni; kuvvetler N, uzamalar mm (parçalar girilmediyse Cz = 1 ile, ölçeksiz)."""
    bolt: float                          # Cz'
    parts: float                         # CD'; n = 0 iken sonsuz
    preload: float                       # Fön
    high: WorkingPoint                   # en büyük Fiş'te
    low: WorkingPoint | None             # öteki yük ucunda; R = 1 iken yok
    index: int                           # kaçıncı cıvata
    scaled: bool                         # uzamalar mm mi?

    @property
    def stretch(self) -> float:
        return self.preload / self.bolt

    @property
    def swings(self) -> bool:
        """Cıvatanın kuvveti yükle değişiyor mu? n = 0 iken parçalar ayrılmadıkça değişmez."""
        return self.low is not None and abs(self.high.bolt - self.low.bolt) > TOL * abs(self.preload)

    @property
    def compression(self) -> float:
        """Parçaların ön gerilmedeki kısalması."""
        return self.preload / self.parts


def preload_triangle(inp: JointInput, r: JointResult) -> Triangle:
    """Yük parçaların içinden etkiyorsa (n < 1) parçaların bir bölümü cıvatayla birlikte uzar: Cz' ve CD' buna göredir."""
    scaled, n = r.stiffness.bolt is not None, inp.load_plane_factor
    bolt, parts = (r.stiffness.bolt, r.stiffness.parts) if scaled else (1.0, inp.stiffness_ratio)
    bolt, parts = 1 / (1 / bolt + (1 - n) / parts), parts / n if n else math.inf

    def point(level: float) -> WorkingPoint:
        load = level * r.loads[r.axial_max.index].axial
        force, clamp = bolt_force(r.preload, load, r.phi_e), r.preload - (1 - r.phi_e) * load
        apart = clamp <= TOL * abs(r.preload)
        return WorkingPoint(level, load, force / bolt, force, 0.0 if apart else clamp, apart)
    high = r.axial_max.level
    low = next((point(t) for t in load_levels(inp) if t != high), None)
    return Triangle(bolt, parts, r.preload, point(high), low, r.axial_max.index, scaled)


def _kn(force: float) -> str:
    return f"{short_number(force / 1e3).replace('-', '−')} kN"


def _level_name(point: WorkingPoint) -> str:
    return "en büyük yükte" if point.level == 1 else "en küçük yükte"


def _level_labels(t: Triangle, r: JointResult) -> list[tuple[float, str, float]]:
    """(kuvvet [kN], yazı, çizginin başladığı uzama): sağa yazılan kuvvetler, küçükten büyüğe; aynı kuvvetler bir arada."""
    marks: list[tuple[float, str, float]] = [(t.preload, "Fön", t.stretch)]
    if r.settling_loss:
        marks.append((r.mounting, "FM", 0.0))
    for point in (t.high, t.low):
        if point is not None and point.load:
            suffix = "" if t.low is None or not t.low.load else f" ({_level_name(point)})"
            marks += [(point.bolt, f"B{suffix}", point.stretch), (point.clamp, f"Fkal{suffix}", point.stretch)]
    rows: list[list] = []
    for force, name, x in sorted(marks, key=lambda mark: mark[0]):
        if rows and abs(rows[-1][0] - force) <= TOL * abs(r.mounting):
            rows[-1][1].append(name)
            rows[-1][2] = min(rows[-1][2], x)
        else:
            rows.append([force, [name], x])
    labels = []
    for force, names, x in rows:
        words = "\n= ".join((f"{names[0]} = {_kn(force)}", *names[1:]))
        if names[0].startswith("Fkal") and force == 0:
            words += "\nparçalar ayrılıyor"
        if "FM" in names:
            words += f"\nFo = {_kn(r.settling_loss)} oturmayla yiter"
        labels.append((max(force, 0.0) / 1e3, words, max(x, 0.0)))        # eksi Fön eksenin altında kalırdı
    return labels


def build_triangle_figure(inp: JointInput, r: JointResult):
    """Cıvatanın ve parçaların kuvvet-uzama doğruları, ön gerilmede tepe tepe; işletme noktaları üzerlerinde."""
    t = preload_triangle(inp, r)
    unit = 1e3 if t.scaled else 1.0                      # mm → µm
    fig, ax = chart_axes(10.5, 6.0, (0.85, 0.65, 2.75, 0.6), "uzama [µm]" if t.scaled else "uzama (ölçeksiz)", "Kuvvet [kN]")
    points = [p for p in (t.high, t.low) if p is not None]
    top = max(r.mounting, *(max(p.bolt, p.clamp) for p in points)) / 1e3
    base = max(t.preload, 0.0)
    end = (base / t.bolt + base / t.parts) * unit
    right = max(end, *(p.stretch * unit for p in points)) * 1.08
    ax.set_xlim(0, right)
    ax.set_ylim(0, top * 1.12)
    if not t.scaled:
        ax.xaxis.set_major_formatter(lambda value, _=None: "")
        ax.xaxis.set_minor_locator(NullLocator())
    labels = Labels(ax)

    # Cıvata kuvvetinin gidip geldiği aralık, eksenden cıvata doğrusuna kadar taralı
    if t.swings:
        small, large = sorted((t.low, t.high), key=lambda p: p.bolt)
        x, y = [0, small.stretch * unit, large.stretch * unit, 0], [p.bolt / 1e3 for p in (small, small, large, large)]
        labels.cover(x, y, facecolor=FACES[0], edgecolor=BOLT_COLOR, hatch="////", lw=0.0, alpha=0.55, zorder=1)

    reach = max(base, *(p.bolt for p in points))
    labels.line([0, reach / t.bolt * unit], [0, reach / 1e3], color=BOLT_COLOR, lw=2.2, zorder=4)
    apex = base / t.bolt * unit
    if base:
        start = max(base, *(p.clamp for p in points))    # bastıran yükte parçalar tepeden de çok sıkışır
        first = apex if math.isinf(t.parts) else max(0.0, apex - (start - base) / t.parts * unit)
        labels.line([first, end], [start / 1e3, 0], color=PARTS_COLOR, lw=2.2, zorder=4)

    # Kuvvetler sağda; her biri noktasından gelen ince çizgiyle
    rows = _level_labels(t, r)
    high = top * 1.12
    line = 0.21 / (6.0 - 0.65 - 0.6) * high              # bir yazı satırının yüksekliği [kN]
    heights = [line * (1 + words.count("\n")) for _, words, _ in rows]
    places, low_edge = [], 0.0
    for (force, _, _), height in zip(rows, heights):
        places.append(max(force, low_edge + height / 2))
        low_edge = places[-1] + height / 2 + 0.25 * line
    limit = high * 1.04
    for k in range(len(rows) - 1, -1, -1):
        places[k] = min(places[k], limit - heights[k] / 2)
        limit = places[k] - heights[k] / 2 - 0.25 * line
    for (force, words, x), place in zip(rows, places):
        mounting = "FM" in words
        labels.line([x * unit, right], [force, force], color=TEXT if mounting else TEXT_2, lw=1.3 if mounting else 0.8,
                    ls=BASE_LINE if mounting else (0, (1, 2)), zorder=3)
        ax.plot([right, right * 1.012, right * 1.028, right * 1.034], [force, force, place, place], color=TEXT_2, lw=0.7, clip_on=False)
        labels.text(right * 1.042, place, words, ha="left", linespacing=1.25)

    if r.settling_loss:
        labels.arrow((right * 0.975, r.mounting / 1e3), (right * 0.975, t.preload / 1e3), both=False, lw=1.2, scale=8)
    for point in points:
        x = point.stretch * unit
        if point.load:
            labels.arrow((x, point.clamp / 1e3), (x, point.bolt / 1e3), both=True, color=LOAD_COLOR, lw=2.0, scale=13)
        for y in {point.bolt, point.clamp}:
            ax.plot(x, y / 1e3, "o", ms=6, color=LOAD_COLOR, mec="white", mew=0.8, zorder=8, clip_on=False)
    ax.plot(apex, base / 1e3, "o", ms=6, color=TEXT, mec="white", mew=0.8, zorder=8, clip_on=False)

    _name_lines(labels, t, points, unit, right, high, apex, end, reach)
    which = f", {t.index + 1}. cıvata" if r.group is not None else ""
    figure_title(fig, f"Ön gerilme üçgeni  ·  {size_text(r.thread.name)}, kalite {r.grade}{which}  ·  Φe = {fmt(r.phi_e, 3)}")
    return fig


def _name_lines(labels: Labels, t: Triangle, points: list[WorkingPoint], unit: float, right: float, high: float, apex: float,
                end: float, reach: float) -> None:
    """Doğruların, yük oklarının ve taralı aralığın adları: yanlarındaki ilk boş yere, yoksa en yakın boşluğa ince bir çizgiyle."""
    step_x, step_y = right / 100, high / 100

    def name(words: str, x0: float, y0: float, x1: float, y1: float, sides: tuple[int, ...], **style) -> None:
        """(x0, y0)–(x1, y1) doğrusunun adı. sides: önce denenecek yan, 1 sağ."""
        def places():
            for away in (0.8, 1.6, 3, 5, 8):
                for part in sorted((k / 20 for k in range(1, 20)), key=lambda p: abs(p - 0.5)):
                    for side in sides:
                        yield x0 + part * (x1 - x0) + side * away * step_x, y0 + part * (y1 - y0), "left" if side > 0 else "right", "center"
            grid = [(x * step_x, y * step_y) for x in range(8, 96, 3) for y in range(4, 98, 3)]
            for x, y in sorted(grid, key=lambda g: math.hypot((g[0] - middle[0]) / step_x, 0.6 * (g[1] - middle[1]) / step_y)):
                yield x, y, "center", "center"
        middle = (x0 + x1) / 2, (y0 + y1) / 2
        text = labels.place(words, places(), inside=True, **{"fontsize": 10.5, "fontweight": "bold", **style})
        if text.get_ha() == "center":
            box = text.get_window_extent().padded(4).transformed(labels.ax.transData.inverted())
            x, y = min(max(middle[0], box.x0), box.x1), box.y1 if middle[1] > box.y1 else box.y0
            labels.line([x, middle[0]], [y, middle[1]], color=TEXT_2, lw=0.6, zorder=3)
    for point in points:
        if point.load:
            x = point.stretch * unit
            name("Fiş" if point.level == 1 else "R·Fiş", x, point.clamp / 1e3, x, point.bolt / 1e3, (1, -1))
    name("cıvata", 0, 0, reach / t.bolt * unit, reach / 1e3, (-1, 1), color=BOLT_COLOR)
    if end:
        name("parçalar", end, 0, apex, max(t.preload, 0) / 1e3, (1, -1), color=PARTS_COLOR)
    if t.swings:
        small, large = sorted((t.low.bolt / 1e3, t.high.bolt / 1e3))
        places = [(x * step_x, y, "left", va) for away in (0.8, 2, 4, 8, 14, 20, 30, 45, 60) for x in (1, 3, 6, 10, 20, 35, 50)
                  for y, va in ((large + away * step_y, "bottom"), (small - away * step_y, "top"))]
        for words in ("taralı: cıvatadaki kuvvetin değiştiği aralık", "taralı: cıvatadaki kuvvetin\ndeğiştiği aralık"):
            text = labels.place(words, places, inside=True, fontsize=9)
            if labels.clear or "\n" in words:
                break
            labels.discard(text)


def plot_triangle(inp: JointInput, r: JointResult, path: str | Path) -> Path:
    return save_figure(build_triangle_figure(inp, r), path)


# ------------------------------------------------------------------ emniyetler

LONGEST = 3.0                            # daha uzun çubuk burada kesilir
OK_COLOR, FAIL_COLOR = COLOR_RES, "#c93a2b"


@dataclass(frozen=True)
class SafetyBar:
    """Hesaplanan bir koşul: oran 1 ya da üstündeyse sağlanır."""
    name: str
    ratio: float                         # değer/istenen; üst sınırlıda izin verilen/değer
    text: str

    @property
    def ok(self) -> bool:
        return self.ratio >= 1 - TOL


def safety_bars(inp: JointInput, r: JointResult) -> list[SafetyBar]:
    """Sınırı olan koşullar, kontrollerdeki sırayla."""
    def at_least(name: str, symbol: str, value: float, wanted: float, bound: str, unit: str = "") -> SafetyBar:
        shown, limit = compare(value, wanted)
        return SafetyBar(name, value / wanted, f"{symbol} = {shown}{unit} ({bound} {limit}{unit})")
    bars = [at_least("akma", "SA", r.yield_safety, inp.yield_safety, "istenen")]
    if r.fatigue_safety is not None:
        bars.append(at_least("yorulma", "SD", r.fatigue_safety, inp.fatigue_safety, "istenen"))
    if r.clamp.value <= TOL * abs(r.preload):            # Fmin girilmese de parçalar ayrılmamalı
        bars.append(SafetyBar("kalan ön gerilme", 0.0, f"Fkal = {fmt(r.clamp.value)} N (0'dan büyük olmalı)"))
    elif inp.min_clamp:
        bars.append(at_least("kalan ön gerilme", "Fkal", r.clamp.value, inp.min_clamp, "istenen", " N"))
    if r.slip_safety is not None:
        bars.append(at_least("kayma", "SK", r.slip_safety.value, inp.slip_safety, "istenen"))
    if inp.thread_pressure is not None:
        shown, limit = compare(r.thread_pressure, inp.thread_pressure)
        ratio = inp.thread_pressure / r.thread_pressure if r.thread_pressure else math.inf
        bars.append(SafetyBar("diş basıncı", ratio, f"p = {shown} MPa (izin verilen {limit} MPa)"))
    if r.engagement_factor is not None:
        bars.append(at_least("vidalama derinliği", "derinlik", inp.tapped.depth, r.engagement_factor * r.thread.d, "gereken", " mm"))
    if inp.bolt.length is not None:
        bars.append(at_least("cıvata boyu", "l", inp.bolt.length, r.stiffness.needed_length, "gereken", " mm"))
    return bars


def build_safety_figure(inp: JointInput, r: JointResult):
    """Her koşul için değer/istenen; 1 çizgisi sınırdır."""
    bars = safety_bars(inp, r)
    height = 1.35 + 0.52 * len(bars)
    fig, ax = chart_axes(10.0, height, (1.6, 0.6, 3.1, 0.7), "değer / istenen (1 ve üstü sağlanır)", "")
    ax.set_xlim(0, LONGEST * 1.03)
    ax.set_ylim(len(bars) - 0.4, -0.6)
    ax.set_yticks([])
    ax.grid(False, axis="y")
    ax.set_xticks([0, 0.5, 1, 1.5, 2, 2.5, 3])
    labels = Labels(ax)
    labels.line([1, 1], [-0.6, len(bars) - 0.4], color=TEXT, lw=1.4, ls=BASE_LINE, zorder=5)
    ax.text(1, 1.02, "istenen", transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=9.5, color=TEXT)
    for row, bar in enumerate(bars):
        length, color = min(max(bar.ratio, 0.0), LONGEST), OK_COLOR if bar.ok else FAIL_COLOR
        if length:
            labels.fill([0, length, length, 0], [row - 0.24, row - 0.24, row + 0.24, row + 0.24], facecolor=color, edgecolor="none",
                        zorder=3)
        if bar.ratio > LONGEST:                          # kesildiğini gösteren iki eğik çizgi
            for x in (LONGEST - 0.14, LONGEST - 0.09):
                ax.plot([x - 0.02, x + 0.02], [row + 0.3, row - 0.3], color="white", lw=2.2, zorder=4)
        mark = "✓" if bar.ok else "✗"
        labels.text(-0.04, row, bar.name, ha="right", fontsize=10.5)
        labels.text(max(length, 1.0) + 0.05, row, f"{mark}  {bar.text}", ha="left", fontsize=10,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.0})
    figure_title(fig, f"Emniyetler  ·  {size_text(r.thread.name)}, kalite {r.grade}")
    return fig


def plot_safeties(inp: JointInput, r: JointResult, path: str | Path) -> Path:
    return save_figure(build_safety_figure(inp, r), path)
