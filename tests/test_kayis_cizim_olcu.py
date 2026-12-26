"""Kayış çizimlerinin ölçüleri: düzende dış daire, delik ve a oku; kesitte etken çap, yazıların bağlandığı yarıçaplar ve taralı
alan; yivin köşeleri; gerilme eğrisinin parçaları."""
import math

import numpy as np
import pytest
from matplotlib.colors import to_rgba
from matplotlib.patches import Polygon

from belt_sizing import chart_plotting, plotting
from belt_sizing.profile import drawn_bore, groove_centers, half_section, stress_along_belt
from shaft_sizing.drawing import DPI, PITCH_LINE
from shaft_sizing.plotting import TEXT
from tests.kayis_ornekleri import EXAMPLE_NAMES
from tests.test_kayis_cizim import figures, solved

TOL = 1e-9
LAYOUTS = ["v", "duz", "K1", "K10", "govdeli", "F2", "K11", "oran 10 düz"]


def polygons(fig):
    return [p for p in fig.axes[0].patches if isinstance(p, Polygon)]


def dashed(fig):
    """Etken çapın çizgi türüyle çizilenler: (noktalar)"""
    sample, = plotting.Labels(fig.axes[0]).ax.plot([], [], ls=PITCH_LINE)
    style = sample._unscaled_dash_pattern
    sample.remove()
    return [line.get_xydata() for line in fig.axes[0].lines if line._unscaled_dash_pattern == style and len(line.get_xdata()) > 1]


def area(points):
    x, y = points.T
    return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def is_full_circle(points, center, radius):
    """Noktalar çemberin üzerinde, kapalı ve bütün çevreyi sık aralıklarla dolanıyor."""
    away = points - center
    angles = np.unwrap(np.arctan2(away[:, 1], away[:, 0]))
    return (np.hypot(*away.T) == pytest.approx(radius) and points[0] == pytest.approx(points[-1])
            and abs(angles[-1] - angles[0]) == pytest.approx(2 * math.pi) and np.abs(np.diff(angles)).max() < 0.1)


# ------------------------------------------------------------------ düzen

@pytest.mark.parametrize("name", LAYOUTS)
def test_layout_circles_and_distance(name):
    _, inp, r = solved(name)
    fig = plotting.build_layout_figure(inp, r)
    centers = sorted(tuple(line.get_xydata()[0]) for line in fig.axes[0].lines if line.get_marker() == "+")
    scale = (centers[1][0] - centers[0][0]) / r.center_distance
    for i, (center, body) in enumerate(zip(centers, r.bodies)):
        near = [p for p in polygons(fig) if p.get_edgecolor() == to_rgba(plotting.EDGES[i])]
        rim, = [p.get_xy() for p in near if p.get_facecolor() == to_rgba(plotting.FACES[i])]
        assert is_full_circle(rim, center, body.outer_diameter / 2 * scale)
        holes = [p.get_xy() for p in near if p.get_facecolor() == to_rgba("white")]
        assert len(holes) == (drawn_bore(body) > 0)
        if holes and not body.keyway:
            assert is_full_circle(holes[0], center, body.bore / 2 * scale)
    # a oku iki merkezin tam arasında
    both = [(np.array(t.xyann), np.array(t.xy)) for t in fig.axes[0].texts
            if getattr(t, "arrow_patch", None) is not None and t.arrowprops["arrowstyle"] == "<|-|>"]
    (start, end), = both
    assert start[1] == end[1] < centers[0][1] and sorted((start[0], end[0])) == pytest.approx([c[0] for c in centers])


def test_some_holes_are_plain_circles():
    """Yukarıdaki delik denetimi boşa çalışmasın."""
    bodies = [b for name in LAYOUTS for b in solved(name)[2].bodies]
    assert any(drawn_bore(b) and not b.keyway for b in bodies)


# ------------------------------------------------------------------ kesit

@pytest.mark.parametrize("name", ["v", "duz", "disli_kayis", "K1", "K5", "K7", "K10", "K4", "K8", "govdeli"])
def test_section_measures(name):
    _, inp, r = solved(name)
    fig = plotting.build_sections_figure(inp, r)
    axis = 0.68 + plotting.SECTION_HEIGHT / 2
    dots = [line.get_xydata()[0] for line in fig.axes[0].lines if line.get_marker() == "o"]
    hatched = [p.get_xy() for p in polygons(fig) if p.get_hatch()]
    for i, body in enumerate(r.bodies):
        center = plotting.WIDTH * (0.25 + 0.5 * i)
        shapes = [s for s in hatched if abs(s[:, 0].mean() - center) < 2]
        scale = np.ptp(np.concatenate(shapes)[:, 1]) / (2 * plotting.outermost_radius(body))
        # Taralı alan: yarım kesitin iki katı; deliksiz kasnakta da
        assert sum(map(area, shapes)) == pytest.approx(2 * area(np.column_stack(half_section(r, i))) * scale ** 2)
        # Etken çap çizgileri ve eksen
        levels = sorted(p[0, 1] for p in dashed(fig) if abs(p[:, 0].mean() - center) < TOL and p[0, 1] == p[-1, 1])
        assert levels == pytest.approx([axis - r.diameter[i] / 2 * scale, axis, axis + r.diameter[i] / 2 * scale])
        # Yazılar kendi yarıçaplarına bağlanır
        wanted = {"d =": r.diameter[i], "da =": body.outer_diameter, "de =": body.flange_diameter, "delik =": drawn_bore(body),
                  "Dh =": body.hub_diameter, "Di =": body.rim_inner}
        found = 0
        for line in fig.axes[0].lines:
            points = line.get_xydata()
            if len(points) != 4 or not any(np.allclose(points[0], dot) for dot in dots) or abs(points[0][0] - center) > 2:
                continue
            side = 1 if points[-1][0] > points[0][0] else -1
            words, = [t.get_text() for t in fig.axes[0].texts if np.allclose(t.get_position(), points[-1] + (side * 0.04, 0))]
            key = words[:words.index("=") + 1]
            if key != "S =":
                assert points[0][1] - axis == pytest.approx(wanted[key] / 2 * scale), words
                found += 1
        assert found == 1 + (inp.type != "flat") + bool(body.flange_diameter) + bool(drawn_bore(body)) + 2 * (body.web is not None)


@pytest.mark.parametrize("name", ["K1", "K5", "K7", "kesit: geniş V", "kesit: XXH"])
def test_section_text_places(name):
    _, inp, r = solved(name)
    fig = plotting.build_sections_figure(inp, r)
    axis = 0.68 + plotting.SECTION_HEIGHT / 2
    webs = [t.get_position()[1] for t in fig.axes[0].texts if t.get_text().startswith("S =")]
    assert len(webs) == sum(b.web is not None for b in r.bodies) and all(y <= axis - 0.2 + TOL for y in webs)
    arrows = [t.xy[1] for t in fig.axes[0].texts if getattr(t, "arrow_patch", None) is not None]
    for text in (t for t in fig.axes[0].texts if t.get_text().startswith("Bt =")):
        assert min(abs(y - text.get_position()[1] - 0.11) for y in arrows) < TOL and text.get_va() == "top"


# ------------------------------------------------------------------ yiv

@pytest.mark.parametrize("name", ["v", "K11", "V9", "govdeli"])
def test_groove_corners(name):
    _, inp, r = solved(name)
    fig = plotting.build_groove_figure(inp, r)
    profile, groove = plotting.PROFILES[r.size], plotting.GROOVES[r.size]
    scale, marks = 3.1 / (2.12 * profile.spacing), [0.0, profile.spacing] if r.belts > 1 else [0.0]
    assert len(groove_centers(r)) == r.belts
    for i, d in enumerate(r.diameter):
        contour, = [line.get_xydata() for line in fig.axes[0].lines if line.get_color() == plotting.EDGES[i] and line.get_linewidth() == 1.8]
        face, = [p.get_xy() for p in polygons(fig) if p.get_facecolor() == to_rgba(plotting.FACES[i])]
        surface, middle = contour[0][1], plotting.WIDTH / 2 * i + 1.2 + 0.6 * profile.spacing * scale
        slope = 2 * math.tan(r.bodies[i].groove_angle / 2)
        top, bottom = groove.width + slope * profile.groove, groove.width + slope * (profile.groove - groove.depth)
        assert contour[0][1] == contour[-1][1]
        corners = [(z + side, depth) for z in marks
                   for side, depth in ((-top / 2, 0), (-bottom / 2, groove.depth), (bottom / 2, groove.depth), (top / 2, 0))]
        for points in (contour[1:-1], face[1:1 + len(corners)]):
            assert np.column_stack([(points[:, 0] - middle) / scale, (surface - points[:, 1]) / scale]) == pytest.approx(
                np.array(corners), abs=1e-9)
        assert r.diameter[i] == d


# ------------------------------------------------------------------ gerilme, güç ve hız

@pytest.mark.parametrize("name", ["duz", "F1", "F2", "F5"])
def test_stress_parts_start_where_the_last_ended(name):
    _, inp, r = solved(name)
    path, _, pull, bend = stress_along_belt(inp, r)
    (d1, d2), (wrap1, wrap2) = r.diameter, r.wrap
    ends = np.cumsum([r.span, wrap1 * d1 / 2, r.span, wrap2 * d2 / 2])
    assert path[0] == 0 and path[-1] == pytest.approx(ends[-1]) == pytest.approx(r.length)
    joints = np.flatnonzero(np.diff(path) == 0)                       # sınırda yol iki kez geçer
    assert path[joints] == pytest.approx(ends[:-1]) and (np.diff(path) >= 0).all()
    assert bend[joints] == pytest.approx([0, bend[joints[1]], 0]) and bend[joints + 1] == pytest.approx([bend[joints[1]], 0, bend[-1]])
    assert pull[joints] == pytest.approx(pull[joints + 1])


@pytest.mark.parametrize("name", ["duz", "F2", "F3", "hız: çapraz", "hız: çizgilerin arası"])
def test_design_point_name_is_near(name):
    _, inp, r = solved(name)
    fig = chart_plotting.build_speed_figure(inp, r)
    text, = [t for t in fig.axes[0].texts if t.get_text() == "tasarım"]
    fig.draw_without_rendering()
    box, point = text.get_window_extent(), fig.axes[0].transData.transform((r.speed, r.design_power))
    away = np.maximum(0, np.maximum((box.x0, box.y0) - point, point - (box.x1, box.y1)))
    assert np.hypot(*away) / fig.dpi <= 0.4 + 1e-6 and text.get_color() == TEXT


@pytest.mark.parametrize("name", [*EXAMPLE_NAMES, "V7"])
def test_figures_have_the_saved_resolution(name):
    assert {fig.dpi for _, fig in figures(name)} == {DPI} == {150}
