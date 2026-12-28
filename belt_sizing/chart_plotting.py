"""Kayış grafikleri (PNG): kayış boyunca gerilme, seçim diyagramı, düz kayışta güç ve hız."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from matplotlib.ticker import NullLocator

from shaft_sizing.drawing import BASE_LINE, EDGES, FACES, figure_title, save_figure
from shaft_sizing.plotting import COLOR_RES, GRID, TEXT, TEXT_2, tick_text
from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain

from .design import design_power
from .labels import Labels, saved_figure, spread, top_labels
from .models import BeltDesign, FlatInput, FlatResult, VInput
from .power import flat_power
from .profile import stress_along_belt
from .tables import PITCHES, PROFILES, TIMING_BOUNDARIES, V_BOUNDARIES, boundary_power

SPIN_FACE, SPIN_EDGE = "#e2e2e2", TEXT_2


def _axes(width: float, height: float, box: tuple[float, float, float, float], xlabel: str, ylabel: str):
    """box: eksenin sol, alt, sağ ve üst boşluğu [inç]"""
    fig = saved_figure(width, height)
    left, bottom, right, top = box
    ax = fig.add_axes((left / width, bottom / height, 1 - (left + right) / width, 1 - (bottom + top) / height))
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(TEXT_2)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.set_xlabel(xlabel, color=TEXT)
    ax.set_ylabel(ylabel, color=TEXT)
    ax.xaxis.set_major_formatter(tick_text)
    ax.yaxis.set_major_formatter(tick_text)
    return fig, ax


# ------------------------------------------------------------------ kayış boyunca gerilme

def build_stress_figure(inp: FlatInput, r: FlatResult):
    """Gergin kolun başından bir tur: santrifüj, çekme ve eğilme gerilmeleri üst üste."""
    path, spin, pull, bend = stress_along_belt(inp, r)
    total = spin + pull + bend
    fig, ax = _axes(10.5, 5.6, (0.75, 1.0, 1.8, 1.05), "Kayış boyunca yol [mm]", "Gerilme [MPa]")
    slack = r.sigma_tight / r.tension_ratio
    layers = ((spin, 0 * spin, SPIN_FACE, SPIN_EDGE, f"santrifüj: σs = {fmt(r.sigma_centrifugal, 3)} MPa"),
              (pull, spin, FACES[0], EDGES[0], f"çekme: gergin kolda σ1 = {fmt(r.sigma_tight, 3)} MPa, gevşek kolda σ1/m = {fmt(slack, 3)} MPa"),
              (bend, spin + pull, FACES[1], EDGES[1], f"eğilme: küçük kasnakta {fmt(float(np.max(bend)), 3)} MPa, büyükte "
                                                      f"{fmt(float(bend[-1]), 3)} MPa"))
    for values, base, face, edge, words in layers:
        ax.fill_between(path, base, base + values, facecolor=face, edgecolor="none", label=words)
        ax.plot(path, base + values, color=edge, lw=1.6)
    ends = np.cumsum([0, r.span, r.diameter[0] * r.wrap[0] / 2, r.span, r.diameter[1] * r.wrap[1] / 2])
    ax.set_xlim(0, r.length)
    ax.set_ylim(0, 1.08 * max(float(total.max()), r.sigma_allow))
    for x in ends[1:-1]:
        ax.axvline(x, color=TEXT_2, lw=0.8, ls=BASE_LINE)
    ax.axhline(r.sigma_allow, color=COLOR_RES, lw=2.0)
    ax.plot([ends[1], r.length], [r.sigma_total] * 2, color=TEXT, lw=0.8, ls=BASE_LINE)
    ax.plot(ends[1], r.sigma_total, "o", ms=7, color=TEXT, mec="white", mew=1.5, zorder=6)
    top_labels(ax, [((a + b) / 2, words) for a, b, words in zip(ends, ends[1:], ("gergin kol", "küçük kasnak", "gevşek kol",
                                                                                "büyük kasnak"))])
    sides = sorted(((r.sigma_allow, f"σem = {plain(r.sigma_allow)} MPa"), (r.sigma_total, f"σtop = {fmt(r.sigma_total, 3)} MPa")))
    high = ax.get_ylim()[1]
    for (value, words), y in zip(sides, spread([v / high for v, _ in sides], 0.06, 0.03, 0.99)):
        ax.plot([1, 1.012, 1.025], [value / high, y, y], transform=ax.transAxes, color=TEXT_2, lw=0.7, clip_on=False)
        ax.text(1.032, y, words, transform=ax.transAxes, ha="left", va="center", fontsize=9.5, color=TEXT)
    fig.legend(loc="lower left", bbox_to_anchor=(0.01, 0.005), ncols=2, frameon=False, fontsize=9, labelcolor=TEXT, columnspacing=1.8)
    figure_title(fig, f"Kayış boyunca gerilme  ·  toplam yol L = {fmt(r.length, 1)} mm  ·  en büyüğü küçük kasnağın başında")
    return fig


# ------------------------------------------------------------------ seçim diyagramı

def _ticks(low: float, high: float) -> list[float]:
    """Logaritmik eksende 1-2-5 dizisi."""
    decades = range(math.floor(math.log10(low)), math.ceil(math.log10(high)) + 1)
    return [step * 10.0 ** decade for decade in decades for step in (1, 2, 5) if low <= step * 10.0 ** decade <= high]


def selection_limits(boundaries, speed: float, power: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Eksenlerin (n1, güç) sınırları: bütün sınır çizgilerini ve tasarımın noktasını içerir."""
    speeds, powers = zip(*(point for points in boundaries for point in points))
    return ((min(*speeds, speed) / 1.6, max(*speeds, speed) * 1.6), (min(*powers, power) / 2, max(*powers, power) * 2))


def build_selection_figure(design: BeltDesign):
    """n1 – Ph düzleminde kesitlerin (hatvelerin) bölgeleri ve tasarımın noktası; iki eksen logaritmik."""
    inp, r = design.inp, design.result
    is_v = isinstance(inp, VInput)
    boundaries, names, kind = (V_BOUNDARIES, tuple(PROFILES), "kesit") if is_v else (TIMING_BOUNDARIES, tuple(PITCHES), "hatve")
    speed, power = inp.speed_rpm, design_power(inp)[1]
    fig, ax = _axes(8.6, 6.3, (0.85, 0.65, 0.3, 0.55), "Küçük kasnağın devri n1 [d/dk]", "Hesap gücü Ph [kW]")
    ax.set_xscale("log")
    ax.set_yscale("log")
    xlim, ylim = selection_limits(boundaries, speed, power)
    ax.set_xlim(xlim)
    ax.set_ylim(ylim)
    for axis, limits in ((ax.xaxis, xlim), (ax.yaxis, ylim)):
        axis.set_major_formatter(tick_text)
        axis.set_ticks(_ticks(*limits))
        axis.set_minor_locator(NullLocator())
    speeds = np.geomspace(*xlim, 200)
    lines = [np.array([boundary_power(points, n) for n in speeds]) for points in boundaries]
    if r is not None:
        k = names.index(r.size)
        ax.fill_between(speeds, lines[k - 1] if k else ylim[0], lines[k] if k < len(lines) else ylim[1], facecolor=FACES[0],
                        edgecolor="none", zorder=0.5)
    labels = Labels(ax)
    for line in lines:
        ax.plot(speeds, line, color=EDGES[0], lw=1.8, zorder=3)
        labels.block(speeds, line)
    ax.plot(speed, power, "o", ms=9, color=EDGES[1], mec="white", mew=1.5, zorder=6)
    labels.block(speed * np.array([0.97, 1.03]), np.array([power, power]))

    def moved(x: float, y: float, dx: float, dy: float) -> tuple[float, float]:
        """dx, dy: eksenin katı"""
        return x * (xlim[1] / xlim[0]) ** dx, y * (ylim[1] / ylim[0]) ** dy
    labels.place("tasarım", [(*moved(speed, power, side * dx, dy), ha, "center") for dx in (0.018, 0.05, 0.1)
                             for dy in (0.0, 0.05, -0.05, 0.1, -0.1) for side, ha in ((1, "left"), (-1, "right"))
                             if _inside(ax, *moved(speed, power, side * dx, dy), side)], fontweight="bold")
    for k, name in enumerate(names):
        places = []
        for part in (0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74, 0.18, 0.82, 0.1, 0.9):
            n = xlim[0] * (xlim[1] / xlim[0]) ** part
            low = max(ylim[0], boundary_power(boundaries[k - 1], n)) if k else ylim[0]
            high = min(ylim[1], boundary_power(boundaries[k], n)) if k < len(boundaries) else ylim[1]
            if low < high:
                places += [(n, low * (high / low) ** share, "center", "center") for share in (0.5, 0.35, 0.65)]
        labels.place(name, places, fontsize=13, fontweight="bold", color=EDGES[0])
    chosen = "seçim yok" if r is None else f"kullanılan {kind}: {r.size}"
    figure_title(fig, f"Seçim diyagramı  ·  {chosen}  ·  n1 = {plain(speed)} d/dk, Ph = {fmt(power)} kW")
    return fig


def _inside(ax, x: float, y: float, side: int) -> bool:
    """Noktanın bu yanına yazı sığar mı?"""
    part = ax.transAxes.inverted().transform(ax.transData.transform((x, y)))
    return 0.02 < part[1] < 0.98 and (part[0] < 0.88 if side > 0 else part[0] > 0.12)


# ------------------------------------------------------------------ güç ve hız

def _point_places() -> list[tuple[float, float, str, str]]:
    """Tasarım noktasının adı için denenen yerler, noktadan uzaklıklarıyla [inç]: önce yanında, sonra üstünde ya da altında."""
    beside = [(side * dx, dy, ha, "center") for dx in (0.15, 0.24, 0.33) for dy in (0, 0.1, -0.1, 0.2, -0.2)
              for side, ha in ((1, "left"), (-1, "right"))]
    shifts = [0.0, *(side * 0.04 * k for k in range(1, 8) for side in (1, -1))]            # 0…±0,28 inç
    over = [(dx, side * dy, "center", va) for dy in (0.13, 0.2, 0.28) for dx in shifts
            for side, va in ((1, "bottom"), (-1, "top"))]
    return sorted(((dx, dy, ha, va) for dx, dy, ha, va in (*beside, *over) if math.hypot(dx, dy) <= NEAR),
                  key=lambda place: math.hypot(*place[:2]))


NEAR = 0.4                       # [inç] ad noktadan en çok bu kadar uzakta durur
POINT_PLACES = _point_places()


def build_speed_figure(inp: FlatInput, r: FlatResult):
    """Bu kayış ve kasnakta iletilebilen gücün hızla değişimi."""
    fig, ax = _axes(9.5, 5.4, (0.85, 0.65, 0.35, 1.05), "Kayış hızı V [m/s]", "Güç [kW]")
    limits = [("Vopt", r.speed_optimum), ("Vlim", r.speed_limit)] if r.speed_limit > 0 else []
    if inp.material.max_speed is not None:
        limits.append(("Vmax", inp.material.max_speed))
    limits.sort(key=lambda item: item[1])
    speeds = np.linspace(0, r.speed_limit, 400)
    powers = np.array([flat_power(inp, r, v) for v in speeds])
    ax.set_xlim(0, 1.06 * max(r.speed, *(value for _, value in limits), 0.0))
    ax.set_ylim(0, 1.15 * max(float(powers.max()), r.design_power))
    labels = Labels(ax)
    if r.speed_limit > 0:
        ax.plot(speeds, powers, color=EDGES[0], lw=2.2, zorder=4)
        labels.block(speeds, powers)
    for name, value in limits:
        ax.axvline(value, color=COLOR_RES if name == "Vmax" else TEXT_2, lw=1.2, ls=BASE_LINE)
        labels.block([value] * 2, ax.get_ylim())
    top_labels(ax, [(value, f"{name} = {fmt(value)} m/s") for name, value in limits], gap=0.19)
    ax.plot(r.speed, r.design_power, "o", ms=9, color=EDGES[1], mec="white", mew=1.5, zorder=6)
    frame = ax.get_window_extent()
    width, height = ax.get_xlim()[1] / frame.width * fig.dpi, ax.get_ylim()[1] / frame.height * fig.dpi        # 1 inç
    labels.block([r.speed - 0.066 * width, r.speed + 0.066 * width], [r.design_power] * 2)
    labels.place("tasarım", [(r.speed + dx * width, r.design_power + dy * height, ha, va) for dx, dy, ha, va in POINT_PLACES],
                 inside=True, fontweight="bold")
    if r.speed_limit <= 0:
        ax.text(0.5, 0.45, f"Bu kasnakta kayış hiçbir hızda güç iletemez:\nσem = {plain(r.sigma_allow)} MPa ≤ σe = "
                           f"{fmt(r.sigma_bend, 3)} MPa (küçük kasnakta eğilme)", transform=ax.transAxes, ha="center", va="center",
                fontsize=11, color=TEXT, linespacing=1.6)
    figure_title(fig, f"Güç ve hız  ·  b = {plain(r.width)} mm, d1 = {plain(r.diameter[0])} mm" + (
        "  ·  eğri: iletilebilen güç" if r.speed_limit > 0 else "") + f"  ·  tasarım: V = {fmt(r.speed)} m/s, Ph = {fmt(r.design_power)} kW")
    return fig


def plot_stress(inp: FlatInput, r: FlatResult, path: str | Path) -> Path:
    return save_figure(build_stress_figure(inp, r), path)


def plot_selection(design: BeltDesign, path: str | Path) -> Path:
    return save_figure(build_selection_figure(design), path)


def plot_speed(inp: FlatInput, r: FlatResult, path: str | Path) -> Path:
    return save_figure(build_speed_figure(inp, r), path)
