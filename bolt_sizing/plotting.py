"""Cıvata çizimleri (PNG): grubun önden görünüşü ve bir cıvatanın ekseninden bağlantı kesiti.

Yaprakların birimi inçtir; her çizim kendi ölçeğiyle (inç/mm) yerleştirilir.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np

from shaft_sizing.drawing import EDGES, FACES, PITCH_LINE, figure_title, save_figure
from shaft_sizing.labels import Labels, Place, sheet, spread
from shaft_sizing.plotting import COLOR_RES, TEXT, TEXT_2
from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain

from .models import BoltLoad, JointInput, JointResult
from .report import hardest, size_text
from .stiffness import bearing_diameter, hole_diameter
from .tables import Thread

WIDTH = 10.5                     # [inç] yaprağın genişliği


def _circle(center, radius: float, points: int = 73) -> tuple[np.ndarray, np.ndarray]:
    angles = np.linspace(0, 2 * math.pi, points)
    return center[0] + radius * np.cos(angles), center[1] + radius * np.sin(angles)


# ------------------------------------------------------------------ cıvata grubu

PULL, PUSH = (FACES[1], EDGES[1]), (FACES[0], EDGES[0])       # (dolgu, kenar): ayıran, bastıran eksenel kuvvet
NEUTRAL = ("#ececec", TEXT_2)
SHEAR_COLOR, FORCE_COLOR = COLOR_RES, TEXT
FIELD, FIELD_HEIGHT = 6.9, 5.6   # grubun çizildiği alan
MARGIN, TIGHT_MARGIN = 1.05, 0.65    # alanın kenarında oklar ve yazılar için; çok cıvatada değer yazılmaz, yer kalır
SMALLEST = 5.0                   # [punto] daireye bundan küçük numara yazılmaz
CROWDED = 9                      # bundan çok cıvatada Fiş küçük yazıyla
MANY = 20                        # bundan çok cıvatada Fiş yalnız en çok zorlananda yazılır
RING = 0.05                      # en çok zorlanan cıvatanın halkasının daireden uzaklığı
FAR = 1.75                       # nokta, grubun yarı genişliğinin bu kadar katından uzaksa kenara konur


def axial_colors(axial: float) -> tuple[str, str]:
    return PULL if axial > 0 else PUSH if axial < 0 else NEUTRAL


def axial_text(axial: float) -> str:
    """İşaretiyle: '+7812,5 N', '−1182,4 N'."""
    text = fmt(abs(axial), 1)
    return f"{'' if text == '0,0' else '+' if axial > 0 else '−'}{text} N"


def _around(x: float, y: float, start: float) -> Iterator[Place]:
    """Bir noktanın çevresindeki yazı yerleri, yakından uzağa."""
    for away in (0.05, 0.12, 0.22, 0.35, 0.5, 0.7, 0.95, 1.25, 1.6, 2.1):
        for angle in (0, 180, 90, 270, 35, 145, 325, 215, 65, 115, 295, 245):
            ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            yield (x + (start + away) * ux, y + (start + away) * uy, "left" if ux > 0.1 else "right" if ux < -0.1 else "center",
                   "bottom" if uy > 0.1 else "top" if uy < -0.1 else "center")


class GroupLayout:
    """Grubun yapraktaki yeri: ölçek, cıvataların ve kuvvetin etkidiği noktanın yaprak koordinatları."""

    def __init__(self, inp: JointInput):
        places = np.array(inp.group.positions, float)
        self.center = np.array([math.fsum(places[:, 0]), math.fsum(places[:, 1])]) / len(places)
        point = np.array(inp.group.point[:2], float)
        low, high = places.min(axis=0), places.max(axis=0)
        half = float((high - low).max()) / 2
        self.far = math.hypot(*(point - self.center)) > FAR * half * (1 + 1e-9)
        if not self.far:
            low, high = np.minimum(low, point), np.maximum(high, point)
        size = high - low
        margin = MARGIN if len(places) <= MANY else TIGHT_MARGIN
        room = np.array([FIELD - 2 * margin, FIELD_HEIGHT - 2 * margin])
        self.scale = float(min(space / length for space, length in zip(room, size) if length > 0))
        self._origin, self._middle = (low + high) / 2, np.array([FIELD / 2, FIELD_HEIGHT / 2])
        self.bolts = [self.sheet(place) for place in places]
        self.centroid = self.sheet(self.center)
        self.point = self._edge(point) if self.far else self.sheet(point)
        gaps = [float(np.hypot(*(np.array(self.bolts[:i]) - self.bolts[i]).T).min()) for i in range(1, len(self.bolts))]
        self.radius = min(0.15, 0.36 * min(gaps))
        # En uzun Q oku; sık dizilimde ucu iki komşunun arasında kalır, okların sığmadığı dizilimde de seçilebilir
        self.reach = max(0.12, min(0.8, 1.5 * min(gaps) - self.radius - RING))

    def sheet(self, place: np.ndarray) -> np.ndarray:
        return self._middle + self.scale * (place - self._origin)

    def _edge(self, point: np.ndarray) -> np.ndarray:
        """Uzaktaki nokta için, ağırlık merkezinden ona giden doğrunun alanın kenarına yakın yeri."""
        ux, uy = (point - self.center) / math.hypot(*(point - self.center))
        away = min((limit - (at if u > 0 else size - at)) / abs(u) for u, at, size, limit in (
            (ux, self.centroid[0], FIELD, FIELD - 0.45), (uy, self.centroid[1], FIELD_HEIGHT, FIELD_HEIGHT - 0.45)) if u)
        return self.centroid + away * np.array([ux, uy])


def _legend(labels: Labels, inp: JointInput, loads: Sequence[BoltLoad], layout: GroupLayout, worst: int) -> None:
    """Sağdaki açıklamalar ve kuvvetin değerleri."""
    x, y, step = FIELD + 0.25, FIELD_HEIGHT - 0.25, 0.3

    def row(words: str, lines: int = 1) -> float:
        nonlocal y
        top = y
        labels.text(x + 0.45, y, words, ha="left", va="top", linespacing=1.35)
        y -= step + 0.2 * (lines - 1)
        return top - 0.08
    if inp.has_axial:
        for colors, words, shown in ((PULL, "ayıran eksenel kuvvet (Fiş, +)", any(b.axial > 0 for b in loads)),
                                     (PUSH, "bastıran eksenel kuvvet (Fiş, −)", any(b.axial < 0 for b in loads)),
                                     (NEUTRAL, "eksenel kuvvet yok", any(b.axial == 0 for b in loads))):
            if shown:
                labels.fill(*_circle((x + 0.17, row(words)), 0.095), facecolor=colors[0], edgecolor=colors[1], lw=1.6)
    if inp.has_shear:
        at = row(f"Q, enine kuvvet; en uzun ok\n{fmt(max(b.shear for b in loads), 1)} N", 2)
        labels.arrow((x, at), (x + 0.36, at), color=SHEAR_COLOR, lw=2.0, scale=12)
    at = row("cıvataların ağırlık merkezi")
    labels.ax.plot(x + 0.17, at, "+", ms=11, mew=1.8, color=TEXT)
    away = math.hypot(*(np.array(inp.group.point[:2]) - layout.center))
    at = row(f"kuvvetin etkidiği nokta; ölçek dışı, ağırlık\nmerkezinden {plain(round(away, 1))} mm uzakta", 2) if layout.far else \
        row("kuvvetin etkidiği nokta")
    labels.ax.plot(x + 0.17, at, "x", ms=9, mew=2.0, color=TEXT)
    if inp.has_shear:
        at = row("kuvvetin düzlemdeki yönü")
        labels.arrow((x, at), (x + 0.36, at), color=FORCE_COLOR, lw=2.4, scale=15)
    at = row("en çok zorlanan cıvata")
    for radius in (0.075, 0.12):
        labels.ax.plot(*_circle((x + 0.17, at), radius), color=TEXT, lw=1.6 if radius > 0.1 else 0.9)
    y -= 0.12
    (fx, fy, fz), (px, py, pz) = inp.group.force, inp.group.point
    b = loads[worst]
    lines = [*(f"{name} = {plain(value).replace('-', '−')} N" for name, value in (("Fx", fx), ("Fy", fy), ("Fz", fz))), "",
             *(f"{name} = {plain(value).replace('-', '−')} mm" for name, value in (("X", px), ("Y", py), ("Z", pz))), "",
             f"En çok zorlanan {worst + 1}. cıvata:"]
    lines += [f"Fiş = {axial_text(b.axial)}"] if inp.has_axial else []
    lines += [f"Q = {fmt(b.shear, 1)} N"] if inp.has_shear else []
    labels.text(x, y, "\n".join(lines), ha="left", va="top", linespacing=1.45)


def build_group_figure(inp: JointInput, loads: Sequence[BoltLoad]):
    """Cıvatalar yerlerinde, ölçekli; x sağa, y yukarı. Seçim yapılamasa da çizilir."""
    fig, labels = sheet(WIDTH, FIELD_HEIGHT + 0.4)
    layout, worst = GroupLayout(inp), hardest(inp, loads)
    labels.reserve(figure_title(fig, f"Cıvata grubu  ·  {len(loads)} cıvata, kuvvetler en büyük yükte  ·  x sağa, y yukarı"))
    _legend(labels, inp, loads, layout, worst)
    labels.block([FIELD + 0.1] * 2, [0, FIELD_HEIGHT])

    largest = max(b.shear for b in loads)
    size = min(9.0, 72 * layout.radius * (0.95 if len(loads) < 10 else 0.88 if len(loads) < 100 else 0.62))
    outside = size < SMALLEST and len(loads) <= MANY     # numara dairenin içine sığmaz
    for i, (b, at) in enumerate(zip(loads, layout.bolts)):
        face, edge = axial_colors(b.axial)
        labels.cover(*_circle(at, layout.radius), facecolor=face, edgecolor=edge, lw=1.6, zorder=5)
        if i == worst:
            labels.line(*_circle(at, layout.radius + RING), color=TEXT, lw=1.8, zorder=4.5)
        if not outside:
            labels.text(*at, str(i + 1), fontsize=size, va="center_baseline")
        if b.shear > 1e-9 * largest:
            unit = np.array([b.shear_x, b.shear_y]) / b.shear
            start = at + (layout.radius + RING) * unit
            labels.arrow(tuple(start), tuple(start + layout.reach * b.shear / largest * unit), color=SHEAR_COLOR,
                         lw=min(2.0, 7 * layout.reach), scale=min(12, 40 * layout.reach), zorder=4)       # dairelerin altında
    labels.ax.plot(*layout.centroid, "+", ms=11, mew=1.8, color=TEXT, zorder=6)
    _block_mark(labels, layout.centroid)
    labels.ax.plot(*layout.point, "x", ms=9, mew=2.0, color=TEXT, zorder=6)
    _block_mark(labels, layout.point)
    fx, fy, _ = inp.group.force
    if fx or fy:
        labels.arrow(tuple(layout.point), tuple(_force_tip(layout, np.array([fx, fy]) / math.hypot(fx, fy))), color=FORCE_COLOR,
                     lw=2.4, scale=15, zorder=4)
    if layout.far:
        labels.line(*zip(layout.centroid, layout.point), color=TEXT_2, lw=0.8, ls=(0, (2, 3)), zorder=2)

    if outside:
        for i, at in enumerate(layout.bolts):
            text = labels.place(str(i + 1), _around(*at, layout.radius + RING), inside=True, fontsize=8.5, fontweight="bold")
            _tie(labels, text, at, layout.radius + RING)
    order = sorted(range(len(loads)), key=lambda i: i != worst)
    for i in order if inp.has_axial else ():
        if i == worst or len(loads) <= MANY:
            text = labels.place(axial_text(loads[i].axial), _around(*layout.bolts[i], layout.radius + (RING if i == worst else 0)),
                                inside=True, fontsize=9.5 if len(loads) <= CROWDED else 8, fontweight="bold" if i == worst else "normal")
            _tie(labels, text, layout.bolts[i], layout.radius + RING)
    return fig


def _tie(labels: Labels, text, at: np.ndarray, radius: float) -> None:
    """Dairesinden uzakta kalan yazıyı ona ince bir çizgiyle bağlar."""
    box = text.get_window_extent().padded(3).transformed(labels.ax.transData.inverted())
    end = np.clip(at, (box.x0, box.y0), (box.x1, box.y1))
    away = float(np.hypot(*(end - at)))
    if away > radius + 0.15:
        labels.line(*zip(at + radius * (end - at) / away, end), color=TEXT_2, lw=0.6, zorder=3)


def _block_mark(labels: Labels, at: np.ndarray) -> None:
    labels.block([at[0] - 0.08, at[0] + 0.08], [at[1], at[1]])
    labels.block([at[0], at[0]], [at[1] - 0.08, at[1] + 0.08])


def _force_tip(layout: GroupLayout, unit: np.ndarray) -> np.ndarray:
    """Kuvvet okunun ucu: alanın içinde ve bir dairenin altında kalmayacak en uzun boyda."""
    tips = [layout.point + length * unit for length in np.arange(0.8, 0.24, -0.04)]
    inside = [tip for tip in tips if (tip > 0.1).all() and (tip < (FIELD, FIELD_HEIGHT)).all()] or tips[-1:]
    clear = [tip for tip in inside if min(np.hypot(*(np.array(layout.bolts) - tip).T)) > layout.radius + RING + 0.03]
    return (clear or inside)[0]


def plot_group(inp: JointInput, loads: Sequence[BoltLoad], path: str | Path) -> Path:
    return save_figure(build_group_figure(inp, loads), path)


# ------------------------------------------------------------------ bağlantı kesiti

SECTION_WIDTH, SECTION_HEIGHT = 5.0, 6.3      # kesitin yaprakta kaplayabileceği yer
LEFT = 3.1                                    # solda ölçüler için; kalanı sağda
STEEL, STEEL_EDGE = "#eef0f2", "#444444"      # cıvata ve somun
PART_FACES = (FACES[0], FACES[1])
GASKET_FACE, GASKET_EDGE = "#bfe8dc", "#00785f"
BODY_FACE = "#e4e4e4"


def drawn_width(inp: JointInput, r: JointResult) -> float:
    """Parçaların çizilen genişliği: DA, girilmediyse dw + lk."""
    outer = inp.grip.outer_diameter
    return bearing_diameter(inp.grip, r.thread) + r.stiffness.grip_length if outer is None else outer


def bolt_pieces(inp: JointInput, r: JointResult) -> list[tuple[float | None, float, float]]:
    """Cıvatanın gövdesi baştan uca: (çap; dişli kısımda None, başın altından başladığı ve bittiği yer) [mm]."""
    t, lk = r.thread, r.stiffness.grip_length
    if inp.bolt.segments is None:
        shank, end = r.stiffness.shank, r.stiffness.bolt_length
        return [*([(t.d, 0.0, shank)] if shank else []), (None, shank, end)]
    pieces, at = [], 0.0
    for diameter, length in inp.bolt.segments:           # boyların toplamı lk'yı tutmayabilir; not düşülür
        if at < lk:
            pieces.append((diameter, at, min(at + length, lk)))
            at = pieces[-1][2]
    end = lk + (t.nut + 2 * t.pitch if inp.tapped is None else inp.tapped.depth)
    return [*pieces, (None, at, end)]


class _Section:
    """Kesitin yapraktaki yeri: mm'den inçe; x eksenden, y parçaların üstünden aşağıya."""

    def __init__(self, inp: JointInput, r: JointResult):
        t, lk, tapped = r.thread, r.stiffness.grip_length, inp.tapped is not None
        self.width = drawn_width(inp, r)
        self.end = bolt_pieces(inp, r)[-1][2]
        self.hole_end = max(self.end, lk + inp.tapped.depth) + 1.5 * t.pitch if tapped else 0.0     # gövdedeki diş
        self.bottom = self.hole_end + max(0.8 * t.d, 0.06 * lk) if tapped else max(self.end, lk + t.nut)
        self.scale = min(SECTION_WIDTH / max(self.width, t.corners), SECTION_HEIGHT / (t.head_height + self.bottom))
        self.height = self.scale * (t.head_height + self.bottom)
        self.cx = LEFT + SECTION_WIDTH / 2
        self.top = 0.95 + self.scale * self.bottom       # parçaların üst yüzü

    def x(self, value):
        return self.cx + self.scale * np.asarray(value, float)

    def y(self, depth):
        return self.top - self.scale * np.asarray(depth, float)

    def box(self, x0: float, x1: float, depth0: float, depth1: float) -> tuple[np.ndarray, np.ndarray]:
        return self.x([x0, x1, x1, x0]), self.y([depth0, depth0, depth1, depth1])


def _draw_parts(labels: Labels, s: _Section, inp: JointInput, r: JointResult) -> list[tuple[float, float, str]]:
    """Kesilen parçalar ve gövde; (üst, alt, yazı): parçaların kalınlıkları."""
    grip, wide, hole, half = inp.grip, inp.grip.outer_diameter is None, hole_diameter(inp.grip, r.thread) / 2, s.width / 2
    rows, depth = [], 0.0
    pieces = [(layer.thickness, PART_FACES[i % 2], TEXT_2, "////" if i % 2 == 0 else "\\\\\\\\", "") for i, layer in enumerate(grip.layers)]
    if grip.gasket is not None:
        pieces.append((grip.gasket.thickness, GASKET_FACE, GASKET_EDGE, "xxxx", "conta "))
    if inp.tapped is not None:
        pieces.append((s.bottom - r.stiffness.grip_length, BODY_FACE, TEXT_2, "///", ""))
    for k, (thickness, face, edge, hatch, name) in enumerate(pieces):
        body = inp.tapped is not None and k == len(pieces) - 1
        inner = r.thread.d / 2 if body else hole
        for side in (-1, 1):
            x, y = s.box(side * inner, side * half, depth, depth + thickness)
            labels.cover(x, y, facecolor=face, edgecolor=edge, hatch=hatch, lw=0.0, zorder=1)
            for rx, ry in ((x[[0, 1]], y[[0, 1]]), *(() if body else ((x[[3, 2]], y[[3, 2]]), (x[[0, 3]], y[[0, 3]])))):
                labels.line(rx, ry, color=STEEL_EDGE, lw=1.1, zorder=3)
            labels.line(x[[1, 2]], y[[1, 2]], color=STEEL_EDGE, lw=1.1, ls=(0, (5, 3)) if wide or body else "-", zorder=3)
        if body:                                         # delinmiş ve diş açılmış delik; altı dolu
            tip, end = s.hole_end, s.hole_end + 0.3 * r.thread.d
            labels.cover(s.x([-inner, 0, inner, inner, -inner]), s.y([tip, end, tip, s.bottom, s.bottom]), facecolor=face,
                         edgecolor=edge, hatch=hatch, lw=0.0, zorder=1)
            labels.line(s.x([-inner, -inner, 0, inner, inner]), s.y([depth, tip, end, tip, depth]), color=STEEL_EDGE, lw=1.0, zorder=3)
        else:
            rows.append((depth, depth + thickness, f"{name}{plain(thickness)} mm"))
        depth += thickness
    return rows


def _draw_bolt(labels: Labels, s: _Section, inp: JointInput, r: JointResult) -> None:
    t, lk = r.thread, r.stiffness.grip_length

    def hexagon(depth0: float, depth1: float) -> None:
        half = t.corners / 2
        labels.cover(*s.box(-half, half, depth0, depth1), facecolor=STEEL, edgecolor=STEEL_EDGE, lw=1.3, zorder=6)
        for x in (-half / 2, half / 2):                  # köşeden köşeye bakışta önde kalan iki ayrıt
            labels.line(s.x([x, x]), s.y([depth0, depth1]), color=STEEL_EDGE, lw=0.8, zorder=7)
    for diameter, start, end in bolt_pieces(inp, r):
        half = (t.d if diameter is None else diameter) / 2
        labels.cover(*s.box(-half, half, start, end), facecolor=STEEL, edgecolor=STEEL_EDGE, lw=1.1, zorder=4)
        if diameter is None:
            for x in (-t.d3 / 2, t.d3 / 2):
                labels.line(s.x([x, x]), s.y([start, end]), color=STEEL_EDGE, lw=0.5, zorder=5)
    hexagon(-t.head_height, 0.0)
    if inp.tapped is None:
        hexagon(lk, lk + t.nut)
    labels.line(s.x([0, 0]), [s.y(-t.head_height) + 0.1, s.y(s.bottom) - 0.1], color=TEXT_2, lw=0.8, ls=PITCH_LINE, zorder=8)


def build_section_figure(inp: JointInput, r: JointResult):
    """Bir cıvatanın ekseninden kesit; iki yönde aynı ölçek, baş üstte."""
    s, t, lk = _Section(inp, r), r.thread, r.stiffness.grip_length
    fig, labels = sheet(WIDTH, s.height + 0.95 + 1.15)
    rows = _draw_parts(labels, s, inp, r)
    _draw_bolt(labels, s, inp, r)
    thin = dict(color=TEXT_2, lw=0.6, zorder=2)
    half, top = s.width / 2, float(s.y(0))

    # Solda sıkma boyu ve cıvata boyu
    edge = float(s.x(-max(half, t.corners / 2)))
    lengths = [("lk", lk)] + ([("l", r.stiffness.bolt_length)] if r.stiffness.bolt_length is not None else [])
    column = edge - 0.22
    for name, length in lengths:
        bottom = float(s.y(length))
        inner = s.x(-half if name == "lk" else -t.d / 2) if inp.tapped is None else s.x(-half)
        labels.line([float(inner) - 0.04, column - 0.06], [bottom, bottom], **thin)
        labels.arrow((column, top), (column, bottom), both=True)
        middle = (top + bottom) / 2
        text = labels.place(f"{name} = {plain(round(length, 3))} mm",
                     [(column - 0.06, middle + shift, "right", "center") for shift in _shifts(0.06, 2.0)], fontsize=10.5)
        last, column = column, text.get_window_extent().x0 / fig.dpi - 0.12
    labels.line([edge - 0.04, last - 0.06], [top, top], **thin)

    # Sağda kalınlıklar ve vidalama derinliği
    edge = float(s.x(max(half, t.corners / 2)))
    if inp.tapped is not None:
        words = f"vidalama derinliği\n{plain(inp.tapped.depth)} mm" + (f" ({inp.tapped.material})" if inp.tapped.material else "")
        rows.append((lk, lk + inp.tapped.depth, words))
    column, heights = edge + 0.22, [0.36 if "\n" in words else 0.19 for *_, words in rows]
    middles = [-(float(s.y(a)) + float(s.y(b))) / 2 for a, b, _ in rows]
    places = _stack(middles, heights, -(top + 0.75), -0.12)
    for (start, end, words), middle, place in zip(rows, middles, places):
        y0, y1 = float(s.y(start)), float(s.y(end))
        for y in (y0, y1):
            labels.line([float(s.x(half)) + 0.04, column + 0.06], [y, y], **thin)
        if y0 - y1 > 0.2:
            labels.arrow((column, y0), (column, y1), both=True)
        else:                                            # ince parçada oklara yer yok
            labels.line([column, column], [y0, y1], color=TEXT, lw=1.6, zorder=6)
        labels.line([column + 0.04, column + 0.14, column + 0.24], [-middle, -place, -place], color=TEXT_2, lw=0.6, zorder=2)
        labels.text(column + 0.29, -place, words, ha="left", linespacing=1.25)

    # Üstte delik, altta dış çap
    hole = hole_diameter(inp.grip, t) / 2
    level = float(s.y(-t.head_height)) + 0.2
    for x in s.x([-hole, hole]):
        labels.line([x, x], [top, level + 0.05], color=TEXT_2, lw=0.6, ls=(0, (3, 2)), zorder=7)
    _dimension(labels, float(s.x(-hole)), float(s.x(hole)), level, f"dh = {plain(2 * hole)} mm", up=True)
    level = float(s.y(s.bottom)) - 0.24
    if inp.grip.outer_diameter is None:
        labels.text(s.cx, level - 0.02, "parçalar geniş; kesik kenarların ötesi çizilmedi", va="top", fontsize=9.5)
    else:
        below = float(s.y(s.bottom if inp.tapped is not None or half <= t.corners / 2 else lk))
        for x in s.x([-half, half]):
            labels.line([x, x], [below - 0.04, level - 0.05], **thin)
        _dimension(labels, float(s.x(-half)), float(s.x(half)), level, f"DA = {plain(inp.grip.outer_diameter)} mm", up=False)
    figure_title(fig, f"Bağlantı kesiti  ·  {size_text(t.name)}, kalite {r.grade}")
    labels.text(0.13, s.height + 0.95 + 0.62, _bolt_name(inp, r), ha="left", va="center", fontsize=9.5, color=TEXT_2)
    return fig


def _bolt_name(inp: JointInput, r: JointResult) -> str:
    words = [f"cıvata {size_text(r.thread.name)}"]
    if r.stiffness.bolt_length is not None:
        words.append(f"l = {plain(round(r.stiffness.bolt_length, 3))} mm")
    words.append("gövdeye vidalanır" if inp.tapped is not None else "somunlu")
    return ", ".join(words)


def _dimension(labels: Labels, x0: float, x1: float, y: float, words: str, up: bool) -> None:
    """Yatay ölçü; dar aralıkta oklar dışarıdan gelir."""
    if x1 - x0 > 0.3:
        labels.arrow((x0, y), (x1, y), both=True)
    else:
        labels.arrow((x0 - 0.25, y), (x0, y))
        labels.arrow((x1 + 0.25, y), (x1, y))
    labels.text((x0 + x1) / 2, y + (0.07 if up else -0.07), words, va="bottom" if up else "top", fontsize=10.5)


def _shifts(step: float, limit: float) -> Iterator[float]:
    """0, step, −step, 2·step, …"""
    yield 0.0
    for k in range(1, int(limit / step) + 1):
        yield from (k * step, -k * step)


def _stack(middles: Sequence[float], heights: Sequence[float], low: float, high: float) -> list[float]:
    """Artan yerleri, yazıların yüksekliği kadar ayırır."""
    offsets = np.cumsum([0.0, *((a + b) / 2 for a, b in zip(heights, heights[1:]))])
    placed = spread([m - o for m, o in zip(middles, offsets)], 0.0, low + heights[0] / 2, high - heights[-1] / 2 - offsets[-1])
    return [p + o for p, o in zip(placed, offsets)]


def plot_section(inp: JointInput, r: JointResult, path: str | Path) -> Path:
    return save_figure(build_section_figure(inp, r), path)
