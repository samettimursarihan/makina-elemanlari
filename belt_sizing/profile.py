"""Kasnakların ve kayışın biçimi: V yivi, diş boşluğu, eksenel yarım kesit, kayışın yolu, kayış boyunca gerilme.

Çizimler, STEP modeli ve gövdenin hacmi aynı biçimi kullanır. Enine kesitte küçük kasnağın merkezi (0; 0), büyüğünki
(a; 0) noktasındadır. Uzunluklar mm, açılar rad.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from shaft_sizing.hub_bore import keyway_size

from .geometry import TOL
from .models import BeltResult, FlatInput, FlatResult, PulleyBody, VResult
from .tables import GROOVES, PITCHES, PROFILES, TOOTH_SPACES

SMALL_ANGLE, LARGE_ANGLE = math.radians(34), math.radians(38)      # V yivinin açısı: küçük, büyük çaplarda
PATH_POINTS = 2000               # kayışın bir kasnaktaki yayında; boydaki hata 1e-6'nın altında kalır
ARC_STEP = math.radians(4)       # çizimde yayların noktaları arasındaki açı
Point = tuple[float, float]


# ------------------------------------------------------------------ V yivi

def groove_angle(profile: str, diameter: float) -> float:
    """α [rad]; diameter: etken çap."""
    return SMALL_ANGLE if diameter <= GROOVES[profile].small_angle_limit * (1 + TOL) else LARGE_ANGLE


def groove_widths(profile: str, diameter: float) -> tuple[float, float]:
    """(b1, b3): yivin dış çaptaki ve dipteki genişliği; diameter: etken çap."""
    groove, c = GROOVES[profile], PROFILES[profile].groove
    slope = 2 * math.tan(groove_angle(profile, diameter) / 2)
    return groove.width + c * slope, groove.width - (groove.depth - c) * slope


def groove_centers(r: VResult) -> tuple[float, ...]:
    """Yivlerin ortası, kasnağın orta düzleminden ölçülür."""
    spacing = PROFILES[r.size].spacing
    return tuple((k - (r.belts - 1) / 2) * spacing for k in range(r.belts))


# ------------------------------------------------------------------ dişli kasnağın diş boşluğu

@dataclass(frozen=True)
class Line:
    start: Point
    end: Point

    def points(self) -> list[Point]:
        return [self.start, self.end]

    def twice_area(self) -> float:
        """∫(x·dy − y·dx): başlangıç noktasından bakıldığında taranan alanın iki katı."""
        return self.start[0] * self.end[1] - self.end[0] * self.start[1]


@dataclass(frozen=True)
class Arc:
    center: Point
    radius: float
    start_angle: float
    end_angle: float                     # başlangıçtan büyükse saat yönünün tersine

    def at(self, angle: float) -> Point:
        return self.center[0] + self.radius * math.cos(angle), self.center[1] + self.radius * math.sin(angle)

    @property
    def start(self) -> Point:
        return self.at(self.start_angle)

    @property
    def end(self) -> Point:
        return self.at(self.end_angle)

    @property
    def middle(self) -> Point:
        return self.at((self.start_angle + self.end_angle) / 2)

    def points(self) -> list[Point]:
        count = max(2, math.ceil(abs(self.end_angle - self.start_angle) / ARC_STEP) + 1)
        return [self.at(angle) for angle in np.linspace(self.start_angle, self.end_angle, count)]

    def twice_area(self) -> float:
        (x0, y0), (x1, y1) = self.start, self.end
        return (self.radius ** 2 * (self.end_angle - self.start_angle) + self.center[0] * (y1 - y0)
                - self.center[1] * (x1 - x0))


Piece = Line | Arc


def _turned(point: Point, angle: float, mirror: bool = False) -> Point:
    x, y = (-point[0] if mirror else point[0]), point[1]
    return x * math.cos(angle) - y * math.sin(angle), x * math.sin(angle) + y * math.cos(angle)


def _moved(piece: Piece, angle: float, mirror: bool = False) -> Piece:
    """Merkez çevresinde döndürülmüş parça; mirror: önce y ekseninde aynalanır ve ters yönde gezilir."""
    if isinstance(piece, Line):
        ends = [_turned(p, angle, mirror) for p in (piece.start, piece.end)]
        return Line(*(ends[::-1] if mirror else ends))
    angles = (math.pi - piece.end_angle, math.pi - piece.start_angle) if mirror else (piece.start_angle, piece.end_angle)
    return Arc(_turned(piece.center, angle, mirror), piece.radius, angles[0] + angle, angles[1] + angle)


def tooth_radius(pitch: str, teeth: int) -> float:
    """R: dişli kasnağın dış yarıçapı da/2; dış çap, taksimat çapından 2u küçüktür."""
    return (PITCHES[pitch].pitch * teeth / math.pi - TOOTH_SPACES[pitch].pitch_line) / 2


def half_space(pitch: str, teeth: int) -> tuple[Piece, ...]:
    """Diş boşluğunun sağ yarısı, komşu dişin ortasına kadar; boşluğun ekseni +y, kasnağın merkezi (0; 0).

    Sırayla: dip, dip yuvarlatması (rb), yanak, baş yuvarlatması (rt), dış daire.
    """
    shape, radius = TOOTH_SPACES[pitch], tooth_radius(pitch, teeth)
    sin, cos = math.sin(shape.flank_angle), math.cos(shape.flank_angle)
    half, floor = shape.bottom_width / 2, radius - shape.depth
    # dip yayı: merkezi dipten ve yanaktan rb uzakta, boşluğun içinde
    root = (half - shape.root_radius * (1 - sin) / cos, floor + shape.root_radius)
    # baş yayı: merkezi yanaktan rt uzakta, dişin içinde; dış daireye içten teğet olduğundan |merkez| = R − rt
    side = (half + shape.tip_radius * cos, floor - shape.tip_radius * sin)
    along = side[0] * sin + side[1] * cos
    reach = -along + math.sqrt(along ** 2 - side[0] ** 2 - side[1] ** 2 + (radius - shape.tip_radius) ** 2)
    tip = (side[0] + reach * sin, side[1] + reach * cos)
    flank = shape.flank_angle
    root_arc = Arc(root, shape.root_radius, -math.pi / 2, -flank)
    tip_arc = Arc(tip, shape.tip_radius, math.pi - flank, math.atan2(tip[1], tip[0]))
    return (Line((0.0, floor), root_arc.start), root_arc, Line(root_arc.end, tip_arc.start), tip_arc,
            Arc((0.0, 0.0), radius, tip_arc.end_angle, math.pi / 2 - math.pi / teeth))


def tooth_pieces(pitch: str, teeth: int, k: int = 0) -> tuple[Piece, ...]:
    """k. boşluğun bütün çevresi, soldaki dişin ortasından sağdakininkine; saat yönünde sıralı."""
    turn, right = -2 * math.pi * k / teeth, half_space(pitch, teeth)
    outer, floor = right[-1], right[0]
    left = [_moved(piece, turn, mirror=True) for piece in reversed(right[1:-1])]
    whole_floor = Line(_turned((-floor.end[0], floor.end[1]), turn), _turned(floor.end, turn))
    return (_moved(outer, turn, mirror=True), *left, whole_floor, *(_moved(piece, turn) for piece in right[1:]))


def tooth_area(pitch: str, teeth: int) -> float:
    """A_diş: dişli kasnağın deliksiz enine kesit alanı [mm²]; doğru ve yaylardan kapalı formülle."""
    return -teeth * sum(piece.twice_area() for piece in half_space(pitch, teeth))


def tooth_outline(pitch: str, teeth: int) -> tuple[np.ndarray, np.ndarray]:
    """Dişli kasnağın kapalı çevresi (çizim için noktalar), merkezi (0; 0); bir boşluğun ekseni +y."""
    one = np.array([p for piece in tooth_pieces(pitch, teeth) for p in piece.points()[:-1]])
    turns = -2 * math.pi * np.arange(teeth) / teeth
    cos, sin = np.cos(turns)[:, None], np.sin(turns)[:, None]
    x, y = (one[:, 0] * cos - one[:, 1] * sin).ravel(), (one[:, 0] * sin + one[:, 1] * cos).ravel()
    return np.append(x, x[0]), np.append(y, y[0])


# ------------------------------------------------------------------ eksenel kesit

def half_section(r: BeltResult, i: int) -> tuple[np.ndarray, np.ndarray]:
    """i. kasnağın eksenel yarım kesiti (yuvasız): kapalı z ve yarıçap dizileri, orta düzlem z = 0.

    Dişli kasnakta dişin ortasından geçer. Deliği sığmayan kasnak deliksiz çizilir.
    """
    body, half = r.bodies[i], r.bodies[i].total_width / 2
    outer = body.outer_diameter / 2
    if isinstance(r, VResult):
        (top, bottom), root = groove_widths(r.size, r.diameter[i]), body.root_diameter / 2
        rim = [(-half, outer)]
        for z in groove_centers(r):
            rim += [(z - top / 2, outer), (z - bottom / 2, root), (z + bottom / 2, root), (z + top / 2, outer)]
        rim.append((half, outer))
    elif body.flange_diameter is not None:
        flange, face = body.flange_diameter / 2, body.face_width / 2
        rim = [(-half, flange), (-face, flange), (-face, outer), (face, outer), (face, flange), (half, flange)]
    else:
        rim = [(-half, outer), (half, outer)]
    inner = drawn_bore(body) / 2
    left = [(-half, inner)]
    if body.web is not None:
        hub, limit, web = body.hub_diameter / 2, body.rim_inner / 2, body.web / 2
        left += [(-half, hub), (-web, hub), (-web, limit), (-half, limit)]
    points = [*left, *rim, *((-z, radius) for z, radius in reversed(left))]
    points.append(points[0])
    z, radius = np.array(points).T
    return z, radius


def drawn_bore(body: PulleyBody) -> float:
    """Çizilen delik; gövdeye sığmıyorsa 0."""
    return 0.0 if body.volume is None else body.bore


def bore_outline(body: PulleyBody, points: int = 180) -> tuple[np.ndarray, np.ndarray] | None:
    """Deliğin, varsa +y'deki feder yuvasıyla kapalı çevresi, merkezi (0; 0); çizilecek delik yoksa None."""
    radius = drawn_bore(body) / 2
    if not radius:
        return None
    if not body.keyway:
        angles = np.linspace(0, 2 * math.pi, points)
        return radius * np.cos(angles), radius * np.sin(angles)
    width, depth = keyway_size(body.bore)
    start = math.pi / 2 + math.asin(width / 2 / radius)
    angles = np.linspace(start, 3 * math.pi - start, points)
    x = [*(radius * np.cos(angles)), width / 2, -width / 2]
    y = [*(radius * np.sin(angles)), radius + depth, radius + depth]
    return np.array([*x, x[0]]), np.array([*y, y[0]])


# ------------------------------------------------------------------ kayış

def tangent_points(r: BeltResult, crossed: bool = False) -> tuple[Point, Point, Point, Point]:
    """Kayışın kasnaklara değdiği noktalar, kayışın gidiş sırasıyla: gergin kolun büyük ve küçük kasnaktaki, gevşek kolun
    küçük ve büyük kasnaktaki ucu. Küçük kasnak saat yönünde döner, gergin kol ona alttan gelir."""
    (r1, r2), a = (d / 2 for d in r.diameter), r.center_distance
    cos = (r1 + r2 if crossed else r1 - r2) / a          # kolun ortak normali: küçük kasnağın değme noktasının yönü
    sin, side = math.sqrt(1 - cos ** 2), -1 if crossed else 1
    return ((a + side * r2 * cos, -side * r2 * sin), (r1 * cos, -r1 * sin), (r1 * cos, r1 * sin),
            (a + side * r2 * cos, side * r2 * sin))


def belt_path(r: BeltResult, crossed: bool = False, points: int = PATH_POINTS) -> tuple[np.ndarray, np.ndarray]:
    """Kayışın etken çizgisi, kapalı x ve y dizileri; kayışın gidiş yönünde: gergin kol, küçük kasnak, gevşek kol, büyük
    kasnak. points: bir kasnaktaki yayın nokta sayısı."""
    start, *_ = tangent_points(r, crossed)
    (r1, r2), (wrap1, wrap2), a = (d / 2 for d in r.diameter), r.wrap, r.center_distance
    small = math.pi + np.linspace(wrap1 / 2, -wrap1 / 2, points)           # alttan üste, saat yönünde
    large = np.linspace(wrap2 / 2, -wrap2 / 2, points) * (-1 if crossed else 1)
    x = np.concatenate([[start[0]], r1 * np.cos(small), a + r2 * np.cos(large)])
    y = np.concatenate([[start[1]], r1 * np.sin(small), r2 * np.sin(large)])
    x[-1], y[-1] = start
    return x, y


def stress_along_belt(inp: FlatInput, r: FlatResult, points: int = 200) -> tuple[np.ndarray, ...]:
    """Düz kayışta (yol [mm], σs, çekme, eğilme [MPa]); yol gergin kolun başından, kayışın gidiş yönünde.

    Bölümlerin sınırında yol iki kez geçer: eğilme gerilmesi kasnağın başında ve sonunda sıçrar.
    """
    (d1, d2), (wrap1, wrap2), mu = r.diameter, r.wrap, r.friction
    tight, slack = r.sigma_tight, r.sigma_tight / r.tension_ratio
    small, large = np.linspace(0, wrap1, points), np.linspace(0, wrap2, points)
    if wrap2 > wrap1:                    # kuvvet yalnız son β1 radyanında artar; başladığı nokta da dizide olsun
        large = np.unique(np.append(large, wrap2 - wrap1))
    lengths = [np.array([0, r.span]), small * d1 / 2, np.array([0, r.span]), large * d2 / 2]
    pulls = [np.full(2, tight), tight * np.exp(-mu * small), np.full(2, slack),
             slack * np.exp(mu * np.maximum(0, large - (wrap2 - wrap1)))]
    bends = [0.0, inp.material.bending_modulus * inp.thickness / d1, 0.0, inp.material.bending_modulus * inp.thickness / d2]
    starts = np.cumsum([0, *(part[-1] for part in lengths[:-1])])
    path = np.concatenate([start + part for start, part in zip(starts, lengths)])
    return (path, np.full(len(path), r.sigma_centrifugal), np.concatenate(pulls),
            np.concatenate([np.full(len(part), bend) for part, bend in zip(lengths, bends)]))


