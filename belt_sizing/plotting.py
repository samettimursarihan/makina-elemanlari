"""Kayış ve kasnak çizimleri (PNG): kayış düzeni, kasnak kesitleri, yiv ve diş boşluğu ayrıntısı. Biçimler profile.py'den.

Yaprakların birimi inçtir; her çizim kendi ölçeğiyle (inç/mm) yerleştirilir.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from shaft_sizing.drawing import BASE_LINE, EDGES, FACES, PITCH_LINE, figure_title, save_figure
from shaft_sizing.hub_bore import bore_reach
from shaft_sizing.labels import Labels, sheet, spread
from shaft_sizing.plotting import COLOR_RES, TEXT, TEXT_2
from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain

from .body import outermost_radius
from .formatting import NAMES, mass_text
from .geometry import TOL
from .models import BeltInput, BeltResult, FlatResult, PulleyBody, TimingResult, VResult
from .profile import (
    belt_path,
    bore_outline,
    drawn_bore,
    groove_widths,
    half_section,
    half_space,
    tangent_points,
    tooth_outline,
    tooth_pieces,
)
from .tables import GROOVES, PITCHES, PROFILES, TOOTH_SPACES

WIDTH = 11.0                     # [inç] yaprağın genişliği
NO_BORE = "delik sığmıyor"
BELT_COLOR = "#4d4d4d"
BELT_FACE = "#d9d9d9"


def _arc(center, radius: float, start: float, end: float, points: int = 90) -> tuple[np.ndarray, np.ndarray]:
    angles = np.linspace(start, end, points)
    return center[0] + radius * np.cos(angles), center[1] + radius * np.sin(angles)


def belt_name(r: BeltResult) -> str:
    """'SPZ, 5 kayış'"""
    if isinstance(r, VResult):
        return f"{r.size}, {r.belts} kayış"
    return f"{r.size}, b = {plain(r.width)} mm" if r.size else f"b = {plain(r.width)} mm"


# ------------------------------------------------------------------ kayış düzeni

SIDE = 1.75                      # yanlardaki yazıların genişliği
ARC_ROOM = 0.62                  # kasnağın çevresinde sarılma yayı, dönüş oku ve adları için
ARC_GAP, TURN_GAP = 0.15, 0.29   # sarılma yayının ve kasnağa sığmayan dönüş okunun dış daireden uzaklığı


def pulley_text(r: BeltResult, i: int) -> str:
    body = r.bodies[i]
    lines = [f"z = {r.teeth[i]}"] if isinstance(r, TimingResult) else []
    lines += [f"d = {fmt(r.diameter[i], 3) if lines else plain(r.diameter[i])} mm", f"β{i + 1} = {fmt(math.degrees(r.wrap[i]))}°",
              f"n = {fmt(r.rpm[i], 1)} d/dk", f"T = {fmt(r.torque[i] / 1e3)} N·m", f"Fr = {fmt(r.shaft_force, 1)} N"]
    return "\n".join([*lines, NO_BORE] if body.mass is None else [*lines, f"m = {mass_text(body.mass)} kg"])


def shaft_force_arrows(r: BeltResult) -> tuple[tuple[float, float], tuple[float, float]]:
    """Mile gelen kuvvetin yönü (birim vektör) küçük ve büyük kasnakta; gergin kol küçük kasnağa alttan gelir."""
    x, y = math.cos(r.shaft_angle), -math.sin(r.shaft_angle)
    return (x, y), (-x, -y)


def _draw_pulley(labels: Labels, r: BeltResult, i: int, center, scale: float) -> None:
    body = r.bodies[i]
    if isinstance(r, TimingResult):
        x, y = tooth_outline(r.size, r.teeth[i])
    else:
        x, y = _arc((0, 0), body.outer_diameter / 2, 0, 2 * math.pi, 361)
    edge = EDGES[i]
    if body.flange_diameter is not None:
        ring = _arc(center, body.flange_diameter / 2 * scale, 0, 2 * math.pi, 361)
        labels.fill(*ring, facecolor="white", edgecolor=edge, lw=0.7, zorder=1)
    labels.fill(center[0] + scale * x, center[1] + scale * y, facecolor=FACES[i], edgecolor=edge, lw=0.9 if scale * len(x) else 0.6,
                zorder=2)
    labels.line(*_arc(center, r.diameter[i] / 2 * scale, 0, 2 * math.pi, 361), color=TEXT_2, lw=0.8, ls=PITCH_LINE, zorder=3)
    if (hole := bore_outline(body)) is not None:
        labels.fill(center[0] + scale * hole[0], center[1] + scale * hole[1], facecolor="white", edgecolor=edge, lw=0.9, zorder=3)
    labels.ax.plot(*center, "+", ms=10, mew=1.1, color=TEXT, zorder=6)


def _draw_turn(labels: Labels, r: BeltResult, i: int, center, scale: float, clockwise: bool) -> float:
    """Dönüş oku; kasnağa sığmıyorsa dışına çizilir. Adın yazılacağı, dış daireden uzaklığı döndürür."""
    body = r.bodies[i]
    outer, inner = outermost_radius(body) * scale, body.root_diameter / 2 * scale
    hole = bore_reach(body.bore, body.keyway) * scale if drawn_bore(body) else 0.0
    if inner - hole > 0.3:
        radius, middle, half, room = (max(hole, 0.12) + inner) / 2, math.pi / 2, math.radians(42), ARC_GAP
    else:
        radius, middle, half, room = outer + TURN_GAP, math.pi if i == 0 else 0.0, math.radians(38), TURN_GAP
    side = -1 if clockwise else 1
    x, y = _arc(center, radius, middle - side * half, middle + side * half)
    labels.line(x[:-6], y[:-6], color=TEXT, lw=1.6, zorder=5)
    labels.arrow((x[-9], y[-9]), (x[-1], y[-1]), lw=1.6, scale=13)
    return room


def _strand_label(labels: Labels, words: str, x: float, y: float, side: int) -> None:
    """Kolun ortasından dışarıya doğru ilk boş yer; uzakta kalırsa ince bir çizgiyle bağlanır. side: −1 alt, 1 üst."""
    places = [(x + shift, y + side * distance, "center", "top" if side < 0 else "bottom")
              for distance in np.arange(0.07, 4, 0.05) for shift in (0, 0.25, -0.25, 0.5, -0.5)]
    text = labels.place(words, places)
    tx, ty = text.get_position()
    if abs(ty - y) > 0.3:
        labels.line([x, tx], [y + side * 0.04, ty - side * 0.02], color=TEXT_2, lw=0.6, zorder=4)


def build_layout_figure(inp: BeltInput, r: BeltResult):
    """İki kasnak ve kayış ölçekli; merkezler yatayda, küçük kasnak solda ve saat yönünde döner."""
    crossed = getattr(inp, "crossed", False)
    radii = [max(outermost_radius(body), d / 2) for body, d in zip(r.bodies, r.diameter)]
    scale = (WIDTH - 2 * (SIDE + ARC_ROOM)) / (radii[0] + r.center_distance + radii[1])
    tall = radii[1] * scale
    below, above = max(tall + 1.0, 1.35), max(tall + 0.6, 0.95) + 0.45
    fig, labels = sheet(WIDTH, below + above)
    centers = [(SIDE + ARC_ROOM + radii[0] * scale, below)]
    centers.append((centers[0][0] + r.center_distance * scale, below))
    origin = np.array(centers[0])

    for i, center in enumerate(centers):
        _draw_pulley(labels, r, i, center, scale)
    labels.line([centers[0][0] - 0.1, centers[1][0] + 0.1], [below, below], color=TEXT_2, lw=0.7, ls=PITCH_LINE, zorder=3)
    x, y = belt_path(r, crossed)
    labels.line(origin[0] + scale * x, origin[1] + scale * y, color=BELT_COLOR, lw=2.6, zorder=4)

    # Eksen aralığı, altta
    row = below - tall - 0.62
    for center in centers:
        labels.line([center[0]] * 2, [below, row - 0.08], color=TEXT_2, lw=0.6, zorder=3.5)
    labels.arrow((centers[0][0], row), (centers[1][0], row), both=True)
    labels.text((centers[0][0] + centers[1][0]) / 2, row - 0.05, f"a = {fmt(r.center_distance, 3)} mm", va="top", fontsize=10)

    # Sarılma yayları ve dönüş yönleri
    for i, center in enumerate(centers):
        outer, middle, half = radii[i] * scale, math.pi if i == 0 else 0.0, r.wrap[i] / 2
        labels.line(*_arc(center, outer + ARC_GAP, middle - half, middle + half, 180), color=EDGES[i], lw=1.1, zorder=5)
        for end in (middle - half, middle + half):
            labels.line(*zip(*((center[0] + rad * math.cos(end), center[1] + rad * math.sin(end)) for rad in (outer + 0.05,
                                                                                                              outer + 0.23))),
                        color=EDGES[i], lw=1.1, zorder=5)
        room = _draw_turn(labels, r, i, center, scale, clockwise=not (crossed and i == 1))
        side = -1 if i == 0 else 1
        labels.text(center[0] + side * (outer + room + 0.06), below + 0.12, f"β{i + 1}", ha="right" if i == 0 else "left", fontsize=10,
                    color=EDGES[i])

    # Mile gelen kuvvet, iki kasnakta eşit ve ters
    reach = 0.42 * r.center_distance * scale
    for i, (center, (ux, uy)) in enumerate(zip(centers, shaft_force_arrows(r))):
        labels.arrow(center, (center[0] + reach * ux, center[1] + reach * uy), color=COLOR_RES, lw=2.6, scale=18)
    for i, (center, (ux, uy)) in enumerate(zip(centers, shaft_force_arrows(r))):
        side = -1 if i == 0 else 1
        labels.place("Fr", [(center[0] + part * reach * ux, center[1] + part * reach * uy + turn * side * away, "center",
                             "top" if turn * side < 0 else "bottom") for away in (0.06, 0.1, 0.16, 0.25, 0.4) for turn in (1, -1)
                            for part in (0.9, 0.8, 0.7, 0.6, 0.97, 0.5, 0.4, 0.3)], fontsize=10.5, fontweight="bold")

    # Kollar: kayışın gidiş yönü ve adları
    points = [origin + scale * np.array(p) for p in tangent_points(r, crossed)]
    for (start, end), words in ((points[:2], "gergin kol"), (points[2:], "gevşek kol")):
        along = (end - start) / np.linalg.norm(end - start)
        middle = start + (0.75 if crossed else 0.5) * (end - start)              # çaprazda kesişme yerinden uzakta
        labels.arrow(middle - 0.09 * along, middle + 0.13 * along, color=BELT_COLOR, lw=2.6, scale=17)
        part = 0.5
        if crossed:                      # adı, kolların kesiştiği yerden önce, küçük kasnağın yanında
            crossing = centers[0][0] + r.center_distance * scale * r.diameter[0] / sum(r.diameter)
            part = ((centers[0][0] + r.diameter[0] / 2 * scale + crossing) / 2 - start[0]) / (end[0] - start[0])
        _strand_label(labels, words, *(start + part * (end - start)), side=-1 if words == "gergin kol" else 1)

    # Yanlarda kasnakların değerleri
    for i, x in enumerate((0.13, WIDTH - SIDE + 0.12)):
        labels.text(x, below + 0.62, NAMES[i], ha="left", va="bottom", fontsize=11, color=EDGES[i], fontweight="bold")
        labels.text(x, below + 0.57, pulley_text(r, i), ha="left", va="top", linespacing=1.5)
    angle = math.degrees(r.shaft_angle)
    direction = "Fr merkez doğrusunda" if abs(angle) < 0.005 else f"Fr, merkez doğrusundan δ = {fmt(angle)}° sapar"
    figure_title(fig, f"Kayış düzeni  ·  {belt_name(r)}{', çapraz' if crossed else ''}, L = {fmt(r.length, 1)} mm  ·  {direction}")
    return fig


# ------------------------------------------------------------------ kasnak kesitleri

SECTION_HEIGHT, SECTION_WIDTH = 4.2, 1.7      # bir kesitin çizimde kaplayabileceği yer


def _diameter(value: float) -> str:
    """Girilen ya da standart çap olduğu gibi, hesaplanan üç basamakla."""
    return f"{plain(value) if abs(value - round(value, 3)) < 1e-9 else fmt(value, 3)} mm"


def _section_polygons(r: BeltResult, i: int) -> list[np.ndarray]:
    """Kesilen yüzeyler (z, y): üst ve alt yarı; deliksiz kasnakta tek parça."""
    z, radius = half_section(r, i)
    if drawn_bore(r.bodies[i]):
        return [np.column_stack([z, radius]), np.column_stack([z, -radius])]
    start = int(np.argmax(radius > 0)) - 1                   # çevre eksendeki iki noktadan başlar ve biter
    outer = np.column_stack([z, radius])[start:-1]
    return [np.concatenate([outer, outer[::-1] * (1, -1)])]


def _body_text(body: PulleyBody) -> str:
    if body.mass is None:
        return NO_BORE
    words = "dolu gövde" if body.web is None else "perdeli gövde"
    return words + (", bilezikli" if body.flange_diameter is not None else "") + (", feder yuvalı" if body.keyway else "")


def _callouts(labels: Labels, items: list[tuple[float, float, str]], x: float, side: int, low: float, high: float) -> None:
    """Kesitin yanına alt alta ölçü yazıları; items: (başladığı x, y, yazı). side: −1 sol, 1 sağ."""
    items = sorted(items, key=lambda item: item[1])
    for (x0, y0, words), y in zip(items, spread([item[1] for item in items], 0.24, low, high)):
        labels.line([x0, x + side * 0.12, x + side * 0.38, x + side * 0.46], [y0, y0, y, y], color=TEXT_2, lw=0.7, zorder=5)
        labels.ax.plot(x0, y0, "o", ms=2.6, color=TEXT, zorder=6)
        labels.text(x + side * 0.5, y, words, ha="left" if side > 0 else "right")


def _draw_section(labels: Labels, r: BeltResult, i: int, center: tuple[float, float]) -> None:
    body, (cx, cy) = r.bodies[i], center
    biggest = 2 * outermost_radius(body)
    scale = min(SECTION_HEIGHT / biggest, SECTION_WIDTH / body.total_width)
    half, edge, lines = body.total_width / 2 * scale, EDGES[i], 1.1
    for shape in _section_polygons(r, i):
        labels.ax.fill(cx + scale * shape[:, 0], cy + scale * shape[:, 1], facecolor=FACES[i], edgecolor=edge, hatch="////", lw=lines,
                       zorder=2)
    if (bore := drawn_bore(body)) > 0:
        labels.ax.plot([cx - half] * 2, [cy - bore / 2 * scale, cy + bore / 2 * scale], color=edge, lw=lines, zorder=3)
        labels.ax.plot([cx + half] * 2, [cy - bore / 2 * scale, cy + bore / 2 * scale], color=edge, lw=lines, zorder=3)
        if body.keyway:                  # yuva üst yarıda, göbek boyunca açık
            top = keyway_top(body) * scale
            labels.ax.fill([cx - half, cx + half, cx + half, cx - half], [cy + bore / 2 * scale, cy + bore / 2 * scale, cy + top, cy + top],
                           facecolor="white", edgecolor=edge, lw=lines, zorder=2.5)
    pitch = r.diameter[i] / 2 * scale
    for side in (-1, 1):
        labels.line([cx - half - 0.08, cx + half + 0.08], [cy + side * pitch] * 2, color=TEXT, lw=0.8, ls=PITCH_LINE, zorder=4)
    labels.line([cx - half - 0.15, cx + half + 0.15], [cy, cy], color=TEXT, lw=0.8, ls=PITCH_LINE, zorder=4)

    right = [(cx + half + 0.08, cy + pitch, f"d = {_diameter(r.diameter[i])}")]
    if not isinstance(r, FlatResult):
        right.append((cx + body.face_width / 2 * scale - 0.02, cy + body.outer_diameter / 2 * scale, f"da = {_diameter(body.outer_diameter)}"))
    if body.flange_diameter is not None:
        right.append((cx + half, cy + body.flange_diameter / 2 * scale, f"de = {_diameter(body.flange_diameter)}"))
    left = [(cx - half, cy + bore / 2 * scale, f"delik = {_diameter(bore)}")] if bore else []
    if body.web is not None:
        left += [(cx - half, cy + body.hub_diameter / 2 * scale, f"Dh = {_diameter(body.hub_diameter)}"),
                 (cx - half, cy + body.rim_inner / 2 * scale, f"Di = {_diameter(body.rim_inner)}")]
    low, high = cy + 0.05, cy + SECTION_HEIGHT / 2 + 0.15
    _callouts(labels, right, cx + half, 1, low, high)
    _callouts(labels, left, cx - half, -1, low, high)
    if body.web is not None:
        y = cy - (body.hub_diameter + body.rim_inner) / 4 * scale
        _callouts(labels, [(cx - body.web / 2 * scale, y, f"S = {plain(body.web)} mm")], cx - half, -1, cy - high, min(y, cy - 0.2))

    row = cy - biggest / 2 * scale - 0.3
    for side in (-1, 1):
        labels.line([cx + side * half] * 2, [cy - biggest / 2 * scale - 0.04, row - 0.07], color=TEXT_2, lw=0.6)
    _short_dimension(labels, (cx - half, row), (cx + half, row))
    labels.text(cx, row - 0.11, f"Bt = {plain(body.total_width)} mm", va="top")


def keyway_top(body: PulleyBody) -> float:
    """Yuvanın tabanının eksenden uzaklığı."""
    return body.root_diameter / 2 - body.wall


def _short_dimension(labels: Labels, start: tuple[float, float], end: tuple[float, float]) -> None:
    """Ölçü oku; ok uçlarının sığmadığı ölçüde oklar dışarıdan gösterir."""
    start, end = np.array(start), np.array(end)
    size = np.linalg.norm(end - start)
    if size >= 0.32:
        labels.arrow(tuple(start), tuple(end), both=True)
        return
    along = (end - start) / size
    labels.arrow(tuple(start - 0.25 * along), tuple(start))
    labels.arrow(tuple(end + 0.25 * along), tuple(end))


def build_sections_figure(inp: BeltInput, r: BeltResult):
    """İki kasnağın eksenden geçen kesiti yan yana, her biri kendi ölçeğinde."""
    height = SECTION_HEIGHT + 1.85
    fig, labels = sheet(WIDTH, height)
    for i in (0, 1):
        x = WIDTH * (0.25 + 0.5 * i)
        labels.text(x, height - 0.45, NAMES[i], va="top", fontsize=11, color=EDGES[i], fontweight="bold")
        labels.text(x, height - 0.68, _body_text(r.bodies[i]), va="top")
        _draw_section(labels, r, i, (x, 0.68 + SECTION_HEIGHT / 2))
    figure_title(fig, f"Kasnak kesitleri (eksenden geçen)  ·  {belt_name(r)}  ·  iki kasnak ayrı ölçekte")
    return fig


# ------------------------------------------------------------------ V yivi

def build_groove_figure(inp: BeltInput, r: VResult):
    """İki kasnağın yivi yan yana, aynı ölçekte, içinde kayış."""
    profile, groove = PROFILES[r.size], GROOVES[r.size]
    e, c, t = profile.spacing, profile.groove, groove.depth
    left, right = -0.6 * e, 1.52 * e if r.belts > 1 else 0.75 * e          # çizilen parça, ilk yivin ortasından
    scale = 3.1 / (2.12 * e)
    widths = [groove_widths(r.size, d) for d in r.diameter]
    angles = [body.groove_angle for body in r.bodies]
    apex = [top / 2 / math.tan(angle / 2) for (top, _), angle in zip(widths, angles)]
    deep = max(apex) * scale + 0.78
    height = deep + 2.0
    fig, labels = sheet(WIDTH, height)
    surface = deep + 0.12
    for i, ((top, bottom), angle) in enumerate(zip(widths, angles)):
        cx = WIDTH / 2 * i + 1.2 - left * scale

        def at(z: float, depth: float) -> tuple[float, float]:
            """z yivin ortasından, depth dış çaptan [mm] → yapraktaki yer"""
            return cx + z * scale, surface - depth * scale

        centers = [0.0, e] if r.belts > 1 else [0.0]
        shape = [(left, 0.0)]
        for z in centers:
            shape += [(z - top / 2, 0), (z - bottom / 2, t), (z + bottom / 2, t), (z + top / 2, 0)]
        shape += [(right, 0), (right, deep / scale), (left, deep / scale)]
        points = [at(*p) for p in shape]
        labels.ax.fill(*zip(*points), facecolor=FACES[i], edgecolor="none", zorder=1)
        labels.line(*zip(*points[:-2]), color=EDGES[i], lw=1.8, zorder=4)
        slope, thick = math.tan(angle / 2), groove.belt_height
        for z in centers:
            belt = [at(z - top / 2, 0), at(z - top / 2 + thick * slope, thick), at(z + top / 2 - thick * slope, thick), at(z + top / 2, 0)]
            labels.fill(*map(np.array, zip(*belt)), facecolor=BELT_FACE, edgecolor=BELT_COLOR, lw=1.2, zorder=3)
        # etken çizgi, bd ve c
        labels.line(*zip(at(left, c), at(right, c)), color=TEXT_2, lw=0.9, ls=PITCH_LINE, zorder=5)
        half = groove.width / 2
        labels.arrow(at(-half, c), at(half, c), both=True)
        labels.text(*at(0, c / 2), f"bd = {plain(groove.width)} mm")
        labels.text(cx, at(0, (c + thick) / 2)[1] - 0.18, "kayış", va="top", color=TEXT_2)
        edge = at(left, 0)[0]
        for depth in (0, c):
            labels.line([edge - 0.28, edge], [at(0, depth)[1]] * 2, color=TEXT_2, lw=0.6)
        _short_dimension(labels, (edge - 0.2, at(0, 0)[1]), (edge - 0.2, at(0, c)[1]))
        labels.text(edge - 0.32, at(0, c / 2)[1], f"c = {plain(c)} mm", ha="right")
        # t, sağda
        edge = at(right, 0)[0]
        labels.line([at(centers[-1] + bottom / 2, t)[0], edge + 0.28], [at(0, t)[1]] * 2, color=TEXT_2, lw=0.6, zorder=2)
        labels.line([edge, edge + 0.28], [at(0, 0)[1]] * 2, color=TEXT_2, lw=0.6)
        labels.arrow((edge + 0.2, at(0, 0)[1]), (edge + 0.2, at(0, t)[1]), both=True)
        labels.text(edge + 0.28, at(0, t / 2)[1], f"t = {plain(t)} mm", ha="left")
        # b1 ve e, üstte
        corner = at(-top / 2, 0)
        labels.line([corner[0]] * 2, [corner[1] + 0.03, corner[1] + (0.7 if r.belts > 1 else 0.3)], color=TEXT_2, lw=0.6)
        labels.line([at(top / 2, 0)[0]] * 2, [corner[1] + 0.03, corner[1] + 0.3], color=TEXT_2, lw=0.6)
        labels.arrow((corner[0], corner[1] + 0.23), (at(top / 2, 0)[0], corner[1] + 0.23), both=True)
        labels.text(cx, corner[1] + 0.28, f"b1 = {fmt(top, 3)} mm", va="bottom")
        if r.belts > 1:
            other = at(e - top / 2, 0)[0]
            labels.line([other] * 2, [corner[1] + 0.03, corner[1] + 0.7], color=TEXT_2, lw=0.6)
            labels.arrow((corner[0], corner[1] + 0.63), (other, corner[1] + 0.63), both=True)
            labels.text((corner[0] + other) / 2, corner[1] + 0.68, f"e = {plain(e)} mm", va="bottom")
        # α: yanakların uzantısı yivin altında kesişir
        tip = np.array(at(0, apex[i]))
        for side in (-1, 1):
            down = 0.42 * np.array([side * math.sin(angle / 2), -math.cos(angle / 2)])
            labels.line(*zip(at(-side * bottom / 2, t), tip + down), color=TEXT, lw=0.8, ls=BASE_LINE, zorder=5)
        labels.line(*_arc(tip, 0.36, -math.pi / 2 - angle / 2, -math.pi / 2 + angle / 2), color=TEXT, lw=1.0, zorder=5)
        labels.text(tip[0], tip[1] - 0.46, f"α = {plain(round(math.degrees(angle), 6))}°", va="top", fontsize=10)
        labels.text(WIDTH * (0.25 + 0.5 * i), height - 0.45, f"{NAMES[i]}  ·  d = {plain(r.diameter[i])} mm", va="top", fontsize=11,
                    color=EDGES[i], fontweight="bold")
    figure_title(fig, f"Yiv ayrıntısı  ·  {r.size} (DIN 2211)  ·  kesik noktalı: etken çap")
    return fig


# ------------------------------------------------------------------ diş boşluğu

def _center(line) -> np.ndarray:
    return np.add(line.start, line.end) / 2


def build_tooth_figure(inp: BeltInput, r: TimingResult):
    """İki kasnaktan birer diş boşluğu ve komşu dişler, aynı ölçekte."""
    shape, pitch = TOOTH_SPACES[r.size], PITCHES[r.size].pitch
    window = pitch                       # komşu iki boşluğun ortasına kadar
    scale = 2.75 / (2 * window)
    material = 0.95                      # [inç] dibin altında gösterilen kısım
    floor_y = 0.45 + material
    surface = floor_y + shape.depth * scale
    height = surface + 1.75
    fig, labels = sheet(WIDTH, height)
    for i, (teeth, body, d) in enumerate(zip(r.teeth, r.bodies, r.diameter)):
        cx, radius = WIDTH * (0.25 + 0.5 * i), body.outer_diameter / 2

        def at(point: tuple[float, float]) -> tuple[float, float]:
            """Kasnağın merkezinden [mm] → yapraktaki yer; boşluğun ekseninde dış daire surface'tedir"""
            return cx + point[0] * scale, surface + (point[1] - radius) * scale

        before, own, after = (tooth_pieces(r.size, teeth, k) for k in (-1, 0, 1))
        middle = len(own) // 2                                 # dip doğrusu
        pieces = (*before[middle + 1:], *own, *after[:middle])
        x, y = np.array([_center(before[middle]), *(p for piece in pieces for p in piece.points()), _center(after[middle])]).T
        x, y = cx + x * scale, surface + (y - radius) * scale
        labels.ax.fill([*x, x[-1], x[0]], [*y, floor_y - material, floor_y - material], facecolor=FACES[i], edgecolor="none", zorder=1)
        labels.line(x, y, color=EDGES[i], lw=1.8, zorder=4)
        for circle, style in ((radius, BASE_LINE), (d / 2, PITCH_LINE)):
            half = math.asin(window / circle)
            arc = np.column_stack(_arc((0, 0), circle, math.pi / 2 - half, math.pi / 2 + half))
            labels.line(*zip(*map(at, arc)), color=TEXT_2, lw=1.0, ls=style, zorder=3)
        bottom, half = radius - shape.depth, shape.bottom_width / 2
        # hg, solda
        edge = cx - window * scale
        labels.line([edge - 0.28, cx], [surface] * 2, color=TEXT_2, lw=0.6, zorder=2)
        labels.line([edge - 0.28, at((-half, 0))[0]], [floor_y] * 2, color=TEXT_2, lw=0.6, zorder=2)
        labels.arrow((edge - 0.2, floor_y), (edge - 0.2, surface), both=True)
        labels.text(edge - 0.27, (floor_y + surface) / 2, f"hg = {plain(shape.depth)} mm", ha="right")
        # u, sağda: dış daire ile taksimat dairesi arası
        edge, line = cx + window * scale, surface + shape.pitch_line / 2 * scale
        for level in (surface, line):
            labels.line([cx, edge + 0.28], [level] * 2, color=TEXT_2, lw=0.6, zorder=2)
        _short_dimension(labels, (edge + 0.2, surface), (edge + 0.2, line))
        labels.text(edge + 0.33, (surface + line) / 2, f"u = {plain(shape.pitch_line / 2)} mm", ha="left")
        # bw, dipte: yanakların dipteki aralığı
        for side in (-1, 1):
            labels.line([at((side * half, 0))[0]] * 2, [floor_y, floor_y - 0.29], color=TEXT_2, lw=0.6)
        labels.arrow((at((-half, 0))[0], floor_y - 0.23), (at((half, 0))[0], floor_y - 0.23), both=True)
        labels.text(cx, floor_y - 0.34, f"bw = {plain(shape.bottom_width)} mm", va="top")
        # φ: sağ yanağın boşluğun ekseniyle açısı
        corner = np.array(at((half, bottom)))
        reach = shape.depth * scale + 0.5
        flank = shape.flank_angle
        labels.line([corner[0]] * 2, [corner[1], corner[1] + reach + 0.08], color=TEXT, lw=0.8, zorder=5)
        labels.line(*zip(corner, corner + (reach + 0.08) * np.array([math.sin(flank), math.cos(flank)])), color=TEXT, lw=0.8, zorder=5)
        labels.line(*_arc(corner, reach, math.pi / 2 - flank, math.pi / 2), color=TEXT, lw=1.0, zorder=5)
        labels.text(corner[0] + reach * math.sin(flank / 2), corner[1] + reach + 0.1, f"φ = {plain(shape.flank_degrees)}°", va="bottom")
        # yuvarlatmalar, boşluğun solunda
        _, root, _, tip, _ = half_space(r.size, teeth)
        for arc, place, words, va in ((root, (cx - 0.85, floor_y - 0.58), f"rb = {plain(shape.root_radius)} mm", "top"),
                                      (tip, (cx - 0.95, surface + 0.42), f"rt = {plain(shape.tip_radius)} mm", "bottom")):
            start = at((-arc.middle[0], arc.middle[1]))
            labels.ax.annotate("", start, xytext=place, zorder=6, arrowprops={
                "arrowstyle": "-|>", "color": TEXT, "lw": 0.8, "mutation_scale": 9, "shrinkA": 0, "shrinkB": 0})
            labels.text(place[0], place[1] + (0.04 if va == "bottom" else -0.04), words, va=va)
        labels.text(cx, height - 0.45, NAMES[i], va="top", fontsize=11, color=EDGES[i], fontweight="bold")
        labels.text(cx, height - 0.68, f"z = {teeth}, d = {fmt(d, 3)} mm, da = {fmt(body.outer_diameter, 3)} mm", va="top")
    for x, words, style in ((3.4, "dış daire", BASE_LINE), (6.0, "taksimat dairesi", PITCH_LINE)):
        labels.line([x, x + 0.5], [0.2, 0.2], color=TEXT_2, lw=1.0, ls=style)
        labels.text(x + 0.58, 0.2, words, ha="left")
    figure_title(fig, f"Diş boşluğu (enine kesit)  ·  {r.size}, p = {plain(pitch)} mm (ISO 5294)")
    return fig


def plot_layout(inp: BeltInput, r: BeltResult, path: str | Path) -> Path:
    return save_figure(build_layout_figure(inp, r), path)


def plot_sections(inp: BeltInput, r: BeltResult, path: str | Path) -> Path:
    return save_figure(build_sections_figure(inp, r), path)


def plot_groove(inp: BeltInput, r: VResult, path: str | Path) -> Path:
    return save_figure(build_groove_figure(inp, r), path)


def plot_tooth_space(inp: BeltInput, r: TimingResult, path: str | Path) -> Path:
    return save_figure(build_tooth_figure(inp, r), path)
