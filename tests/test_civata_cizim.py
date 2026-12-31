"""Cıvata çizimleri: dosyalar, yazıların birbirine ve çizgilere binmemesi, okların yönü ve boyu, üçgen, emniyet çubukları."""
import math
import random
from dataclasses import replace

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_rgba
from matplotlib.patches import Polygon

from bolt_sizing import chart_plotting as charts
from bolt_sizing import design_joint, parse_bolt_input, plotting
from bolt_sizing.loads import joint_loads
from bolt_sizing.pipeline import FILES, create_plots
from bolt_sizing.report import hardest
from bolt_sizing.tables import COARSE, HEADS, THREADS
from tests.civata_ornekleri import NAMES, joint_design, joint_input
from tests.test_kayis_cizim import all_texts, arrows, lines_of, texts_of

DRAWN = {"kapak": ["kesit", "ucgen", "emniyet"], "uzar": ["kesit", "ucgen", "emniyet"], "contali": ["kesit", "ucgen", "emniyet"],
         "konsol": ["grup", "kesit", "ucgen", "emniyet"], "sac": ["emniyet"], "G1": ["grup", "ucgen", "emniyet"], "S1": []}
TITLES = {"grup": "Cıvata grubu", "kesit": "Bağlantı kesiti", "ucgen": "Ön gerilme üçgeni", "emniyet": "Emniyetler"}


def figures(design):
    """(ad, şekil): bu tasarımın bütün çizimleri."""
    inp, r = design.inp, design.result
    if inp.group is not None:
        yield "grup", plotting.build_group_figure(inp, joint_loads(inp)[0])
    if r is None:
        return
    if inp.grip is not None:
        yield "kesit", plotting.build_section_figure(inp, r)
    if r.axial_max.value > 0:
        yield "ucgen", charts.build_triangle_figure(inp, r)
    yield "emniyet", charts.build_safety_figure(inp, r)


def check_figure(title, fig):
    """Hiçbir yazı bir başkasına ya da bir çizgiye değmez, yaprağın dışına taşmaz; sayılarda ondalık nokta yoktur. Dairesinin
    içindeki cıvata numarasının altından geçen ok ve çizgi sayılmaz: daire onları örter."""
    texts, (width, height) = texts_of(fig), fig.canvas.get_width_height()
    curves, hidden = [], [ax.transData.transform([t.xy, t.xyann]) for ax in fig.axes for t in ax.texts
                          if getattr(t, "arrow_patch", None) is not None and t.get_zorder() < 5]
    hidden += [ax.transData.transform(line.get_xydata()) for ax in fig.axes for line in ax.lines if line.get_zorder() < 5]
    for curve in lines_of(fig):
        curves.append((curve, any(curve.vertices.shape == h.shape and np.allclose(curve.vertices, h) for h in hidden)))
    for k, (text, box) in enumerate(texts):
        words = text.get_text()
        assert "." not in words.replace("kalite 8.8", "").replace("kalite 10.9", "").replace("kalite 12.9", "").replace(
            "kalite 5.8", "").replace("kalite 5.6", "").replace(". cıvata", ""), (title, words)
        assert box.x0 >= 0 and box.y0 >= 0 and box.x1 <= width and box.y1 <= height, (title, words)
        for other, other_box in texts[k + 1:]:
            assert not box.overlaps(other_box), (title, words, other.get_text())
        for curve, below in curves:
            if below and title == "grup" and words.isdigit():
                continue
            assert not curve.intersects_bbox(box, filled=False), (title, words, curve.vertices[:3])
    plt.close(fig)


@pytest.mark.parametrize("name", NAMES)
def test_texts_are_clear(name):
    for title, fig in figures(joint_design(name)):
        check_figure(title, fig)


def random_joint(rng):
    size = rng.choice(list(THREADS))
    d = THREADS[size].d
    joint = {"size": size, "grade": rng.choice(["8.8", "10.9", "5.8"]), "fatigue_limit_mpa": 50, "load_ratio": rng.choice([1, 0, 0.3, -1]),
             "load_plane_factor": rng.choice([1, 0.5, 0.2])}
    thickness = [d * rng.uniform(0.3, 15) / 10 * rng.uniform(0.2, 1.8) for _ in range(rng.randint(1, 10))]
    total = d * rng.uniform(0.3, 15)
    joint["grip"] = {"layers": [round(t * total / sum(thickness), 3) + 0.001 for t in thickness]}
    if rng.random() < 0.5:
        joint["grip"]["outer_diameter_mm"] = round(d * rng.uniform(1.3, 6), 1)
    if rng.random() < 0.4:
        joint["grip"]["gasket"] = {"thickness_mm": round(d * rng.uniform(0.05, 0.4), 2), "modulus_mpa": 2000, "area_mm2": 20 * d * d}
    if rng.random() < 0.4:
        joint["tapped"] = {"depth_mm": round(d * rng.uniform(0.1, 2.5), 1), "material": rng.choice(["Çelik 360", "GG25"])}
    force = rng.uniform(0.5, 60) * d * d
    if rng.random() < 0.5:
        span = d * rng.uniform(3, 60)
        places = [[round(rng.uniform(-span, span), 1), round(rng.uniform(-span, span), 1)] for _ in range(rng.choice([3, 4, 6, 9]))]
        joint["group"] = {"positions_mm": places, "force_n": [round(force * rng.uniform(-1, 1), 1) for _ in range(3)],
                          "point_mm": [round(span * rng.uniform(-2, 2), 1) for _ in range(3)]}
    else:
        joint["axial_n"] = round(force, 1)
    joint["preload"] = {"force_n": round(force * rng.uniform(0.2, 5), 1)}
    if rng.random() < 0.4:
        joint["settling"] = {"um": round(rng.uniform(1, 12), 1)}
    return joint


@pytest.mark.parametrize("seed", range(25))
def test_texts_are_clear_in_random_designs(seed):
    design = design_joint(parse_bolt_input({"bolted_joint": random_joint(random.Random(seed))}))
    for title, fig in figures(design):
        check_figure(title, fig)


# ------------------------------------------------------------------ dosyalar

def test_files(tmp_path):
    out, open_before = tmp_path / "ğş", plt.get_fignums()
    for name, wanted in [*DRAWN.items(), *DRAWN.items()][:8] + [("konsol", DRAWN["konsol"]), ("S1", [])]:
        images = create_plots(joint_design(name), out, "ad")            # aynı ada başka bir tasarım: eskisinin çizimleri kalmaz
        assert [(title, p.name) for title, p in images] == [(TITLES[n], f"ad_{n}.png") for n in wanted], name
        assert sorted(p.name for p in out.glob("ad_*")) == sorted(f"ad_{n}.png" for n in wanted), name
        assert all(p.read_bytes()[:4] == b"\x89PNG" for _, p in images) and set(wanted) <= set(FILES)
        (out / "başka_grup.png").write_bytes(b"x")
    assert (out / "başka_grup.png").exists() and plt.get_fignums() == open_before


def test_group_without_a_bolt_is_drawn(tmp_path):
    """Seçim yapılamasa da grup çizilir."""
    design = design_joint(parse_bolt_input({"bolted_joint": {
        "group": {"positions_mm": [[0, 0], [50, 0], [0, 50]], "force_n": [0, 0, 9e6], "point_mm": [20, 20, 0]}, "stiffness_ratio": 4}}))
    assert design.result is None
    assert [p.name for _, p in create_plots(design, tmp_path, "ad")] == ["ad_grup.png"]


# ------------------------------------------------------------------ grup

def bolt_circles(fig):
    """Daireler (merkez, kenar rengi), cıvata sırasıyla: içinde numarası olanlar."""
    numbers = {t.get_text(): np.array(t.get_position()) for t in fig.axes[0].texts if t.get_text().isdigit()}
    shapes = [p for p in fig.axes[0].patches if isinstance(p, Polygon)]
    found = []
    for i in range(1, len(numbers) + 1):
        (shape,) = [p for p in shapes if np.allclose((p.get_xy()[:-1].min(axis=0) + p.get_xy()[:-1].max(axis=0)) / 2, numbers[str(i)],
                                                     atol=2e-3)]
        found.append((numbers[str(i)], shape.get_edgecolor(), np.ptp(shape.get_xy()[:, 0]) / 2))
    return found


def ring(fig, circles):
    """En çok zorlanan cıvatanın halkası: numaralı dairelerden birinin çevresindeki daha büyük daire."""
    rings = [line.get_xydata() for line in fig.axes[0].lines if len(line.get_xdata()) == 73]
    return [i for i, (at, _, radius) in enumerate(circles) for points in rings
            if np.allclose(np.hypot(*(points - at).T), radius + plotting.RING, atol=1e-6)]


@pytest.mark.parametrize("name", ["konsol", "G1", "G2", "G3", "bastıran grup", "uzak nokta", "20 cıvata", "60 cıvata"])
def test_group_drawing(name):
    inp = joint_input(name)
    loads = joint_loads(inp)[0]
    fig = plotting.build_group_figure(inp, loads)
    circles, places = bolt_circles(fig), np.array(inp.group.positions, float)
    assert len(circles) == inp.count
    at = np.array([c[0] for c in circles])
    far = max(range(len(at)), key=lambda i: math.hypot(*(places[i] - places[0])))
    scale = math.hypot(*(at[far] - at[0])) / math.hypot(*(places[far] - places[0]))
    assert at - at[0] == pytest.approx(scale * (places - places[0]), abs=1e-9)              # ölçekli, x sağa, y yukarı
    for (_, edge, _), b in zip(circles, loads):
        color = plotting.PULL[1] if b.axial > 0 else plotting.PUSH[1] if b.axial < 0 else plotting.NEUTRAL[1]
        assert edge == to_rgba(color)
    worst = hardest(inp, loads)
    assert ring(fig, circles) == [worst]
    # Q okları: yönü kuvvetin yönü, boyu Q ile orantılı
    size = [t.arrow_patch.get_edgecolor() == to_rgba(plotting.SHEAR_COLOR) for t in fig.axes[0].texts
            if getattr(t, "arrow_patch", None) is not None]
    shear = [(a, b) for a, b, color in arrows(fig) if color == to_rgba(plotting.SHEAR_COLOR) and a[0] < plotting.FIELD]
    moving = [i for i, b in enumerate(loads) if b.shear > 0]
    assert len(shear) == len(moving) and sum(size) == len(shear) + bool(moving)
    longest = max(b.shear for b in loads)
    for i, (start, end) in zip(moving, shear):
        b = loads[i]
        assert (end - start) / np.hypot(*(end - start)) == pytest.approx(np.array([b.shear_x, b.shear_y]) / b.shear, abs=1e-6)
        assert np.hypot(*(end - start)) / b.shear == pytest.approx(max(np.hypot(*(e - s)) for s, e in shear) / longest)
        assert np.hypot(*(start - at[i])) == pytest.approx(circles[i][2] + plotting.RING)
    # Kuvvet oku × işaretinden çıkar
    force = [(a, b) for a, b, color in arrows(fig) if color == to_rgba(plotting.FORCE_COLOR) and a[0] < plotting.FIELD]
    fx, fy, _ = inp.group.force
    assert len(force) == bool(fx or fy)
    marks = {marker: [line.get_xydata()[0] for line in fig.axes[0].lines if line.get_marker() == marker and
                      line.get_xydata()[0][0] < plotting.FIELD] for marker in "+x"}
    (center,), (point,) = marks["+"], marks["x"]
    assert center - at[0] == pytest.approx(scale * (places.mean(axis=0) - places[0]), abs=1e-9)
    offset = np.array(inp.group.point[:2]) - places.mean(axis=0)
    if name in ("uzak nokta", "20 cıvata"):              # noktayı da sığdırmak grubu küçültürdü: kenara konur, uzaklığı yazılır
        assert np.cross([*(point - center), 0], [*offset, 0])[2] == pytest.approx(0, abs=1e-6) and np.dot(point - center, offset) > 0
        assert f"merkezinden {'1966' if name == 'uzak nokta' else '247'} mm uzakta" in all_texts(fig)
    else:
        assert point - center == pytest.approx(scale * offset, abs=1e-9) and "uzakta" not in all_texts(fig)
    for start, end in force:
        assert start == pytest.approx(point) and (end - start) / np.hypot(*(end - start)) == pytest.approx(
            np.array([fx, fy]) / math.hypot(fx, fy), abs=1e-6)
    # Fiş değerleri, işaretiyle
    values = [t.get_text() for t in fig.axes[0].texts if t.get_text()[:1] in "+−" and t.get_text().endswith(" N")]
    if not inp.has_axial:
        assert not values
    elif inp.count > 20:
        assert values == [plotting.axial_text(loads[worst].axial)]
    else:
        assert sorted(values) == sorted(plotting.axial_text(b.axial) for b in loads)
    plt.close(fig)


def test_numbers_stay_readable_when_bolts_are_close():
    """Dairesine sığmayan numara yanına yazılır; hepsi en az 5 punto."""
    for name, count in (("iki yakın çift", 4), ("60 cıvata", 60), ("20 cıvata", 20)):
        inp = joint_input(name)
        fig = plotting.build_group_figure(inp, joint_loads(inp)[0])
        numbers = [t for t in fig.axes[0].texts if t.get_text().isdigit()]
        assert sorted(int(t.get_text()) for t in numbers) == list(range(1, count + 1))
        assert min(t.get_fontsize() for t in numbers) >= 5
        plt.close(fig)


def test_axial_text():
    assert [plotting.axial_text(v) for v in (7812.5, -6812.5, 0, 0.01, -0.01)] == ["+7812,5 N", "−6812,5 N", "0,0 N", "0,0 N", "0,0 N"]


# ------------------------------------------------------------------ kesit

def test_head_table():
    d = (3, 4, 5, 6, 8, 10, 12, 14, 16, 20, 24, 30, 36, 42, 48)
    k = (2, 2.8, 3.5, 4, 5.3, 6.4, 7.5, 8.8, 10, 12.5, 15, 18.7, 22.5, 26, 30)
    s = (5.5, 7, 8, 10, 13, 16, 18, 21, 24, 30, 36, 46, 55, 65, 75)
    assert HEADS == dict(zip(d, zip(k, s))) and tuple(COARSE) == d
    assert THREADS["M12x1.25"].head_height == 7.5 and THREADS["M12"].corners == pytest.approx(18 / math.cos(math.pi / 6))


class Drawn:
    """Kesitteki şekiller, mm olarak: x eksenden, y parçaların üst yüzünden aşağı."""

    def __init__(self, name):
        self.inp, self.r = joint_input(name), joint_design(name).result
        self.fig = plotting.build_section_figure(self.inp, self.r)
        s = plotting._Section(self.inp, self.r)
        self.polygons = [(p, (p.get_xy() - (s.cx, s.top)) / s.scale * (1, -1)) for p in self.fig.axes[0].patches if isinstance(p, Polygon)]
        self.steel = [self.box(xy) for p, xy in self.polygons if p.get_facecolor() == to_rgba(plotting.STEEL)]

    @staticmethod
    def box(xy):
        """(sol, sağ, üst, alt)"""
        return (*np.round((xy[:, 0].min(), xy[:, 0].max()), 6), *np.round((xy[:, 1].min(), xy[:, 1].max()), 6))

    def layers(self):
        """Sağdaki kesik yüzeyler: (yüz rengi, sol, sağ, üst, alt), yukarıdan aşağı."""
        return [(p.get_facecolor(), *self.box(xy)) for p, xy in self.polygons if p.get_hatch() and xy[:, 0].min() > 0]


@pytest.mark.parametrize("name", ["konsol", "kapak", "uzar", "10 parça", "B1", "B8", "M48, lk 15", "contali", "B7", "B6", "dar parça"])
def test_section_parts(name):
    drawn = Drawn(name)
    inp, r, t = drawn.inp, drawn.r, drawn.r.thread
    lk = r.stiffness.grip_length
    grip, hole = inp.grip, inp.grip.hole or t.hole
    width = grip.outer_diameter or (grip.bearing_diameter or t.head) + lk
    wanted = [layer.thickness for layer in grip.layers] + ([grip.gasket.thickness] if grip.gasket else [])
    layers, depth = drawn.layers(), 0.0
    for k, thickness in enumerate(wanted):                               # yazıldığı sırayla yukarıdan aşağı, conta en altta
        color, left, right, top, bottom = layers[k]
        assert (left, right, top, bottom) == pytest.approx((hole / 2, width / 2, depth, depth + thickness), abs=1e-4)
        assert (color == to_rgba(plotting.GASKET_FACE)) == (grip.gasket is not None and k == len(wanted) - 1)
        depth += thickness
    texts = [text for text in all_texts(drawn.fig).split("\n")]
    assert len(layers) == len(wanted) + (inp.tapped is not None)
    head = (-t.corners / 2, t.corners / 2, -t.head_height, 0)
    nut = (-t.corners / 2, t.corners / 2, lk, lk + t.nut)
    assert any(box == pytest.approx(head, abs=1e-4) for box in drawn.steel)
    assert any(box == pytest.approx(nut, abs=1e-4) for box in drawn.steel) == (inp.tapped is None)
    if inp.tapped is not None:
        color, left, right, top, bottom = layers[-1]
        assert color == to_rgba(plotting.BODY_FACE) and top == pytest.approx(lk, abs=1e-4) and left == pytest.approx(t.d / 2, abs=1e-4)
        assert bottom > lk + inp.tapped.depth and "vidalama derinliği" in texts
    # Geniş parçanın kenarları kesik çizgili
    edges = [line for line in drawn.fig.axes[0].lines if len(line.get_xdata()) == 2 and line.get_linewidth() == 1.1 and
             np.ptp(line.get_xdata()) == 0 and line.is_dashed()]
    assert len(edges) == 2 * (len(wanted) if grip.outer_diameter is None else 0) + 2 * (inp.tapped is not None)
    assert any(text.startswith("DA = ") for text in texts) == (grip.outer_diameter is not None)
    plt.close(drawn.fig)


@pytest.mark.parametrize("name, pieces", [
    ("konsol", [(10, 0, 24), (None, 24, 50)]),
    ("contali", [(16, 0, 12), (None, 12, 50)]),
    ("B9", [(None, 0, 80)]),
    ("uzar", [(9, 0, 52), (None, 52, 70), (None, 70, 70 + 10.8 + 3.5)]),
    ("boyu tutmayan şaft", [(9, 0, 10), (None, 10, 22), (None, 22, 40 + 10.8 + 3.5)]),
    ("uzun şaft, gövde", [(9, 0, 30), (12, 30, 35), (None, 35, 40), (None, 40, 58)]),
    ("kısa cıvata", [(10, 0, 4), (None, 4, 30)]),
])
def test_section_bolt(name, pieces):
    drawn = Drawn(name)
    t = drawn.r.thread
    assert plotting.bolt_pieces(drawn.inp, drawn.r) == [(d, pytest.approx(a), pytest.approx(b)) for d, a, b in pieces]
    for diameter, start, end in pieces:
        half = (t.d if diameter is None else diameter) / 2
        assert any(box == pytest.approx((-half, half, start, end), abs=1e-4) for box in drawn.steel), (diameter, start, end)
    plt.close(drawn.fig)


def test_section_texts():
    def texts(name):
        fig = plotting.build_section_figure(joint_input(name), joint_design(name).result)
        plt.close(fig)
        return all_texts(fig).split("\n")
    konsol = texts("konsol")
    assert {"lk = 36 mm", "l = 50 mm", "16 mm", "20 mm", "dh = 11 mm", "cıvata M10, l = 50 mm, somunlu"} <= set(konsol)
    assert not any("DA = " in t or "vidalama" in t for t in konsol)
    contali = texts("contali")
    assert {"lk = 26 mm", "l = 50 mm", "24 mm", "conta 2 mm", "vidalama derinliği", "24 mm (GG25)", "dh = 17,5 mm"} <= set(contali)
    uzar = texts("uzar")
    assert {"lk = 70 mm", "DA = 36 mm", "cıvata M12, somunlu"} <= set(uzar) and not any(t.startswith("l = ") for t in uzar)
    assert "dh = 10,5 mm" in texts("B8")


# ------------------------------------------------------------------ üçgen

# Fön, Fön/Cz', Fön/CD', sonra en büyük ve en küçük yükte x, B, Fkal; uzamalar µm (B4 ve B5'te ölçeksiz)
TRIANGLES = {
    "kapak": (15339.81, 46.987, 7.2762, (49.507, 16162.58, 10026.66), (46.987, 15339.81, 15339.81)),
    "konsol": (23535.89, 59.965, 10.367, (62.899, 24687.5, 16875), None),
    "uzar": (35263.93, 176.9, 26.964, (186.19, 37115.64, 23115.64), (176.9, 35263.93, 35263.93)),
    "contali": (60159.72, 44.927, 69.036, (49.191, 65869, 56444.22), (44.927, 60159.72, 60159.72)),
    "B2": (7000, 15.075, 4.4238, (25.843, 12000, 0), (15.075, 7000, 7000)),
    "B4": (11713.85, 12885, 1171.4, (13435, 12213.85, 6213.85), None),
    "B5": (80000, 80000, 53333, (104000, 104000, 44000), (56000, 56000, 116000)),
    "B7": (70000, 59.295, 32.92, (65.342, 77139.84, 57139.84), None),
}


@pytest.mark.parametrize("name", TRIANGLES)
def test_triangle_values(name):
    preload, stretch, compression, high, low = TRIANGLES[name]
    inp, r = joint_input(name), joint_design(name).result
    t = charts.preload_triangle(inp, r)
    unit = 1e3 if t.scaled else 1
    assert t.scaled == (inp.grip is not None)
    assert (t.preload, t.stretch * unit, t.compression * unit) == pytest.approx((preload, stretch, compression), rel=1e-4)
    assert (t.high.stretch * unit, t.high.bolt, t.high.clamp) == pytest.approx(high, rel=1e-4)
    assert (t.low and (t.low.stretch * unit, t.low.bolt, t.low.clamp)) == (low and pytest.approx(low, rel=1e-4))
    # Çizilenler bu değerler
    fig = charts.build_triangle_figure(inp, r)
    ax = fig.axes[0]
    drawn = [line.get_xydata() for line in ax.lines if line.get_linewidth() == 2.2]
    bolt, parts = drawn
    end = stretch + compression
    assert bolt[0] == pytest.approx([0, 0]) and bolt[1] == pytest.approx([max(high[0], stretch), max(high[1], preload) / 1e3], rel=1e-4)
    assert parts[1] == pytest.approx([end, 0], rel=1e-4)
    slope = (parts[1] - parts[0]) / compression
    assert -slope[1] / slope[0] == pytest.approx(preload / 1e3 / compression, rel=1e-3)
    points = {tuple(np.round(line.get_xydata()[0], 6)) for line in ax.lines if line.get_marker() == "o"}
    wanted = [(stretch, preload), *((x, y) for state in (high, low) if state for x, y in ((state[0], state[1]), (state[0], state[2])))]
    for x, y in wanted:
        assert any(p == pytest.approx((x, y / 1e3), rel=1e-4, abs=1e-9) for p in points), (x, y)
    band = [p for p in ax.patches if isinstance(p, Polygon) and p.get_hatch()]
    assert len(band) == (low is not None)
    if low:
        assert (band[0].get_xy()[:, 1].min(), band[0].get_xy()[:, 1].max()) == pytest.approx((low[1] / 1e3, high[1] / 1e3), rel=1e-4)
    # Yük oku Fkal ile B arasında
    loads = [(a, b) for a, b, color in arrows(fig) if color == to_rgba(charts.LOAD_COLOR)]
    assert loads[0] == (pytest.approx([high[0], high[2] / 1e3], rel=1e-4, abs=1e-9), pytest.approx([high[0], high[1] / 1e3], rel=1e-4))
    assert len(loads) == 1 + bool(low and inp.load_ratio)
    assert ax.get_xlabel() == ("uzama [µm]" if t.scaled else "uzama (ölçeksiz)") and ax.get_ylabel() == "Kuvvet [kN]"
    fig.canvas.draw()
    assert any(label.get_text() for label in ax.get_xticklabels()) == t.scaled
    text = all_texts(fig)
    assert ("parçalar ayrılıyor" in text) == (high[2] == 0)
    assert ("FM = " in text) == ("Fo = " in text) == bool(r.settling_loss)
    if r.settling_loss:
        dashed = [line.get_xydata() for line in ax.lines if line.is_dashed() and line.get_linewidth() == 1.3]
        assert len(dashed) == 1 and dashed[0][:, 1] == pytest.approx([r.mounting / 1e3] * 2)
    plt.close(fig)


@pytest.mark.parametrize("name", ["kapak", "B4", "B5", "B7", "contali", "n = 0", "n = 0,3", "G1", "sert parça", "yumuşak parça"])
def test_triangle_matches_the_load_share(name):
    """Cz'/(Cz' + CD') = Φe; işletme noktaları iki doğrunun üzerindedir."""
    inp, r = joint_input(name), joint_design(name).result
    t = charts.preload_triangle(inp, r)
    assert t.bolt / (t.bolt + t.parts) == pytest.approx(r.phi_e, abs=1e-12)
    for point in (t.high, t.low) if t.low else (t.high,):
        assert point.bolt == pytest.approx(t.bolt * point.stretch)
        if not point.separated and not math.isinf(t.parts):
            assert point.clamp == pytest.approx(t.preload - t.parts * (point.stretch - t.stretch))
        if not point.separated:
            assert point.bolt - point.clamp == pytest.approx(point.load)
    if name == "n = 0":
        assert t.compression == 0
        fig = charts.build_triangle_figure(inp, r)
        parts = [line.get_xydata() for line in fig.axes[0].lines if line.get_linewidth() == 2.2][1]
        assert not t.swings and "taralı" not in all_texts(fig) and not any(p.get_hatch() for p in fig.axes[0].patches)
        assert parts[0][0] == parts[1][0] == pytest.approx(t.stretch * 1e3) and parts[0][1] == pytest.approx(t.preload / 1e3)
        plt.close(fig)


def test_triangle_is_drawn_for_the_bolt_with_the_largest_load():
    for name in ("konsol", "G1", "G2", "bastıran grup"):
        inp, r = joint_input(name), joint_design(name).result
        t = charts.preload_triangle(inp, r)
        assert t.high.load == pytest.approx(r.axial_max.value) and t.index == r.axial_max.index == hardest(inp, r.loads)
    assert charts.preload_triangle(joint_input("G2"), joint_design("G2").result).index == 2
    assert charts.preload_triangle(joint_input("bastıran grup"), joint_design("bastıran grup").result).high.level == -1


# ------------------------------------------------------------------ emniyetler

RATIOS = {
    "kapak": {"akma": 1.3706, "yorulma": 4.699},
    "sac": {"akma": 1.1217, "kayma": 1},
    "konsol": {"akma": 1.0716, "kayma": 1},
    "uzar": {"akma": 1.0759, "yorulma": 2.7485},
    "contali": {"akma": 1.1445, "yorulma": 1.8294, "kalan ön gerilme": 11.289, "vidalama derinliği": 1.5},
    "B2": {"akma": 2.5306, "yorulma": 0.77325, "kalan ön gerilme": 0},
    "B6": {"akma": 2.873, "vidalama derinliği": 0.93537},
    "B7": {"akma": 0.82897, "kayma": 1.9047, "diş basıncı": 0.95537},
    "B8": {"akma": 1.3264, "diş basıncı": 0.78135, "cıvata boyu": 0.99174},
}


@pytest.mark.parametrize("name", RATIOS)
def test_safety_ratios(name):
    inp, r = joint_input(name), joint_design(name).result
    bars = charts.safety_bars(inp, r)
    assert {bar.name: bar.ratio for bar in bars} == pytest.approx(RATIOS[name], rel=1e-4)
    fig = charts.build_safety_figure(inp, r)
    shapes = [p for p in fig.axes[0].patches if isinstance(p, Polygon)]
    lengths = [np.ptp(p.get_xy()[:, 0]) for p in shapes]
    assert lengths == pytest.approx([min(bar.ratio, 3) for bar in bars if bar.ratio])
    colors = [p.get_facecolor() for p in shapes]
    assert colors == [to_rgba(charts.OK_COLOR if bar.ratio >= 1 - 1e-9 else charts.FAIL_COLOR) for bar in bars if bar.ratio]
    cuts = [line for line in fig.axes[0].lines if line.get_color() == "white"]
    assert len(cuts) == 2 * sum(bar.ratio > 3 for bar in bars)
    plt.close(fig)


@pytest.mark.parametrize("name", [n for n in NAMES if joint_design(n).result is not None])
def test_bars_agree_with_the_decision(name):
    """1'in altındaki çubuklar, sonucun sağlanmayan koşullarıdır."""
    inp, r = joint_input(name), joint_design(name).result
    failed = {bar.name for bar in charts.safety_bars(inp, r) if not bar.ok}
    assert failed == {failure.partition(":")[0] for failure in r.failures}


def test_safety_texts():
    def texts(name, **changes):
        inp = replace(joint_input(name), **changes)
        return [bar.text for bar in charts.safety_bars(inp, design_joint(inp).result)]
    assert texts("konsol") == ["SA = 1,18 (istenen 1,1)", "SK = 1,50 (istenen 1,5)"]
    assert texts("B7")[-1] == "p = 314,02 MPa (izin verilen 300 MPa)"
    assert texts("B8")[-1] == "l = 48,00 mm (gereken 48,4 mm)"
    assert texts("contali")[2:] == ["Fkal = 56444,22 N (istenen 5000 N)", "derinlik = 24,00 mm (gereken 16 mm)"]
    assert texts("B2")[-1] == "Fkal = -2277,54 N (0'dan büyük olmalı)"
    assert len(texts("contali", min_clamp=0.0)) == 3
