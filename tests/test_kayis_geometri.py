"""Kasnağın ve kayışın biçimi, programdan bağımsız: ortak teğet, Pappus, ince çokgen, teğet yaylar, kayış boyunca gerilme."""
import math
import random

import numpy as np
import pytest

from belt_sizing.profile import (
    Arc,
    Line,
    belt_path,
    bore_outline,
    half_section,
    half_space,
    stress_along_belt,
    tangent_points,
    tooth_area,
    tooth_outline,
    tooth_pieces,
)
from belt_sizing.tables import PITCHES, TOOTH_SPACES
from shaft_sizing.hub_bore import keyway_area
from tests.kayis_ornekleri import BODY_CASES, CASES, EXAMPLE_NAMES, belt, case, changed, design, example

SOLVED = [n for n in (*EXAMPLE_NAMES, *CASES, *BODY_CASES) if n != "V7"]
CROSSED = [belt(f"type: flat, power_kw: 3.7, speed_rpm: 750, small_diameter_mm: {d1}, large_diameter_mm: {d2}, center_distance_mm: "
                f"{a}, crossed: true, material: Pamuk, thickness_mm: 3, service_factor: 1")
           for d1, d2, a in ((200, 300, 750), (100, 1000, 560), (100, 100, 300), (63, 71, 5000))]


def length(x, y):
    return float(np.hypot(np.diff(x), np.diff(y)).sum())


def shoelace(x, y):
    return 0.5 * float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1]))


# ------------------------------------------------------------------ kayışın yolu

@pytest.mark.parametrize("data", [*SOLVED, *CROSSED], ids=[*SOLVED, *(f"çapraz-{i}" for i in range(len(CROSSED)))])
def test_belt_path(data):
    data = case(data) if isinstance(data, str) else data
    r, crossed = design(data).result, data["belt_drive"].get("crossed", False)
    x, y = belt_path(r, crossed)
    assert (x[0], y[0]) == (x[-1], y[-1]) and length(x, y) == pytest.approx(r.length, rel=1e-6)
    r1, r2 = (d / 2 for d in r.diameter)
    small, large = np.hypot(x, y), np.hypot(x - r.center_distance, y)
    arc1, arc2 = np.isclose(small, r1, rtol=1e-9), np.isclose(large, r2, rtol=1e-9)
    assert (arc1 | arc2).all() and arc1.sum() >= 2000 and arc2.sum() >= 2000
    # Kollar kasnaklara teğet: gidiş yönü değme noktasındaki yarıçapa dik
    tight_large, tight_small, slack_small, slack_large = map(np.array, tangent_points(r, crossed))
    center = np.array([r.center_distance, 0.0])
    for start, end, hub_start, hub_end in ((tight_large, tight_small, center, 0), (slack_small, slack_large, 0, center)):
        strand = end - start
        assert np.hypot(*strand) == pytest.approx(r.span, rel=1e-9)
        for point, hub in ((start, hub_start), (end, hub_end)):
            assert abs(strand @ (point - hub)) < 1e-9 * r.center_distance ** 2
    # Küçük kasnak saat yönünde döner ve gergin kol ona alttan gelir
    assert tight_small[1] < 0 < slack_small[1] and (x[0], y[0]) == pytest.approx(tight_large)
    turn = np.unwrap(np.arctan2(y[arc1], x[arc1]))
    assert turn[0] - turn[-1] == pytest.approx(r.wrap[0], rel=1e-9)
    arc2[0] = False                                       # yol büyük kasnakta başlar ve aynı noktada biter
    turn = np.unwrap(np.arctan2(y[arc2], x[arc2] - r.center_distance))
    assert turn[-1] - turn[0] == pytest.approx(r.wrap[1] * (1 if crossed else -1), rel=1e-9)


# ------------------------------------------------------------------ eksenel kesit

@pytest.mark.parametrize("name", [n for n in SOLVED if not hasattr(design(case(n)).result, "teeth")])
def test_volume_of_the_half_section(name):
    """Pappus: V = 2π·∫r dA; feder yuvası kesitte yoktur."""
    r = design(case(name)).result
    for i, body in enumerate(r.bodies):
        z, radius = half_section(r, i)
        # ∮ r²/2 dz, doğru parçalarında tam
        volume = 2 * math.pi * abs(sum((a * a + a * b + b * b) / 6 * (z1 - z0) for a, b, z0, z1 in zip(
            radius, radius[1:], z, z[1:])))
        assert (z[0], radius[0]) == (z[-1], radius[-1]) and (z.min(), z.max()) == (-body.total_width / 2, body.total_width / 2)
        if body.volume is None:
            assert radius.min() == 0                      # delik sığmıyor: deliksiz çizilir
            continue
        assert volume == pytest.approx(body.volume + keyway_area(body.bore, body.keyway) * body.total_width, rel=1e-9)
        assert radius.min() == body.bore / 2 and 2 * radius.max() == pytest.approx(body.outer_diameter)


def test_half_section_of_a_timing_pulley():
    r = design(case("K7")).result
    z, radius = half_section(r, 0)
    assert 2 * radius.max() == pytest.approx(75.3936, rel=1e-6) and z.max() == pytest.approx(55.8 / 2)
    assert set(np.round(radius[np.abs(z) < 25], 4)) == set()                     # dişli kısımda köşe yok
    z, radius = half_section(r, 1)
    assert 2 * radius.max() == pytest.approx(144.1593, rel=1e-6) and {19, 38} <= set(radius)


def test_bore_outline():
    r = design(case("K7")).result
    x, y = bore_outline(r.bodies[1])
    assert (x.max(), y.min(), y.max()) == pytest.approx((19, -19, 22.3), abs=5e-3)
    assert np.ptp(x[y > 19 + 1e-9]) == pytest.approx(10)
    assert shoelace(x, y) == pytest.approx(math.pi * 19 ** 2 + keyway_area(38, True), rel=1e-3)
    r = design(case("K5")).result
    assert np.hypot(*bore_outline(r.bodies[0])) == pytest.approx(25)
    assert bore_outline(design(example("duz")).result.bodies[0]) is None and bore_outline(design(case("K4")).result.bodies[0]) is None


# ------------------------------------------------------------------ diş boşluğu

TEETH = (*range(10, 61), 300)


def fine(piece, step=1e-3):
    if isinstance(piece, Line):
        return [piece.start, piece.end]
    count = max(3, math.ceil(abs(piece.end_angle - piece.start_angle) / step))
    return [piece.at(a) for a in np.linspace(piece.start_angle, piece.end_angle, count)]


@pytest.mark.parametrize("pitch", PITCHES)
def test_tooth_area_against_a_fine_polygon(pitch):
    for teeth in TEETH:
        points = np.array([p for piece in tooth_pieces(pitch, teeth) for p in fine(piece)])
        sector = 0.5 * abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:])))
        assert teeth * sector == pytest.approx(tooth_area(pitch, teeth), rel=1e-6), teeth


@pytest.mark.parametrize("pitch", PITCHES)
def test_tooth_space_is_smooth_and_has_the_table_sizes(pitch):
    shape = TOOTH_SPACES[pitch]
    slope = np.array([math.sin(shape.flank_angle), math.cos(shape.flank_angle)])
    for teeth in TEETH:
        radius = (PITCHES[pitch].pitch * teeth / math.pi - shape.pitch_line) / 2
        floor, root, flank, tip, outer = half_space(pitch, teeth)
        pieces = (floor, root, flank, tip, outer)
        for a, b in zip(pieces, pieces[1:]):
            assert a.end == pytest.approx(b.start, abs=1e-9)
        assert floor.start == (0, pytest.approx(radius - shape.depth)) and floor.end[1] == pytest.approx(radius - shape.depth)
        assert 0 < floor.end[0] < shape.bottom_width / 2 and (root.radius, tip.radius) == (shape.root_radius, shape.tip_radius)
        assert root.center == pytest.approx((floor.end[0], floor.end[1] + shape.root_radius))              # dibe teğet
        along = np.subtract(flank.end, flank.start)
        assert along / np.hypot(*along) == pytest.approx(slope, abs=1e-9) and np.hypot(*along) > 0           # yanak dışarı doğru
        for arc, point in ((root, flank.start), (tip, flank.end)):                                           # yanağa teğet
            assert abs(np.dot(np.subtract(point, arc.center), slope)) < 1e-9
        corner = np.array([shape.bottom_width / 2, radius - shape.depth])        # yanağın uzantısı dibi bw/2'de keser
        assert abs(np.cross(np.append(np.subtract(flank.start, corner), 0), np.append(slope, 0))[2]) < 1e-9
        assert math.hypot(*tip.center) == pytest.approx(radius - shape.tip_radius, rel=1e-12)                # içten teğet
        assert np.cross([*tip.center, 0], [*tip.end, 0])[2] == pytest.approx(0, abs=1e-9)
        assert isinstance(outer, Arc) and outer.center == (0, 0) and outer.radius == pytest.approx(radius)
        # komşu boşluğa girmiyor: dişin üstünde dış daireden pay kalıyor
        assert outer.end_angle < outer.start_angle and outer.end_angle == pytest.approx(math.pi / 2 - math.pi / teeth)


@pytest.mark.parametrize("pitch, teeth", [("XL", 10), ("H", 18), ("XXH", 60), ("H", 300)])
def test_whole_outline(pitch, teeth):
    x, y = tooth_outline(pitch, teeth)
    radius = np.hypot(x, y)
    outer = (PITCHES[pitch].pitch * teeth / math.pi - TOOTH_SPACES[pitch].pitch_line) / 2
    assert radius.max() == pytest.approx(outer) and radius.min() >= outer - TOOTH_SPACES[pitch].depth - 1e-9
    assert (x[0], y[0]) == (x[-1], y[-1]) and abs(shoelace(x, y)) == pytest.approx(tooth_area(pitch, teeth), rel=2e-3)
    turns = np.diff(np.unwrap(np.arctan2(y, x)))
    assert (turns <= 1e-9).sum() > 0.7 * len(turns) and np.unwrap(np.arctan2(y, x))[-1] - np.arctan2(y, x)[0] == pytest.approx(
        -2 * math.pi)
    gaps = radius < outer - 0.9 * TOOTH_SPACES[pitch].depth
    assert np.sum(np.diff(gaps[:-1].astype(int)) == 1) + gaps[0] == teeth


# ------------------------------------------------------------------ kayış boyunca gerilme

FLAT = ["duz", "F1", "F2", "F3", "F4", "F5", "F6", "K6"]


@pytest.mark.parametrize("name", FLAT)
def test_stress_along_the_belt(name):
    found = design(case(name))
    inp, r = found.inp, found.result
    path, spin, pull, bend = stress_along_belt(inp, r)
    total = spin + pull + bend
    assert path[0] == 0 and path[-1] == pytest.approx(r.length, rel=1e-9) and (np.diff(path) >= 0).all()
    assert total.max() == pytest.approx(r.sigma_total, rel=1e-12)
    peak = path[np.isclose(total, total.max(), rtol=1e-12)]
    assert r.diameter[1] > r.diameter[0] and peak == pytest.approx([r.span])      # yalnız küçük kasnağın başında
    ends = np.cumsum([r.span, r.diameter[0] * r.wrap[0] / 2, r.span])
    slack = r.sigma_tight / r.tension_ratio
    middle = np.interp((ends[0] + ends[1]) / 2, path, pull)
    assert middle == pytest.approx(math.sqrt(r.sigma_tight * slack), rel=1e-4)    # yarı açıda geometrik ortalama
    assert np.interp([0.5 * r.span, (ends[1] + ends[2]) / 2], path, pull) == pytest.approx([r.sigma_tight, slack])
    assert pull[-1] == pytest.approx(r.sigma_tight) and np.interp(ends[2] + 1e-6, path, pull) == pytest.approx(slack, rel=1e-6)
    # büyük kasnakta çekme yalnız son β1 radyanında artar
    rest = ends[2] + (r.wrap[1] - r.wrap[0]) * r.diameter[1] / 2
    assert np.interp(rest, path, pull) == pytest.approx(slack) and np.interp(
        (rest + path[-1]) / 2, path, pull) == pytest.approx(math.sqrt(r.sigma_tight * slack), rel=1e-4)
    parts = np.interp([0.5 * r.span, (ends[0] + ends[1]) / 2, (ends[1] + ends[2]) / 2, (ends[2] + path[-1]) / 2], path, bend)
    product = inp.material.bending_modulus * inp.thickness
    assert parts == pytest.approx([0, product / r.diameter[0], 0, product / r.diameter[1]]) and spin == pytest.approx(
        r.sigma_centrifugal)


def test_equal_pulleys_have_two_peaks():
    found = design(changed(example("duz"), ratio=1))
    path, *parts = stress_along_belt(found.inp, found.result)
    total = sum(parts)
    assert total.max() == pytest.approx(found.result.sigma_total) and total[-1] == pytest.approx(total.max())


def test_random_outlines_do_not_cross():
    """Rastgele diş sayılarında bir boşluğun parçaları kendi adımının içinde kalır."""
    rng = random.Random(2)
    for _ in range(60):
        pitch, teeth = rng.choice(list(PITCHES)), rng.randint(10, 300)
        points = np.array([p for piece in half_space(pitch, teeth) for p in fine(piece, 0.02)])
        angles = np.arctan2(points[:, 0], points[:, 1])
        assert angles.min() >= -1e-12 and angles.max() <= math.pi / teeth + 1e-12
