"""Cıvata hesabının kararları: sınırlar, uyarılar, hesaplanamayan tasarımlar ve rastgele tasarımlarda özellikler."""
import math
import random
from dataclasses import replace

import numpy as np
import pytest
import yaml

from bolt_sizing import design_joint, parse_bolt_input
from bolt_sizing.loads import joint_loads
from bolt_sizing.tables import COARSE_SIZES, THREADS, engagement_factor, fatigue_limit, settling_parts, standard_length, thread_length
from shaft_sizing.input_loader import DesignError
from tests.test_civata_rapor import random_joint


def joint(text):
    return parse_bolt_input({"bolted_joint": yaml.safe_load(f"{{{text}}}")})


def solve(text):
    return design_joint(joint(text)).result


def codes(r):
    return [n.code for n in r.notices]


def names(r):
    return [failure.partition(":")[0] for failure in r.failures]


# ------------------------------------------------------------------ rijitlik ve boy

GRIP = "size: M12, grade: 8.8, axial_n: 5000, grip: {layers: [40]"


def test_outer_diameter_beyond_the_cone_changes_nothing():
    """DA = dw + lk'dan sonra parça geniş sayılır."""
    wide = solve(GRIP + "}")
    edge = 16.63 + 40
    for outer in (edge, edge + 0.1, 100, 1000):
        r = solve(GRIP + f", outer_diameter_mm: {outer}}}")
        assert r.stiffness.area == pytest.approx(wide.stiffness.area, rel=1e-12)
    assert solve(GRIP + f", outer_diameter_mm: {edge - 10}}}").stiffness.area < 0.95 * wide.stiffness.area


def test_area_is_continuous_at_the_bearing_diameter():
    below, at, above = (solve(GRIP + f", outer_diameter_mm: {16.63 + step}}}").stiffness.area for step in (-1e-7, 0, 1e-7))
    assert below == pytest.approx(at, rel=1e-6) and above == pytest.approx(at, rel=1e-6)
    assert at == pytest.approx(math.pi / 4 * (16.63 ** 2 - 13.5 ** 2))


@pytest.mark.parametrize("length, extra", [(124, 6), (125, 6), (125.5, 12), (200, 12), (201, 25), (900, 25)])
def test_thread_length(length, extra):
    assert thread_length(16, length) == 32 + extra
    r = solve(f"size: M16, grade: 8.8, axial_n: 5000, grip: {{layers: [90]}}, bolt: {{length_mm: {length}}}")
    assert r.stiffness.thread_length == 32 + extra


@pytest.mark.parametrize("needed, length", [(5, 6), (12, 12), (12 + 1e-10, 12), (12.01, 16), (500, 500), (500.5, 500.5)])
def test_standard_length(needed, length):
    assert standard_length(needed) == length


def test_shank_just_as_long_as_the_grip():
    """lş = lk hâlâ dişsiz şaft; uzunsa tam dişli."""
    equal, longer = (solve(f"size: M10, grade: 8.8, axial_n: 500, grip: {{layers: [{grip}]}}, bolt: {{length_mm: 80}}")
                     for grip in (54, 53.9))
    assert equal.stiffness.shank == 54 and "full_thread" not in codes(equal)
    assert longer.stiffness.shank == 0 and "full_thread" in codes(longer)


@pytest.mark.parametrize("length, ok", [(50.8, True), (50.79, False)])
def test_given_length_must_reach_through_the_nut(length, ok):
    r = solve(GRIP + f"}}, bolt: {{length_mm: {length}}}")
    assert ("cıvata boyu" not in names(r)) == ok and "nonstandard_length" in codes(r)


@pytest.mark.parametrize("length, ok", [(60, True), (55, False)])
def test_given_length_must_fill_the_tapped_hole(length, ok):
    r = solve(GRIP + f"}}, tapped: {{depth_mm: 20}}, bolt: {{length_mm: {length}}}")
    assert ("cıvata boyu" not in names(r)) == ok and "nonstandard_length" not in codes(r)


# ------------------------------------------------------------------ tablolar ve sınırlar

@pytest.mark.parametrize("material, rows", [
    ("Çelik 360", {8: (1, 1.25), 10: (1.25, 1.4), 12: (1.4, None)}), ("GG25", {8: (1, 1.25), 10: (1.25, 1.4), 12: (1.4, None)}),
    ("Çelik 500", {8: (0.9, 1), 10: (1, 1.2), 12: (1.2, None)}), ("Çelik 800", {8: (0.8, 0.8), 10: (0.9, 0.9), 12: (1, None)})])
def test_engagement_table(material, rows):
    """d/P = 9 (M36) ikinci sütundadır; M24'te 8, M42'de 9,33."""
    for grade, key in (("3.6", 8), ("6.9", 8), ("8.8", 8), ("10.9", 10), ("12.9", 12)):
        for size, column in (("M24", 0), ("M36", 1), ("M42", 1), ("M12x1.25", 1), ("M8x1", 0)):
            assert engagement_factor(material, grade, THREADS[size]) == rows[key][column], (grade, size)


@pytest.mark.parametrize("size, depth, ok", [("M24", 24, True), ("M24", 23.9, False), ("M36", 45, True), ("M36", 44.9, False)])
def test_engagement_depth(size, depth, ok):
    r = solve(f"size: {size}, grade: 8.8, preload: {{yield_ratio: 0.5}}, tapped: {{depth_mm: {depth}, material: GG25}}")
    assert r.status == ("UYGUN" if ok else "YETERSİZ") and names(r) == ([] if ok else ["vidalama derinliği"])


@pytest.mark.parametrize("grade, values", [("12.9", (70, 60, 50)), ("10.9", (70, 60, 50)), ("8.8", (60, 50, 40)), ("6.9", (60, 50, 40)),
                                           ("6.8", (None,) * 3), ("5.6", (None,) * 3)])
def test_fatigue_limits(grade, values):
    for diameters, value in (((4, 5, 6, 8), values[0]), ((10, 12, 14, 16), values[1]), ((20, 24, 30), values[2]), ((3, 36, 42, 48), None)):
        assert [fatigue_limit(grade, d) for d in diameters] == [value] * len(diameters)


@pytest.mark.parametrize("roughness, axial, shear", [
    (1, (3, 2.5, 1.5), (3, 3, 2)), (9.99, (3, 2.5, 1.5), (3, 3, 2)), (10, (3, 3, 2), (3, 4.5, 2.5)), (39.9, (3, 3, 2), (3, 4.5, 2.5)),
    (40, (3, 4, 3), (3, 6.5, 3.5)), (160, (3, 4, 3), (3, 6.5, 3.5))])
def test_settling_table(roughness, axial, shear):
    assert (settling_parts(roughness, False), settling_parts(roughness, True)) == (axial, shear)


def test_settling_surfaces():
    """Somunluda iki, gövdeye vidalananda bir baş yüzeyi; conta da bir parçadır."""
    base = "size: M10, grade: 8.8, axial_n: 5000, settling: {roughness_um: 5}, grip: {layers: [10, 12, 8]"
    gasket = ", gasket: {thickness_mm: 2, modulus_mpa: 2000, area_mm2: 500}"
    assert solve(base + "}").settling == 3 + 2 * 2.5 + 2 * 1.5
    assert solve(base + "}, tapped: {depth_mm: 15}").settling == 3 + 2.5 + 3 * 1.5
    assert solve(base + gasket + "}").settling == 3 + 2 * 2.5 + 3 * 1.5


@pytest.mark.parametrize("field, value, reason", [("yield", 1.1, "akma"), ("slip", 1.5, "kayma")])
def test_exactly_at_the_limit(field, value, reason):
    """Tam sınırdaki emniyet uygundur, milyonda bir altı değildir."""
    base = "size: M12, grade: 8.8, count: 3, shear_n: 7000, joint: {friction: 0.17}, preload: {force_n: %r}, safety: {%s: %r}"
    r = solve(base % (20000, "yield", 1))
    safety = {"yield": r.yield_safety, "slip": r.slip_safety.value}[field]
    force = 20000 * (safety / value if field == "yield" else value / safety)
    ratio = 1 + 1e-6 if field == "yield" else 1 - 1e-6
    assert reason not in names(solve(base % (force, field, value))) and reason in names(solve(base % (force * ratio, field, value)))


def test_auto_preload_meets_its_own_conditions():
    """Yükten bulunan ön gerilme tam sınırdadır; yuvarlama hatası kararı değiştirmez."""
    rng = random.Random(3)
    for _ in range(400):
        r = solve(f"size: M30, grade: 12.9, count: {rng.randint(1, 9)}, shear_n: {rng.uniform(100, 9000)}, "
                  f"joint: {{friction: {rng.uniform(0.05, 1)}, surfaces: {rng.randint(1, 5)}}}, axial_n: {rng.uniform(1, 900)}, "
                  f"stiffness_ratio: {rng.uniform(0.1, 9)}, min_clamp_n: {rng.uniform(0, 30000)}")
        assert r.failures == () and "low_preload" not in codes(r)


# ------------------------------------------------------------------ uyarılar ve sınırları

@pytest.mark.parametrize("force, low", [(25000, False), (24990, True)])
def test_low_preload(force, low):
    assert ("low_preload" in codes(solve(f"size: M12, grade: 8.8, axial_n: 10000, stiffness_ratio: 4, preload: {{force_n: {force}}}"))) == low


@pytest.mark.parametrize("force, low", [(35000, False), (34900, True)])
def test_low_preload_with_a_gasket(force, low):
    grip = "grip: {layers: [20], gasket: {thickness_mm: 2, modulus_mpa: 9000, area_mm2: 500}}"
    assert ("low_preload" in codes(solve(f"size: M12, grade: 8.8, axial_n: 10000, {grip}, preload: {{force_n: {force}}}"))) == low


def test_segment_sum_tolerance():
    for length, code in ((20.01, False), (19.99, False), (20.02, True)):
        r = solve(f"size: M12, grade: 8.8, axial_n: 1000, grip: {{layers: [50]}}, bolt: {{segments_mm: [[12, 30], [9.8, {length}]]}}")
        assert ("segment_sum" in codes(r)) == code, length


@pytest.mark.parametrize("size, diameter, code", [("M12", 9.853, True), ("M12", 9.863, True), ("M12", 9.843, True), ("M12", 9.865, False),
                                                  ("M12", 9.841, False), ("M12", 9, False), ("M12x1.25", 10.466, True), ("M12", "d3", False)])
def test_shank_as_thin_as_the_thread(size, diameter, code):
    """Yalnız Amin'i belirleyen, ölçünün d3'ünden en çok 0,01 mm farklı sayı."""
    r = solve(f"size: {size}, grade: 8.8, axial_n: 1000, grip: {{layers: [50]}}, bolt: {{segments_mm: [[12, 30], [{diameter}, 20]]}}")
    assert ("thread_segment" in codes(r)) == code, diameter


def test_fully_loaded_and_unloaded_bolt():
    """Bastıran yük ön gerilmeyi tam sıfırlarsa uyarı yok, biraz fazlasında var."""
    group = "group: {positions_mm: [[0, 0], [60, 0]], force_n: [0, 0, %r], point_mm: [30, 0, 0]}"
    for force, code in ((-16000, False), (-16001, True)):
        r = solve(f"size: M10, grade: 8.8, {group % force}, stiffness_ratio: 1, preload: {{force_n: 4000}}")
        assert ("unloaded_bolt" in codes(r)) == code


# ------------------------------------------------------------------ hesaplanamayan tasarımlar

LINE = "size: M10, grade: 8.8, stiffness_ratio: 3, preload: {force_n: 5000}, group: {positions_mm: [[0, 0], [30, 40], [90, 120]]"


@pytest.mark.parametrize("load, ok", [
    ("force_n: [0, 0, 900], point_mm: [30, 40, 0]", True), ("force_n: [0, 0, 900], point_mm: [60, 80, 5]", True),
    ("force_n: [0, 0, 900], point_mm: [31, 40, 0]", False), ("force_n: [30, 40, 0], point_mm: [0, 0, 50]", True),
    ("force_n: [40, -30, 0], point_mm: [0, 0, 50]", False), ("force_n: [40, -30, 0], point_mm: [0, 0, 0]", True)])
def test_bolts_on_a_line(load, ok):
    text = f"{LINE}, {load}}}"
    if ok:
        r = solve(text)
        assert sum(b.axial for b in r.loads) == pytest.approx(r.count * np.mean([b.axial for b in r.loads]))
        return
    with pytest.raises(DesignError, match="Bu dizilim momenti taşıyamaz.*positions_mm"):
        solve(text)


def test_rounding_residue_of_the_centre_is_not_a_moment():
    """0,1 gibi ikili tabanda tam yazılamayan koordinatlarda merkezdeki kuvvet moment doğurmaz; raporda artık yazılmaz."""
    for tenths in range(1, 400):
        for count in (3, 5, 6, 7):
            y, places = tenths / 10, [[50 * i, tenths / 10] for i in range(count)]
            loads, group = joint_loads(parse_bolt_input({"bolted_joint": {
                "size": "M10", "grade": "8.8", "stiffness_ratio": 3,
                "group": {"positions_mm": places, "force_n": [0, 0, 1000 * count], "point_mm": [25 * (count - 1), y, 0]}}}))
            assert {load.axial for load in loads} == {1000} and group.moment == (0, 0, 0) and group.sums[1:] == (0, 0), (y, count)


def test_preload_cannot_be_found_from_a_pressing_load():
    group = "group: {positions_mm: [[0, 0], [60, 0], [0, 50]], force_n: [0, 0, -900], point_mm: [20, 16.7, 0]}, stiffness_ratio: 2"
    for more in ("", ", preload: {load_multiple: 3}", ", load_ratio: 0", ", size: M10, grade: 8.8"):
        with pytest.raises(DesignError, match="Ön gerilme yükten bulunamıyor.*'bolted_joint.preload'"):
            solve(group + more)
    assert solve(group + ", min_clamp_n: 800").mounting > 0
    with pytest.raises(DesignError, match="Ön gerilme yükten bulunamıyor"):
        solve("shear_n: 500, preload: {load_multiple: 3}")


def test_settling_does_not_hide_a_missing_load():
    """Koşul oturma payı eklenmeden bakılır."""
    with pytest.raises(DesignError, match="Ön gerilme yükten bulunamıyor"):
        solve("group: {positions_mm: [[0, 0], [60, 0]], force_n: [0, 0, -900], point_mm: [30, 0, 0]}, grip: {layers: [20]}, "
              "settling: {um: 9}")


@pytest.mark.parametrize("size, grade", [("M3", 8.8), ("M36", 10.9), ("M10", 5.6)])
def test_missing_fatigue_limit(size, grade):
    text = f"size: {size}, grade: {grade}, axial_n: 100, stiffness_ratio: 4, load_ratio: 0"
    with pytest.raises(DesignError, match="'bolted_joint.fatigue_limit_mpa'"):
        solve(text)
    assert solve(text + ", fatigue_limit_mpa: 30").fatigue_limit == 30
    assert solve(text + ", load_plane_factor: 0").amplitude is None             # kuvvet değişmiyor, dayanım gerekmez
    assert solve(f"size: {size}, grade: {grade}, shear_n: 100, load_ratio: 0").amplitude is None


def test_hole_larger_than_the_part():
    for text in ("size: M12, grade: 8.8", "size: M12"):
        with pytest.raises(DesignError, match="Delik parçaya sığmıyor.*DA = 13,5 mm.*dh = 13,5 mm.*outer_diameter_mm"):
            solve(text + ", axial_n: 100, grip: {layers: [20], outer_diameter_mm: 13.5}")
    assert solve("size: M12, axial_n: 100, grip: {layers: [20], outer_diameter_mm: 13.6}") is not None
    small = "size: M12, grade: 8.8, axial_n: 100, grip: {layers: [20], outer_diameter_mm: 13.2, hole_mm: 13}"
    assert solve(small).stiffness.area == pytest.approx(math.pi / 4 * (13.2 ** 2 - 13 ** 2))


@pytest.mark.parametrize("text", [
    "axial_n: 1.0e+200, stiffness_ratio: 3", "size: M10, grade: 8.8, shear_n: 1.0e+300", "size: M10, preload: {torque_nm: 1.0e+300}",
    "group: {positions_mm: [[0, 0], [1.0e+200, 5], [7, 1.0e+180]], force_n: [1, 2, 3], point_mm: [0, 0, 1]}, stiffness_ratio: 3",
    "size: M10, grade: 8.8, axial_n: 5, grip: {layers: [1.0e-320]}",
    "grade: 6.8, pressure: {pressure_bar: 44.9, diameter_mm: 1.0e+300}, load_ratio: -1, stiffness_ratio: 3, preload: {force_n: 332742}"])
def test_overflow(text):
    with pytest.raises(DesignError, match="hesap yapılamayacak kadar büyük ya da küçük"):
        solve(text)


# ------------------------------------------------------------------ seçim

def test_size_or_grade_alone_is_a_selection():
    for text, count in (("size: M30, shear_n: 10", 3), ("grade: 8.8, shear_n: 10", 1), ("size: M30, grade: 8.8, shear_n: 10", 0)):
        found = design_joint(joint(text))
        assert len(found.candidates) == count and found.status == "UYGUN"


def test_larger_sizes_are_not_tried_when_the_hole_does_not_fit():
    """Sığmayan ilk ölçüde o kalite biter, öteki kaliteye geçilir."""
    found = design_joint(joint("axial_n: 60000, grip: {layers: [30], outer_diameter_mm: 17}"))
    for grade in ("8.8", "10.9", "12.9"):
        tried = [c for c in found.candidates if c.grade == grade]
        assert [c.size for c in tried] == list(COARSE_SIZES[:len(tried)]) and tried[-1].size == "M16"
        assert [c.problem for c in tried] == [None] * (len(tried) - 1) + ["no_room"]


def test_only_coarse_threads_are_tried():
    found = design_joint(joint("grade: 3.6, shear_n: 9.0e+6"))
    assert [c.size for c in found.candidates] == list(COARSE_SIZES) and found.result is None


# ------------------------------------------------------------------ rastgele tasarımlar

def random_group(rng):
    places = {(round(rng.uniform(-90, 90), 2), round(rng.uniform(-90, 90), 2)) for _ in range(rng.randint(3, 8))}
    return {"positions_mm": [list(p) for p in places], "force_n": [rng.uniform(-9000, 9000) for _ in "xyz"],
            "point_mm": [rng.uniform(-200, 200) for _ in "xyz"]}


def group_loads(group):
    return joint_loads(parse_bolt_input({"bolted_joint": {"group": group, "stiffness_ratio": 3}}))[0]


def test_group_is_in_equilibrium():
    """Cıvata kuvvetlerinin toplamı ve başlangıç noktasına göre momenti, verilen kuvvetinkine eşittir."""
    rng = random.Random(1)
    for _ in range(300):
        group = random_group(rng)
        forces = np.array([[b.shear_x, b.shear_y, b.axial] for b in group_loads(group)])
        places = np.array([[*p, 0] for p in group["positions_mm"]])
        force, point = np.array(group["force_n"]), np.array(group["point_mm"])
        assert forces.sum(axis=0) == pytest.approx(force, abs=1e-6)
        assert np.cross(places, forces).sum(axis=0) == pytest.approx(np.cross(point, force), abs=1e-3)


def moved(group, change):
    """change: düzlemdeki (x, y, kuvvet mi?) → (x, y)"""
    (fx, fy, fz), (px, py, pz) = group["force_n"], group["point_mm"]
    return {"positions_mm": [list(change(x, y, False)) for x, y in group["positions_mm"]],
            "force_n": [*change(fx, fy, True), fz], "point_mm": [*change(px, py, False), pz]}


def test_turned_mirrored_and_shifted_group():
    rng = random.Random(2)
    for _ in range(200):
        group, angle, dx, dy = random_group(rng), rng.uniform(0, 7), rng.uniform(-500, 500), rng.uniform(-500, 500)
        c, s = math.cos(angle), math.sin(angle)
        expected = [(b.axial, b.shear) for b in group_loads(group)]
        for change in (lambda x, y, _: (c * x - s * y, s * x + c * y), lambda x, y, _: (-x, y), lambda x, y, _: (y, x),
                       lambda x, y, force: (x, y) if force else (x + dx, y + dy)):
            found = [(b.axial, b.shear) for b in group_loads(moved(group, change))]
            assert np.array(found) == pytest.approx(np.array(expected), abs=1e-5)


def test_central_force_loads_the_bolts_equally():
    rng = random.Random(4)
    for _ in range(100):
        group = random_group(rng)
        x, y = np.mean(group["positions_mm"], axis=0)
        fx, fy, fz = group["force_n"]
        group |= {"point_mm": [float(x), float(y), 0], "force_n": [fx, fy, abs(fz)]}
        same = {"size": "M16", "grade": 8.8, "stiffness_ratio": 3, "load_ratio": 0.4}
        one = design_joint(parse_bolt_input({"bolted_joint": same | {"group": group}})).result
        other = design_joint(parse_bolt_input({"bolted_joint": same | {
            "count": len(group["positions_mm"]), "axial_n": abs(fz), "shear_n": math.hypot(fx, fy)}})).result
        for name in ("mounting", "tightening_torque", "yield_safety", "fatigue_safety", "thread_pressure"):
            assert getattr(one, name) == pytest.approx(getattr(other, name), rel=1e-9), name
        for name in ("axial_max", "shear_max", "maximum", "clamp", "slip_safety"):
            assert getattr(one, name).value == pytest.approx(getattr(other, name).value, rel=1e-9), name


def results(seed, count):
    """(girdi, sonuç): rastgele tasarımların hesaplanabilenleri."""
    rng = random.Random(seed)
    for _ in range(count):
        inp = parse_bolt_input({"bolted_joint": random_joint(rng)})
        try:
            found = design_joint(inp)
        except DesignError:
            continue
        if found.result is not None:
            yield inp, found


def test_bolt_force_is_the_clamp_and_the_load():
    """Parçalar ayrılmadıkça cıvatadaki kuvvet = kalan ön gerilme + yük."""
    checked = 0
    for inp, found in results(5, 300):
        r = found.result
        if inp.group is None and inp.has_axial and r.clamp.value > 0 and r.settling_loss == 0:
            assert r.maximum.value == pytest.approx(r.clamp.value + r.axial_max.value, rel=1e-9)
            checked += 1
    assert checked > 40


def test_worst_bolt_and_level_are_found():
    """En büyük ve en küçükler, bütün cıvatalar ve iki yük ucu tek tek denenerek bulunanla aynı."""
    checked, low_end = 0, 0
    for inp, found in results(6, 300):
        r, levels = found.result, (1, inp.load_ratio)
        pairs = [(t * b.axial, abs(t) * b.shear) for b in r.loads for t in levels]
        clamps = [r.preload - (1 - r.phi_e) * f for f, _ in pairs]
        assert r.axial_max.value == max(f for f, _ in pairs) and r.shear_max.value == max(q for _, q in pairs)
        assert r.clamp.value == pytest.approx(min(clamps), rel=1e-12)
        assert r.maximum.value == max(max(0, r.mounting + r.phi_e * f, f) for f, _ in pairs)
        slips = [inp.joint_friction * inp.surfaces * max(0, clamp) / q for clamp, (_, q) in zip(clamps, pairs) if q > 1e-6]
        if slips:
            assert r.slip_safety.value == pytest.approx(min(slips), rel=1e-9)
        low_end += r.clamp.level != 1
        checked += 1
    assert checked > 200 and low_end > 5


def test_load_plane_factor_is_a_spring_model():
    """Parçaların n'lik kısmı cıvataya paralel, kalanı cıvataya seri bağlı yay: cıvataya giden pay Φe = n·Φ."""
    rng = random.Random(8)
    for _ in range(100):
        n = rng.uniform(0.05, 1)
        r = solve(f"size: M12, grade: 8.8, axial_n: 1000, load_plane_factor: {n}, grip: {{layers: [{rng.uniform(5, 90)}]}}")
        bolt, parts = r.stiffness.bolt, r.stiffness.parts
        beside, behind = parts / n, parts / max(1 - n, 1e-12)
        # 1. düğüm kuvvetin etkidiği yer, 2. düğüm cıvatayla ona seri parçanın arası; 0 sabit
        matrix = np.array([[beside + behind, -behind], [-behind, behind + bolt]])
        shares = bolt * np.linalg.solve(matrix, [1, 0])[1]
        assert r.phi_e == pytest.approx(shares, rel=1e-6)


def test_auto_preload_is_not_larger_than_needed():
    """Oturmadan sonra kalan ön gerilme binde bir azalınca en az bir ölçüt bozulur."""
    checked = 0
    for inp, found in results(9, 300):
        r = found.result
        if inp.preload.kind != "auto":
            continue
        less = replace(inp, size=r.thread.name, grade=r.grade, fatigue_limit=47,
                       preload=replace(inp.preload, kind="force_n", value=r.settling_loss + 0.999 * r.preload))
        lower = design_joint(less).result
        assert "low_preload" in codes(lower) or {"kayma", "kalan ön gerilme"} & set(names(lower))
        checked += 1
    assert checked > 60


def test_one_size_smaller_is_not_enough():
    checked = 0
    for inp, found in results(10, 700):
        if inp.size is not None or found.result.thread.name == COARSE_SIZES[0]:
            continue
        smaller = COARSE_SIZES[COARSE_SIZES.index(found.result.thread.name) - 1]
        assert design_joint(replace(inp, size=smaller, grade=found.result.grade)).status == "YETERSİZ"
        checked += 1
    assert checked > 20
