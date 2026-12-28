"""Kayış çizimleri: dosyalar, yazıların birbirine ve çizgilere binmemesi, gergin kolun ve Fr oklarının yönü, değerler."""
import math

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_rgba
from matplotlib.patches import Polygon
from matplotlib.path import Path as Curve
from matplotlib.text import Text

from belt_sizing import chart_plotting, plotting
from belt_sizing.pipeline import FILES, create_plots
from belt_sizing.power import flat_power
from belt_sizing.report import design_power
from belt_sizing.tables import PROFILES, V_BOUNDARIES, boundary_power
from shaft_sizing.drawing import DPI
from tests.kayis_ornekleri import BODY_CASES, CASES, EXAMPLE_NAMES, belt, case, changed, design, example

FLAT = "type: flat, power_kw: 3.7, speed_rpm: 750, material: Pamuk, thickness_mm: 3, service_factor: 1"
EXTRA = {
    "oran 1 yakın": belt("type: v, power_kw: 4, speed_rpm: 1450, profile: SPZ, small_diameter_mm: 100, ratio: 1, center_distance_mm: 140, "
                         "service_factor: 1, pulleys: {bore_mm: 30, keyway: true}"),
    "oran 1 uzun": belt("type: v, power_kw: 4, speed_rpm: 1450, profile: SPZ, small_diameter_mm: 63, ratio: 1, center_distance_mm: 1600, "
                        "service_factor: 1"),
    "oran 10 yakın": belt("type: v, power_kw: 1, speed_rpm: 1450, profile: SPZ, small_diameter_mm: 63, ratio: 10, "
                          "center_distance_mm: 380, service_factor: 1"),
    "oran 10 uzun": belt("type: v, power_kw: 1, speed_rpm: 1450, profile: SPZ, small_diameter_mm: 63, ratio: 10, "
                         "center_distance_mm: 1200, service_factor: 1"),
    "oran 10 düz": belt(FLAT + ", small_diameter_mm: 100, ratio: 10, center_distance_mm: 700, pulleys: {bore_mm: [20, 60]}"),
    "oran 10 çok uzun": belt(FLAT + ", small_diameter_mm: 100, ratio: 10, center_distance_mm: 9000, pulleys: {bore_mm: [20, 60]}"),
    "oran 10 dişli": belt("type: timing, power_kw: 0.5, speed_rpm: 1450, pitch: L, teeth: [12, 120], center_distance_mm: 260, "
                          "service_factor: 1.4, pulleys: {bore_mm: [14, 40], keyway: true}"),
    "300 diş": belt("type: timing, power_kw: 5, speed_rpm: 1450, pitch: H, teeth: [30, 300], service_factor: 1.4, "
                    "pulleys: {bore_mm: [30, 50]}"),
    "çapraz oran 5": belt(FLAT + ", small_diameter_mm: 100, ratio: 5, crossed: true, center_distance_mm: 700"),
    "çapraz yakın": belt(FLAT + ", small_diameter_mm: 200, ratio: 1, crossed: true, center_distance_mm: 230"),
    "çapraz uzun": belt(FLAT + ", small_diameter_mm: 200, ratio: 2, crossed: true, center_distance_mm: 5000"),
    "geniş düz": belt(FLAT + ", small_diameter_mm: 40, ratio: 10, width_mm: 500, pulleys: {bore_mm: [12, 80]}"),
    "elle malzeme": changed(example("duz"), friction=0.4, material={"allowable_stress_mpa": 3, "bending_modulus_mpa": 40,
                                                                    "density_kg_m3": 1100}),
    "hepsi ölçülü": changed(case("K8"), pulleys={"bore_mm": [10, 14], "web_mm": ["auto", 4], "hub_diameter_mm": ["auto", 24]}),
    # Yazıları 100 dpi'da ölçülünce 150 dpi'daki dosyada taşan ya da binen tasarımlar
    "kesit: geniş düz": belt(
        "type: flat, power_kw: 43.2, speed_rpm: 3863, service_factor: 1.9, small_diameter_mm: 63, ratio: 5.9, "
        "material: Kösele HG, thickness_mm: 6, center_distance_mm: 824, pulleys: {bore_mm: [14, 17.5], keyway: "
        "true, web_mm: [8, 0]}"),
    "kesit: 300 diş": belt(
        "type: timing, power_kw: 27.1, speed_rpm: 800, service_factor: 1.9, pitch: H, teeth: [34, 300], "
        "center_distance_mm: 2009, pulleys: {bore_mm: 14, keyway: true, web_mm: [8, 0]}"),
    "kesit: XXH": belt(
        "type: timing, power_kw: 36.7, speed_rpm: 307, service_factor: 1.5, pitch: XXH, teeth: [22, 26], pulleys: "
        "{bore_mm: [38, 24], keyway: true}"),
    "kesit: geniş V": belt(
        "type: v, power_kw: 12.9, speed_rpm: 159, service_factor: 1.6, ratio: 2.57, profile: SPA, "
        "small_diameter_mm: 90, center_distance_mm: 1314, pulleys: {bore_mm: [17.5, 24], keyway: [true, false]}"),
    "kesit: dar delik": belt(
        "type: flat, power_kw: 7.24, speed_rpm: 168, service_factor: 1.1, small_diameter_mm: 80, ratio: 1.92, "
        "material: Kösele G, thickness_mm: 8, center_distance_mm: 485, width_mm: 16, pulleys: {bore_mm: 14, "
        "keyway: [true, false]}"),
    "hız: çapraz": belt(
        "type: flat, power_kw: 1.29, speed_rpm: 1070, service_factor: 1.1, small_diameter_mm: 63, ratio: 4.68, "
        "material: Pamuk, thickness_mm: 6, crossed: true, center_distance_mm: 692"),
    "hız: çizgilerin arası": belt(
        "type: flat, power_kw: 32.4, speed_rpm: 3604, service_factor: 1.5, small_diameter_mm: 250, ratio: 2.17, "
        "material: Kösele G, thickness_mm: 8, center_distance_mm: 1149"),
    "hız: çizginin yanı": belt(
        "type: flat, power_kw: 46.8, speed_rpm: 2926, service_factor: 1.3, small_diameter_mm: 250, ratio: 1.25, "
        "material: Balata-kordon, thickness_mm: 8, crossed: true, center_distance_mm: 1758, pulleys: {bore_mm: 38, "
        "keyway: [false, true]}"),
    "hız: eğrinin ucu": belt(
        "type: flat, power_kw: 18.3, speed_rpm: 2446, service_factor: 1.9, small_diameter_mm: 400, ratio: 2.54, "
        "material: Pamuk, thickness_mm: 6, crossed: true, center_distance_mm: 1937, pulleys: {bore_mm: 38, "
        "keyway: [true, true]}"),
    "gerilme: σtop uzun": belt(
        "type: flat, power_kw: 47.4, speed_rpm: 2285, service_factor: 1, small_diameter_mm: 500, ratio: 1, "
        "material: Kauçuk-pamuk, thickness_mm: 4, pulleys: {bore_mm: [80, 24]}"),
}
SOLVED = [n for n in (*EXAMPLE_NAMES, *CASES, *BODY_CASES, *EXTRA) if n != "V7"]


def solved(name):
    found = design(EXTRA[name] if name in EXTRA else case(name))
    return found, found.inp, found.result


def figures(name):
    """(ad, şekil): bu tasarımın bütün çizimleri."""
    found, inp, r = solved(name)
    kind = inp.type
    if r is not None:
        yield "düzen", plotting.build_layout_figure(inp, r)
        yield "kesit", plotting.build_sections_figure(inp, r)
        if kind == "flat":
            yield "gerilme", chart_plotting.build_stress_figure(inp, r)
            yield "hız", chart_plotting.build_speed_figure(inp, r)
        else:
            yield "ayrıntı", (plotting.build_groove_figure if kind == "v" else plotting.build_tooth_figure)(inp, r)
    if kind != "flat":
        yield "seçim", chart_plotting.build_selection_figure(found)


def texts_of(fig):
    """Yazılar ve yerleri, dosyaya kaydedildikleri DPI'da (yazının genişliği DPI ile tam orantılı değildir)."""
    fig.set_dpi(DPI)
    fig.draw_without_rendering()
    texts = [*fig.texts, *(t for ax in fig.axes for t in (*ax.texts, ax.xaxis.label, ax.yaxis.label)),
             *(t for legend in fig.legends for t in legend.get_texts())]
    return [(t, Text.get_window_extent(t)) for t in texts if t.get_text()]


def lines_of(fig):
    """Çizilen her çizgi ve çevre, ekrandaki yerleriyle (ızgara ve eksen çizgileri hariç)."""
    for ax in fig.axes:
        inside = ax.get_window_extent()
        for line in ax.lines:
            points = line.get_transform().transform(np.column_stack(line.get_data()))
            if len(points) > 1:
                yield Curve(points if line.get_clip_on() is False or ax.get_xlabel() == "" else np.clip(
                    points, (inside.x0, inside.y0), (inside.x1, inside.y1)))
        for patch in ax.patches:
            if isinstance(patch, Polygon) and patch.get_edgecolor()[3] > 0:
                yield Curve(ax.transData.transform(patch.get_xy()))
        for note in ax.texts:                         # oklar
            if getattr(note, "arrow_patch", None) is not None and not note.get_text():
                yield Curve(ax.transData.transform([note.xy, note.xyann]))


@pytest.mark.parametrize("name", [*SOLVED, "V7"])
def test_texts_are_clear(name):
    """Hiçbir yazı bir başkasına ya da bir çizgiye değmez, yaprağın dışına taşmaz; sayılarda ondalık nokta yoktur."""
    for title, fig in figures(name):
        texts, (width, height) = texts_of(fig), fig.canvas.get_width_height()
        curves = list(lines_of(fig))
        for k, (text, box) in enumerate(texts):
            words = text.get_text()
            assert "." not in words, (title, words)
            assert box.x0 >= 0 and box.y0 >= 0 and box.x1 <= width and box.y1 <= height, (title, words)
            for other, other_box in texts[k + 1:]:
                assert not box.overlaps(other_box), (title, words, other.get_text())
            for curve in curves:
                assert not curve.intersects_bbox(box, filled=False), (title, words, curve.vertices[:3])
        plt.close(fig)


# ------------------------------------------------------------------ dosyalar

def test_files(tmp_path):
    titles = {"v_secili": ["Kayış düzeni", "Kasnak kesitleri", "Yiv ayrıntısı", "Seçim diyagramı"],
              "disli_kayis": ["Kayış düzeni", "Kasnak kesitleri", "Diş boşluğu", "Seçim diyagramı"],
              "duz": ["Kayış düzeni", "Kasnak kesitleri", "Kayış boyunca gerilme", "Güç ve hız"]}
    names = {"v_secili": ["duzen", "kasnaklar", "yiv", "secim"], "disli_kayis": ["duzen", "kasnaklar", "dis", "secim"],
             "duz": ["duzen", "kasnaklar", "gerilme", "hiz"]}
    out, open_before = tmp_path / "ğş", plt.get_fignums()
    for name in names:                       # aynı ada yeni türde bir tasarım: eskisinin çizimleri kalmaz
        images = create_plots(design(case(name)), out, "ad")
        assert [title for title, _ in images] == titles[name]
        assert [p.name for _, p in images] == [f"ad_{n}.png" for n in names[name]]
        assert sorted(p.name for p in out.iterdir()) == sorted(f"ad_{n}.png" for n in names[name])
        assert all(p.read_bytes()[:4] == b"\x89PNG" for _, p in images) and set(names[name]) <= set(FILES)
    (out / "ad_not.png").write_bytes(b"x")
    images = create_plots(design(case("V7")), out, "ad")                 # seçim yok
    assert [(title, p.name) for title, p in images] == [("Seçim diyagramı", "ad_secim.png")]
    assert sorted(p.name for p in out.iterdir()) == ["ad_not.png", "ad_secim.png"]
    assert plt.get_fignums() == open_before


# ------------------------------------------------------------------ düzen

def arrows(fig):
    """(baş, uç, renk): çizimdeki oklar"""
    return [(np.array(t.xyann), np.array(t.xy), t.arrow_patch.get_edgecolor()) for ax in fig.axes for t in ax.texts
            if getattr(t, "arrow_patch", None) is not None]


def place(fig, words):
    return [np.array(t.get_position()) for ax in fig.axes for t in ax.texts if t.get_text() == words]


@pytest.mark.parametrize("name", ["govdeli", "duz", "F1", "disli_kayis", "V4", "T2", "çapraz oran 5"])
def test_layout_directions(name):
    _, inp, r = solved(name)
    crossed = getattr(inp, "crossed", False)
    fig = plotting.build_layout_figure(inp, r)
    centers = sorted({tuple(line.get_xydata()[0]) for line in fig.axes[0].lines if line.get_marker() == "+"})
    (x1, y1), (x2, y2) = centers
    scale = (x2 - x1) / r.center_distance
    assert y1 == y2 and scale > 0
    # Gergin kol küçük kasnağa alttan gelir; adı altta, gevşeğinki üstte
    (tight,), (slack,) = place(fig, "gergin kol"), place(fig, "gevşek kol")
    assert tight[1] < y1 < slack[1]
    belt_arrows = [(a, b) for a, b, color in arrows(fig) if color == to_rgba(plotting.BELT_COLOR)]
    assert len(belt_arrows) == 2
    (to_small,), (to_large,) = [a for a in belt_arrows if a[1][0] < a[0][0]], [a for a in belt_arrows if a[1][0] > a[0][0]]
    if not crossed:
        assert to_small[0][1] < y1 < to_large[0][1]
    else:                                        # gergin kol büyük kasnağın üstünden küçüğün altına iner
        assert to_small[1][1] < to_small[0][1] and to_large[1][1] < to_large[0][1]
    # Fr: eşit ve ters; küçük kasnakta büyüğe doğru, δ kadar gergin kola (çaprazda gevşek kola)
    forces = [(a, b - a) for a, b, color in arrows(fig) if color == to_rgba(plotting.COLOR_RES)]
    (first,), (second,) = [v for a, v in forces if a[0] == x1], [v for a, v in forces if a[0] == x2]
    assert first == pytest.approx(-second) and first[0] > 0
    assert math.atan2(-first[1], first[0]) == pytest.approx(r.shaft_angle)
    # Dönüş: küçük kasnak saat yönünde; çaprazda büyük kasnak ters
    turns = [(a, b) for a, b, color in arrows(fig) if color == to_rgba(plotting.TEXT) and abs(a[1] - b[1]) > 1e-9]
    for (cx, cy), clockwise in ((centers[0], True), (centers[1], not crossed)):
        a, b = min(turns, key=lambda pair: math.hypot(*(pair[0] - (cx, cy))))
        spin = np.cross([*(a - (cx, cy)), 0], [*(b - (cx, cy)), 0])[2]
        assert (spin < 0) == clockwise
    # Ölçek: etken daireler ve kayış
    circles = [line.get_xydata() for line in fig.axes[0].lines if len(line.get_xdata()) == 361]
    for (cx, cy), d, points in zip(centers, r.diameter, circles):
        assert np.hypot(*(points - (cx, cy)).T) == pytest.approx(d / 2 * scale)
    path = max((line.get_xydata() for line in fig.axes[0].lines), key=len)
    assert np.hypot(*np.diff(path, axis=0).T).sum() == pytest.approx(r.length * scale, rel=1e-6)
    plt.close(fig)


def all_texts(fig):
    return "\n".join(t.get_text() for t in (*fig.texts, *(t for ax in fig.axes for t in ax.texts), *(
        t for legend in fig.legends for t in legend.get_texts())))


def panel(fig, name):
    """Kasnağın adının altındaki yazı: adla aynı x'te."""
    (x, _), = place(fig, name)
    return "\n".join(t.get_text() for t in fig.axes[0].texts if t.get_position()[0] == x and t.get_text() != name)


def test_layout_texts():
    _, inp, r = solved("govdeli")
    fig = plotting.build_layout_figure(inp, r)
    assert panel(fig, "Küçük kasnak").split("\n") == ["d = 112 mm", "β1 = 154,65°", "n = 1450,0 d/dk", "T = 72,44 N·m",
                                                      "Fr = 2764,4 N", "m = 3,399 kg"]
    assert panel(fig, "Büyük kasnak").split("\n") == ["d = 280 mm", "β2 = 205,35°", "n = 580,0 d/dk", "T = 181,11 N·m",
                                                      "Fr = 2764,4 N", "m = 10,89 kg"]
    assert "a = 382,872 mm" in all_texts(fig) and "SPZ, 5 kayış, L = 1400,0 mm" in all_texts(fig)
    plt.close(fig)
    _, inp, r = solved("K4")
    fig = plotting.build_layout_figure(inp, r)
    assert "delik sığmıyor" in panel(fig, "Küçük kasnak") and "m = 1,464 kg" in panel(fig, "Büyük kasnak")
    plt.close(fig)


# ------------------------------------------------------------------ kesitler ve ayrıntılar

def halves(fig):
    """Yazılar, kesitlerin sol ve sağ yarısına ayrılmış."""
    middle = plotting.WIDTH / 2
    texts = [(t.get_position()[0], t.get_text()) for t in fig.axes[0].texts if t.get_text()]
    return {words for x, words in texts if x < middle}, {words for x, words in texts if x >= middle}


def test_section_texts():
    _, inp, r = solved("K7")
    small, large = halves(plotting.build_sections_figure(inp, r))
    assert {"dolu gövde, bilezikli, feder yuvalı", "de = 75,394 mm", "d = 72,766 mm", "da = 71,394 mm", "delik = 28 mm",
            "Bt = 55,8 mm"} <= small and not any(w.startswith(("S =", "Dh", "Di")) for w in small)
    assert {"perdeli gövde, feder yuvalı", "d = 145,531 mm", "da = 144,159 mm", "delik = 38 mm", "Dh = 76 mm",
            "Di = 125,959 mm", "S = 12 mm", "Bt = 57,3 mm"} <= large and not any(w.startswith("de =") for w in large)
    _, inp, r = solved("K4")
    small, large = halves(plotting.build_sections_figure(inp, r))
    assert "delik sığmıyor" in small and not any(w.startswith("delik =") for w in small) and "delik = 32 mm" in large
    plt.close("all")


@pytest.mark.parametrize("name", ["K1", "K5", "K10", "K7", "K4", "K8"])
def test_section_shapes(name):
    """Taralı yüzeyin döndürülmesi, yuvasız hacmi verir; kesitler kendi ölçeğindedir."""
    _, inp, r = solved(name)
    fig = plotting.build_sections_figure(inp, r)
    hatched = [p.get_xy() for p in fig.axes[0].patches if isinstance(p, Polygon) and p.get_hatch()]
    for i, body in enumerate(r.bodies):
        center = plotting.WIDTH * (0.25 + 0.5 * i)
        shapes = [s for s in hatched if abs(s[:, 0].mean() - center) < 2]
        assert len(shapes) == (2 if plotting.drawn_bore(body) else 1)
        points = np.concatenate(shapes)
        outer = 2 * plotting.outermost_radius(body)
        scale = np.ptp(points[:, 1]) / outer
        assert np.ptp(points[:, 0]) == pytest.approx(body.total_width * scale)
        assert (points[:, 0].min() + points[:, 0].max()) / 2 == pytest.approx(center)
        assert max(np.ptp(points[:, 0]) / plotting.SECTION_WIDTH, np.ptp(points[:, 1]) / plotting.SECTION_HEIGHT) == pytest.approx(1)
    plt.close(fig)


def test_keyway_is_in_the_upper_half():
    _, inp, r = solved("K1")
    fig = plotting.build_sections_figure(inp, r)
    axis = 0.68 + plotting.SECTION_HEIGHT / 2
    empty = [p.get_xy() for p in fig.axes[0].patches if p.get_facecolor()[:3] == (1, 1, 1)]
    assert len(empty) == 2 and all((shape[:, 1] > axis).all() for shape in empty)
    assert plotting.keyway_top(r.bodies[0]) == pytest.approx(21 + 3.3)
    plt.close(fig)


def test_groove_drawing():
    _, inp, r = solved("K11")
    fig = plotting.build_groove_figure(inp, r)
    small, large = halves(fig)
    common = {"bd = 19 mm", "c = 4,8 mm", "t = 23,8 mm", "e = 25,5 mm"}
    assert common | {"α = 34°", "b1 = 21,935 mm", "Küçük kasnak  ·  d = 315 mm"} <= small
    assert common | {"α = 38°", "b1 = 22,306 mm", "Büyük kasnak  ·  d = 900 mm"} <= large
    grey = [p.get_xy() for p in fig.axes[0].patches if p.get_facecolor()[:3] == pytest.approx((0.851,) * 3, abs=1e-3)]
    scale = 3.1 / (2.12 * 25.5)
    for shape, top in zip((grey[0], grey[2]), (21.935, 22.306)):
        assert np.ptp(shape[:, 1]) == pytest.approx(18 * scale) and np.ptp(shape[:, 0]) == pytest.approx(top * scale, rel=1e-3)
    plt.close(fig)
    _, inp, r = solved("V9")                 # tek kayış: e yok
    fig = plotting.build_groove_figure(inp, r)
    assert "e = " not in all_texts(fig) and "t = 11 mm" in all_texts(fig)
    plt.close(fig)


def test_tooth_drawing():
    _, inp, r = solved("disli_kayis")
    small, large = halves(plotting.build_tooth_figure(inp, r))
    common = {"bw = 4,19 mm", "hg = 3,05 mm", "φ = 20°", "rb = 1,6 mm", "rt = 1,6 mm", "u = 0,686 mm"}
    assert common | {"z = 18, d = 72,766 mm, da = 71,394 mm"} <= small and common | {"z = 36, d = 145,531 mm, da = 144,159 mm"} <= large
    plt.close("all")


# ------------------------------------------------------------------ grafikler

@pytest.mark.parametrize("name", ["duz", "F1", "F5", "K6"])
def test_stress_drawing(name):
    _, inp, r = solved(name)
    fig = chart_plotting.build_stress_figure(inp, r)
    ax = fig.axes[0]
    curves = [line.get_xydata() for line in ax.lines if len(line.get_xdata()) > 100]
    spin, tension, total = (c[:, 1] for c in curves)
    path = curves[0][:, 0]
    assert (spin == pytest.approx(r.sigma_centrifugal)) and total.max() == pytest.approx(r.sigma_total)
    assert path[int(np.argmax(total))] == pytest.approx(r.span) and ax.get_xlim() == (0, pytest.approx(r.length))
    # eğilme: küçük kasnakta Eb·s/d1, büyükte Eb·s/d2
    product = inp.material.bending_modulus * inp.thickness
    assert (total - tension).max() == pytest.approx(product / r.diameter[0])
    assert (total - tension)[-1] == pytest.approx(product / r.diameter[1])
    text = all_texts(fig)
    for words in ("gergin kol", "küçük kasnak", "gevşek kol", "büyük kasnak", "σem = ", "σtop = ", "santrifüj: σs = "):
        assert words in text
    order = [t.get_position()[0] for words in ("gergin kol", "küçük kasnak", "gevşek kol", "büyük kasnak") for t in ax.texts
             if t.get_text() == words]
    assert order == sorted(order) and len(order) == 4
    plt.close(fig)


@pytest.mark.parametrize("name", ["duz", "F2", "F3", "F5"])
def test_power_curve(name):
    _, inp, r = solved(name)
    assert flat_power(inp, r, r.speed) == pytest.approx(r.capacity) and flat_power(inp, r, r.speed_limit) == pytest.approx(0, abs=1e-9)
    speeds = np.linspace(0, r.speed_limit, 20001)
    powers = np.array([flat_power(inp, r, v) for v in speeds])
    assert speeds[int(np.argmax(powers))] == pytest.approx(r.speed_optimum, rel=1e-4)
    fig = chart_plotting.build_speed_figure(inp, r)
    curve = max((line.get_xydata() for line in fig.axes[0].lines), key=len)
    assert curve[:, 1] == pytest.approx([flat_power(inp, r, v) for v in curve[:, 0]]) and curve[-1, 0] == pytest.approx(r.speed_limit)
    (point,) = [line.get_xydata()[0] for line in fig.axes[0].lines if line.get_marker() == "o"]
    assert point == pytest.approx([r.speed, r.design_power])
    assert ("Vmax" in all_texts(fig)) == (inp.material.max_speed is not None)
    plt.close(fig)


def test_speed_drawing_without_power():
    _, inp, r = solved("F4")
    fig = chart_plotting.build_speed_figure(inp, r)
    assert "hiçbir hızda güç iletemez:\nσem = 4 MPa ≤ σe = 5,625 MPa" in all_texts(fig)
    assert max(len(line.get_xdata()) for line in fig.axes[0].lines) <= 4         # eğri yok
    plt.close(fig)


@pytest.mark.parametrize("name", ["v", "V7", "V8", "disli_kayis", "T9", "V9"])
def test_selection_drawing(name):
    found, inp, r = solved(name)
    fig = chart_plotting.build_selection_figure(found)
    ax = fig.axes[0]
    assert ax.get_xscale() == ax.get_yscale() == "log"
    (point,) = [line.get_xydata()[0] for line in ax.lines if line.get_marker() == "o"]
    assert point == pytest.approx([inp.speed_rpm, design_power(inp)[1]])
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    assert x0 < point[0] < x1 and y0 < point[1] < y1
    text = all_texts(fig)
    assert ("seçim yok" if r is None else f": {r.size}") in text
    if inp.type == "v":                          # her ad kendi bölgesindedir
        for k, profile in enumerate(PROFILES):
            (n, p), = place(fig, profile)
            assert k == 0 or p > boundary_power(V_BOUNDARIES[k - 1], n)
            assert k == 3 or p < boundary_power(V_BOUNDARIES[k], n)
    plt.close(fig)


def test_selection_axes_follow_a_distant_point():
    found = design(belt("type: v, power_kw: 0.1, speed_rpm: 20, profile: SPZ, small_diameter_mm: 63, ratio: 1, service_factor: 1"))
    fig = chart_plotting.build_selection_figure(found)
    assert fig.axes[0].get_xlim()[0] < 20 and fig.axes[0].get_ylim()[0] < 0.1
    plt.close(fig)
