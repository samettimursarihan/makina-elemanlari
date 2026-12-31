"""Cıvata bağlantısı: ayrı bir programla bulunan değerler (bağıl 1e-5), seçim tabloları, uyarı ve notlar."""
import math
from functools import cache
from pathlib import Path

import pytest
import yaml

from bolt_sizing import design_joint, load_bolt_input, parse_bolt_input
from bolt_sizing.tables import COARSE_SIZES, THREADS, yield_strength

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "civata"

# Fiş ve Q bir cıvatadaki en büyük kuvvet; l cıvata boyu, lş dişsiz şaft; parantez içindekiler sağlanmayan koşullar,
# sondaki kodlar uyarı ve notlar. Yazılmayan büyüklük o tasarımda yoktur ya da sıfırdır.
EXPECTED_EXAMPLES = {
    "kapak": "6 deneme | M10 8.8 | Fiş 6135.923 | FM 18449.45 | Fo 3109.638 | Cz 326471.3 | CD 2108223 | AD 451.7621 | "
             "Φ 0.1340913 | Fmaks 19272.22 | Fkal 10026.66 | Ms 38371.95 | Mç 29297.95 | σv,M 413.4991 | σv 424.511 | "
             "SA 1.507617 | σg 7.093671 | SD 7.048537 | p 149.466 | l 60 lş 34 | UYGUN",
    "sac": "3 deneme | M12 8.8 | Q 4500 | FM 33750 | Fmaks 33750 | Fkal 33750 | Ms 84044.62 | Mç 64678.91 | σv,M 518.6934 | "
           "σv 518.6934 | SA 1.23387 | SK 1.5 | p 169.2148 | UYGUN | no_settling",
    "konsol": "17 deneme | M10 8.8 | Fiş 7812.5 | Q 2250 | FM 23535.89 | Cz 392494.3 | CD 2270188 | AD 389.1751 | Φ 0.1474056 | "
              "Fmaks 24687.5 | Fkal 16875 | Ms 48950.96 | Mç 37375.3 | σv,M 527.4994 | σv 542.9251 | SA 1.1788 | SK 1.5 | "
              "p 191.4643 | l 50 lş 24 | UYGUN | no_settling",
    "uzar": "M12 10.9 | Fiş 14000 | FM 36647.74 | Fo 1383.814 | Cz 199342.9 | CD 1307801 | AD 435.9337 | Φ 0.1322653 | "
            "Fmaks 38499.45 | Fkal 23115.64 | Ms 75000 | Mç 54192.65 | σv,M 737.5252 | σv 760.4774 | SA 1.183467 | σg 14.55356 | "
            "SD 4.122703 | p 193.0275 | UYGUN",
    "contali": "M16 8.8 | Fiş 9424.778 | FM 60159.72 | Cz 1339054 | CD 871431 | AD 536.3407 | Φ 0.6057739 | Fmaks 65869 | "
               "Fkal 56444.22 | Ms 185604.7 | Mç 146303 | σv,M 478.6792 | σv 508.3794 | SA 1.258902 | σg 18.22121 | SD 2.744055 | "
               "p 109.7424 | l 50 lş 12 | UYGUN | no_settling",
}

CASES = {
    "G1": ("size: M12, grade: 10.9, group: {positions_mm: [[0, 0], [90, 0], [160, 40], [90, 120], [0, 120]], "
           "force_n: [4000, -7000, 9000], point_mm: [120, 30, 150]}, load_ratio: -0.4, stiffness_ratio: 4, "
           "joint: {friction: 0.18, surfaces: 2}, min_clamp_n: 2000",
           "M12 10.9 | Fiş 5445.387 | Q 2221.35 | FM 13613.47 | Φ 0.2 | Fmaks 14702.55 | Fkal 9257.158 | Ms 33900.41 | "
           "Mç 26089.01 | σv,M 209.2212 | σv 219.3552 | SA 4.102935 | σg 9.047219 | SD 6.631872 | SK 1.655752 | p 73.71522 | "
           "UYGUN | no_settling"),
    "G2": ("size: M16, grade: 8.8, group: {positions_mm: [[10, -70], [10, 0], [10, 110]], force_n: [0, -12000, 0], "
           "point_mm: [10, 40, 90]}, grip: {layers: [30]}, joint: {friction: 0.2}, preload: {force_n: 45000}",
           "M16 8.8 | Fiş 6340.081 | Q 4000 | FM 45000 | Cz 1137702 | CD 4143728 | AD 591.9612 | Φ 0.2154156 | Fmaks 46365.75 | "
           "Fkal 40025.67 | Ms 147756.6 | Mç 118247.7 | σv,M 365.4449 | σv 372.3359 | SA 1.718878 | SK 2.001284 | p 125.2681 | "
           "l 50 lş 12 | UYGUN | no_settling"),
    "G3": ("size: M10, grade: 8.8, group: {positions_mm: [[0, 0], [60, 0]], force_n: [0, 0, -20000], point_mm: [30, 0, 0]}, "
           "stiffness_ratio: 1, preload: {force_n: 4000}",
           "M10 8.8 | Fiş -10000 | FM 4000 | Φ 0.5 | Fmaks 0 | Fkal 9000 | Ms 8319.371 | Mç 6352.051 | σv,M 89.6502 | "
           "σv 89.6502 | SA 7.138858 | p 31.02207 | UYGUN | no_settling | unloaded_bolt"),
    "B1": ("size: M10, grade: 8.8, axial_n: 24000, count: 4, grip: {layers: [12, 18], outer_diameter_mm: 14}, "
           "settling: {roughness_um: 9.99}, preload: {load_multiple: 3}",
           "M10 8.8 | Fiş 6000 | FM 18000 | Fo 2074.772 | Cz 464339 | CD 412334 | AD 58.90486 | Φ 0.5296604 | Fmaks 21177.96 | "
           "Fkal 13103.19 | Ms 37437.17 | Mç 28584.23 | σv,M 403.4259 | σv 446.9587 | SA 1.4319 | p 164.246 | l 45 lş 19 | UYGUN"),
    "B2": ("size: M10, grade: 8.8, axial_n: 12000, load_ratio: 0, grip: {layers: [12, 18], outer_diameter_mm: 25}, "
           "preload: {force_n: 7000}",
           "M10 8.8 | Fiş 12000 | FM 7000 | Cz 464339 | CD 1582362 | AD 226.0517 | Φ 0.226872 | Fmaks 12000 | Fkal -2277.536 | "
           "Ms 14558.9 | Mç 11116.09 | σv,M 156.8878 | σv 229.9137 | SA 2.783654 | σg 43.10826 | SD 1.15987 | p 93.0662 | "
           "l 45 lş 19 | YETERSİZ | (yorulma) | (kalan ön gerilme) | no_settling | low_preload"),
    "B3": ("size: M12, grade: 8.8, shear_n: 20000, count: 2, joint: {friction: 0.15, surfaces: 2}, preload: {force_n: 40000}",
           "M12 8.8 | Q 10000 | FM 40000 | Fmaks 40000 | Fkal 40000 | Ms 99608.44 | Mç 76656.49 | σv,M 614.7477 | σv 614.7477 | "
           "SA 1.041077 | SK 1.2 | p 200.5509 | YETERSİZ | (akma) | (kayma) | no_settling"),
    "B4": ("size: M8, grade: 5.8, axial_n: 6000, stiffness_ratio: 5, load_plane_factor: 0.5, preload: {yield_ratio: 0.8}",
           "M8 5.8 | Fiş 6000 | FM 11713.85 | Φ 0.1666667 | Fmaks 12213.85 | Fkal 6213.85 | Ms 19555.04 | Mç 14753.98 | "
           "σv,M 418.2636 | σv 428.8039 | SA 0.9328274 | p 146.8612 | YETERSİZ | (akma) | no_settling | low_preload"),
    "B5": ("size: M20, grade: 8.8, axial_n: 60000, load_ratio: -1, stiffness_ratio: 1.5, preload: {force_n: 80000}",
           "M20 8.8 | Fiş 60000 | FM 80000 | Φ 0.4 | Fmaks 104000 | Fkal 44000 | Ms 328346.4 | Mç 262770.8 | σv,M 415.7864 | "
           "σv 496.5597 | SA 1.288868 | σg 98.04163 | SD 0.40799 | p 184.9278 | YETERSİZ | (yorulma) | no_settling | low_preload"),
    "B6": ("size: M42, grade: 10.9, axial_n: 90000, grip: {layers: [[60, 70000]]}, tapped: {depth_mm: 55, material: Çelik 360}",
           "M42 10.9 | Fiş 90000 | FM 225000 | Cz 4170147 | CD 4167969 | AD 3572.545 | Φ 0.5001306 | Fmaks 270011.8 | "
           "Fkal 180011.8 | Ms 1920727 | Mç 1588756 | σv,M 251.733 | σv 284.7867 | SA 3.16026 | p 73.87273 | l 120 lş 30 | "
           "YETERSİZ | (vidalama derinliği) | no_settling"),
    "B7": ("size: M12x1.25, grade: 12.9, axial_n: 20000, shear_n: 3000, grip: {layers: [15], gasket: {thickness_mm: 1.5, "
           "modulus_mpa: 20000, area_mm2: 400}}, tapped: {depth_mm: 15, material: Çelik 800}, settling: {roughness_um: 40}, "
           "thread_pressure_mpa: 300",
           "M12x1.25 12.9 | Fiş 20000 | Q 3000 | FM 82525.18 | Fo 12525.18 | Cz 1180547 | CD 2126383 | AD 252.5922 | "
           "Φ 0.3569919 | Fmaks 89665.01 | Fkal 57139.84 | Ms 200956.3 | Mç 167134.3 | σv,M 1121.489 | σv 1184.389 | "
           "SA 0.9118625 | SK 2.856992 | p 314.0153 | l 35 lş 5 | YETERSİZ | (akma) | (diş basıncı) | engagement_table"),
    "B8": ("size: M10, grade: 8.8, axial_n: 5000, grip: {layers: [40], hole_mm: 10.5, bearing_diameter_mm: 16}, "
           "bolt: {length_mm: 48}, preload: {torque_nm: 40}, thread_pressure_mpa: 120",
           "M10 8.8 | Fiş 5000 | FM 19232.22 | Cz 336373.6 | CD 2612036 | AD 497.5306 | Φ 0.1140865 | Fmaks 19802.66 | "
           "Fkal 14802.66 | Ms 40000 | Mç 30541.01 | σv,M 431.0432 | σv 438.6557 | SA 1.459003 | p 153.5798 | l 48 lş 22 | "
           "YETERSİZ | (cıvata boyu) | (diş basıncı) | nonstandard_length | no_settling"),
    "B9": ("size: M3, grade: 8.8, axial_n: 300, grip: {layers: [67]}",
           "M3 8.8 | Fiş 300 | FM 750 | Cz 14026.17 | CD 375286.4 | AD 119.7342 | Φ 0.03602806 | Fmaks 760.8084 | Fkal 460.8084 | "
           "Ms 472.11 | Mç 349.1498 | σv,M 196.6943 | σv 198.3274 | SA 3.226988 | p 69.5971 | l 80 lş 0 | UYGUN | full_thread | "
           "no_settling"),
    "B10": ("size: M36, grade: 8.8, axial_n: 80000, load_ratio: 0.2, grip: {layers: [260, 260]}, fatigue_limit_mpa: 38",
            "M36 8.8 | Fiş 80000 | FM 200000 | Cz 396023.1 | CD 4792898 | AD 11868.13 | Φ 0.07632089 | Fmaks 206105.7 | "
            "Fkal 126105.7 | Ms 1466555 | Mç 1204256 | σv,M 308.0606 | σv 314.0358 | SA 2.037984 | σg 2.990277 | SD 12.70785 | "
            "p 117.0599 | l 559 lş 462 | UYGUN | nonstandard_length | no_settling"),
    "B11": ("size: M12, grade: 8.8, axial_n: 8000, grip: {layers: [50], stiffness_n_mm: 1500000}, "
            "bolt: {segments_mm: [[12, 30], [9.853, 18]], modulus_mpa: 200000}, preload: {force_n: 15000}",
            "M12 8.8 | Fiş 8000 | FM 15000 | Cz 398938.1 | CD 1500000 | Φ 0.2100848 | Fmaks 16680.68 | Fkal 8680.679 | "
            "Ms 37353.16 | Mç 28746.18 | σv,M 260.1176 | σv 277.1637 | SA 2.309105 | p 83.63314 | UYGUN | segment_sum | thread_segment | "
            "no_settling | low_preload"),
    "B12": ("size: M3, grade: 8.8, friction: 0.05, preload: {force_n: 1500}",
            "M3 8.8 | FM 1500 | Fmaks 1500 | Fkal 1500 | Ms 393.5078 | Mç 153.9768 | σv,M 324.6135 | σv 324.6135 | SA 1.971576 | "
            "p 137.2167 | UYGUN | no_settling | not_self_locking"),
    "B13": ("size: M12, grade: 8.8, friction: [0.12, 0.16], bearing_friction_diameter_mm: 15, axial_n: 9000, "
            "grip: {layers: [30], area_mm2: 400}, load_ratio: 0.5, min_clamp_n: 30000",
            "M12 8.8 | Fiş 9000 | FM 37330.68 | Cz 637607.3 | CD 2800000 | AD 400 | Φ 0.18548 | Fmaks 39000 | Fkal 30000 | "
            "Ms 83565.13 | Mç 62370.04 | σv,M 539.4161 | σv 555.8014 | SA 1.15149 | σg 4.952652 | SD 10.0956 | p 195.5371 | "
            "l 45 lş 15 | UYGUN | no_settling"),
    "S1": ("axial_n: 9000, grip: {layers: [30], outer_diameter_mm: 12}, load_ratio: 0", "21 deneme | seçim yok | YETERSİZ"),
    "S2": ("size: M8, shear_n: 30000, joint: {friction: 0.15}", "3 deneme | seçim yok | YETERSİZ"),
    "S3": ("size: M20, axial_n: 70000, load_ratio: 0, stiffness_ratio: 4, joint: {friction: 0.1}, shear_n: 5000",
           "3 deneme | M20 12.9 | Fiş 70000 | Q 5000 | FM 175000 | Φ 0.2 | Fmaks 189000 | Fkal 119000 | Ms 718257.7 | "
           "Mç 574811.2 | σv,M 909.5327 | σv 955.1391 | SA 1.130725 | σg 28.59547 | SD 1.748528 | SK 2.38 | p 336.0707 | UYGUN | "
           "no_settling"),
    "S4": ("grade: 5.6, axial_n: 20000, count: 2, grip: {layers: [[25, 110000]]}, tapped: {depth_mm: 20, material: GG25}",
           "9 deneme | M16 5.6 | Fiş 10000 | FM 25000 | Cz 1314846 | CD 2297287 | AD 522.1107 | Φ 0.3640081 | Fmaks 28640.08 | "
           "Fkal 18640.08 | Ms 82087.02 | Mç 65693.14 | σv,M 203.0249 | σv 221.7529 | SA 1.352857 | p 57.2597 | l 45 lş 7 | "
           "UYGUN | no_settling"),
    "S5": ("grade: 12.9, axial_n: 30000, load_ratio: 0, stiffness_ratio: 5, preload: {torque_nm: 150}",
           "7 deneme | M12 12.9 | Fiş 30000 | FM 60235.86 | Φ 0.1666667 | Fmaks 65235.86 | Fkal 35235.86 | Ms 150000 | "
           "Mç 115436.7 | σv,M 925.7464 | σv 972.2972 | SA 1.110772 | σg 29.66869 | SD 2.022334 | p 327.0778 | UYGUN | "
           "no_settling | low_preload"),
}
EXPECTED = EXPECTED_EXAMPLES | {name: expected for name, (_, expected) in CASES.items()}

# kalite → denenen ölçüler sırayla: (ilk, son, neden)
SELECTION = {
    "kapak": {"8.8": [("M3", "M3", "yorulma dayanımı tabloda yok"), ("M4", "M8", "akma"), ("M10", "M10", "")]},
    "sac": {grade: [("M12", "M12", "")] for grade in ("8.8", "10.9", "12.9")},
    "konsol": {"8.8": [("M3", "M8", "akma"), ("M10", "M10", "")], "10.9": [("M3", "M8", "akma"), ("M10", "M10", "")],
               "12.9": [("M3", "M6", "akma"), ("M8", "M8", "")]},
    "S1": {"8.8": [("M3", "M3", "yorulma dayanımı tabloda yok"), ("M4", "M10", "akma, yorulma"),
                   ("M12", "M12", "delik parçaya sığmıyor")],
           "10.9": [("M3", "M3", "yorulma dayanımı tabloda yok"), ("M4", "M8", "akma, yorulma"), ("M10", "M10", "yorulma"),
                    ("M12", "M12", "delik parçaya sığmıyor")],
           "12.9": [("M3", "M3", "yorulma dayanımı tabloda yok"), ("M4", "M6", "akma, yorulma"), ("M8", "M10", "yorulma"),
                    ("M12", "M12", "delik parçaya sığmıyor")]},
    "S2": {grade: [("M8", "M8", "akma")] for grade in ("8.8", "10.9", "12.9")},
    "S3": {"8.8": [("M20", "M20", "akma, yorulma")], "10.9": [("M20", "M20", "akma")], "12.9": [("M20", "M20", "")]},
    "S4": {"5.6": [("M3", "M14", "akma"), ("M16", "M16", "")]},
    "S5": {"12.9": [("M3", "M3", "yorulma dayanımı tabloda yok"), ("M4", "M10", "akma, yorulma"), ("M12", "M12", "")]},
}

GROUPS = {
    "G1": [(-1182.397, 943.713), (-1328.738, 1612.885), (766.702, 2221.350), (5299.046, 2038.181), (5445.387, 1563.131)],
    "G2": [(-5465.587, 4000), (-874.494, 4000), (6340.081, 4000)],
}

READ = {
    "Fiş": lambda r: r.axial_max.value, "Q": lambda r: r.shear_max.value, "FM": lambda r: r.mounting,
    "Fo": lambda r: r.settling_loss, "Cz": lambda r: r.stiffness.bolt, "CD": lambda r: r.stiffness.parts,
    "AD": lambda r: r.stiffness.area, "Φ": lambda r: r.stiffness.phi, "Fmaks": lambda r: r.maximum.value,
    "Fkal": lambda r: r.clamp.value, "Ms": lambda r: r.tightening_torque, "Mç": lambda r: r.loosening_torque,
    "σv,M": lambda r: r.mounting_equivalent, "σv": lambda r: r.equivalent, "SA": lambda r: r.yield_safety,
    "σg": lambda r: r.amplitude and r.amplitude.value, "SD": lambda r: r.fatigue_safety,
    "SK": lambda r: r.slip_safety and r.slip_safety.value, "p": lambda r: r.thread_pressure,
    "l": lambda r: r.stiffness.bolt_length, "lş": lambda r: r.stiffness.shank,
}


@cache
def design(name):
    if name in EXPECTED_EXAMPLES:
        return design_joint(load_bolt_input(EXAMPLES / f"{name}.yaml"))
    return design_joint(parse_bolt_input({"bolted_joint": yaml.safe_load(f"{{{CASES[name][0]}}}")}))


def test_every_example_is_checked():
    assert {path.stem for path in EXAMPLES.glob("*.yaml")} == set(EXPECTED_EXAMPLES)


@pytest.mark.parametrize("name", EXPECTED)
def test_expected_values(name):
    """Yazılan bütün değerler, karar, sağlanmayan koşullar ve tam olarak yazılan uyarı ve notlar."""
    items, d = EXPECTED[name].split(" | "), design(name)
    r = d.result
    assert len(d.candidates) == (int(items.pop(0).split()[0]) if items[0].endswith("deneme") else 0)
    if items[0] == "seçim yok":
        assert r is None and d.status == items[1]
        return
    assert f"{r.thread.name} {r.grade}" == items.pop(0)
    at = next(i for i, item in enumerate(items) if item in ("UYGUN", "YETERSİZ"))
    assert d.status == r.status == items[at]
    words = " ".join(items[:at]).split()
    expected = dict(zip(words[::2], map(float, words[1::2])))
    found = {key: read(r) or 0 for key, read in READ.items()}
    assert found == pytest.approx({key: expected.get(key, 0) for key in READ}, rel=1e-5, abs=1e-9)
    failed = {item[1:-1] for item in items[at:] if item.startswith("(")}
    assert {failure.partition(":")[0] for failure in r.failures} == failed
    assert sorted(n.code for n in r.notices) == sorted(item for item in items[at + 1:] if not item.startswith("("))


@pytest.mark.parametrize("name", SELECTION)
def test_selection_table(name):
    """Her kalitede denenen ölçüler sırayla ve nedenleriyle; ilk uygun ölçüde durulur, seçilen ilk kalitenin ölçüsüdür."""
    d = design(name)
    expected = [(size, grade, reason) for grade, rows in SELECTION[name].items() for first, last, reason in rows
                for size in COARSE_SIZES[COARSE_SIZES.index(first):COARSE_SIZES.index(last) + 1]]
    assert [(c.size, c.grade, c.reason) for c in d.candidates] == expected
    assert [c.ok for c in d.candidates] == [not reason for *_, reason in expected]
    chosen = next((c.result for c in d.candidates if c.ok), None)
    assert d.result is chosen


@pytest.mark.parametrize("name", GROUPS)
def test_group_bolts(name):
    assert [(load.axial, load.shear) for load in design(name).result.loads] == [pytest.approx(pair, rel=1e-5, abs=1e-3)
                                                                               for pair in GROUPS[name]]


# ------------------------------------------------------------------ yalnız yazılan değerlere bakılanlar

THREAD_PART = "size: M12, grade: 8.8, preload: {torque_nm: 90}, grip: {layers: [40]}, bolt: "
PARTIAL = {
    # şaftın dişli kısmı: d3 yazılınca gerilmede As, sayı yazılınca o çap kullanılır
    "boy verilmiş": (THREAD_PART + "{length_mm: 60}", "Cz 529754.9 | SA 1.152223 | UYGUN"),
    "d3 parçası": (THREAD_PART + "{segments_mm: [[12, 30], [d3, 10]]}", "Cz 529754.9 | SA 1.152223 | UYGUN"),
    "d3 sayıyla": (THREAD_PART + "{segments_mm: [[12, 30], [9.853, 10]]}",
                   "Cz 529754.9 | SA 1.021163 | YETERSİZ | (akma) | thread_segment"),
    "yalnız d3": (THREAD_PART + "{segments_mm: [[d3, 40]]}", "Cz 400300.5 | SA 1.152223 | UYGUN"),
    # x ekseni boyunca ve eğik bir doğru üzerindeki gruplar
    "doğru": ("size: M12, grade: 8.8, stiffness_ratio: 4, preload: {force_n: 40000}, group: {positions_mm: [[0, 20], [60, 20], "
              "[180, 20]], force_n: [1500, 0, 6000], point_mm: [150, 20, 40]}",
              "Fiş 4142.857 | Q 500 | FM 40000 | Fkal 36685.71 | SA 1.028324 | SK 11.00571 | YETERSİZ | (akma)"),
    "eğik doğru": ("size: M12, grade: 8.8, stiffness_ratio: 4, preload: {force_n: 40000}, group: {positions_mm: [[0, 0], [30, 40], "
                   "[90, 120]], force_n: [600, 800, 5000], point_mm: [60, 80, 50]}",
                   "Fiş 2500 | Q 333.3333 | FM 40000 | Fkal 38000 | SA 1.033356 | SK 17.1 | YETERSİZ | (akma)"),
    # kaymayı eksi uçtaki yük belirliyor: |t|
    "eksi uçta kayma": ("size: M12, grade: 10.9, group: {positions_mm: [[-50, -50], [50, -50], [-50, 50], [50, 50]], force_n: [6000, 0, "
                        "-16000], point_mm: [0, 0, 0]}, load_ratio: -1, stiffness_ratio: 4, joint: {friction: 0.2}",
                        "Fiş 4000 | Q 1500 | FM 14450 | Fkal 11250 | SA 3.921773 | SD 6.319795 | SK 1.5 | UYGUN"),
    "Fkal tam 0": ("size: M12, grade: 8.8, axial_n: 20000, load_plane_factor: 0, stiffness_ratio: 4, preload: {load_multiple: 1}",
                   "Fiş 20000 | FM 20000 | Fkal 0 | SA 2.082155 | YETERSİZ | (kalan ön gerilme) | low_preload"),
    "R ucunda boşalan": ("size: M12, grade: 10.9, axial_n: 30000, load_ratio: -1, stiffness_ratio: 0.25, preload: {force_n: 20000}, "
                         "fatigue_limit_mpa: 60",
                         "Fiş 30000 | FM 20000 | Fkal 14000 | SA 1.614355 | SD 0.2298107 | YETERSİZ | (yorulma) | unloaded_bolt | "
                         "low_preload"),
    # DA dw'den biraz küçük: ilk bağıntı (ikincisi 71,15161 verirdi)
    "DA < dw": ("size: M10, grade: 8.8, axial_n: 5000, grip: {layers: [30], outer_diameter_mm: 14.55}", "AD 71.23758 | UYGUN"),
    "cıvatanın E'si": ("size: M10, grade: 8.8, axial_n: 5000, grip: {layers: [30]}, bolt: {modulus_mpa: 105000}",
                       "Cz 232169.5 | Φ 0.08790123 | UYGUN"),
}
PARTIAL_GROUPS = {"doğru": (285.714, 1571.429, 4142.857), "eğik doğru": (1000.0, 1500.0, 2500.0)}


def partial(name):
    return design_joint(parse_bolt_input({"bolted_joint": yaml.safe_load(f"{{{PARTIAL[name][0]}}}")})).result


@pytest.mark.parametrize("name", PARTIAL)
def test_partial_values(name):
    """Yazılan değerler, karar, sağlanmayan koşullar ve oturma dışındaki bütün uyarı ve notlar."""
    items, r = PARTIAL[name][1].split(" | "), partial(name)
    at = next(i for i, item in enumerate(items) if item in ("UYGUN", "YETERSİZ"))
    expected = {key: float(value) for key, value in (item.split() for item in items[:at])}
    assert {key: READ[key](r) for key in expected} == pytest.approx(expected, rel=1e-5, abs=1e-9)
    assert r.status == items[at] and [f"({f.partition(':')[0]})" for f in r.failures] == [i for i in items[at:] if i[0] == "("]
    assert {n.code for n in r.notices} - {"no_settling"} == {item for item in items[at + 1:] if item[0] != "("}


@pytest.mark.parametrize("name", PARTIAL_GROUPS)
def test_bolts_of_a_line(name):
    assert [load.axial for load in partial(name).loads] == pytest.approx(PARTIAL_GROUPS[name], rel=1e-5, abs=1e-3)


def test_thread_part_keeps_the_waisted_example():
    """Uzar cıvatada d3 yazmakla 9,853 yazmak aynı sonucu verir: en ince kesit zaten şaftta."""
    data = yaml.safe_load((EXAMPLES / "uzar.yaml").read_text(encoding="utf-8"))
    assert data["bolted_joint"]["bolt"]["segments_mm"][1] == ["d3", 18]
    data["bolted_joint"]["bolt"]["segments_mm"][1][0] = 9.853
    assert design_joint(parse_bolt_input(data)).result == design("uzar").result


# ad: P, d2, d3, H1, As, dw, dh, m
THREAD_TABLE = """
M3 0.5 2.675 2.387 0.271 5.031 4.57 3.4 2.4
M4 0.7 3.545 3.141 0.379 8.777 5.88 4.5 3.2
M5 0.8 4.480 4.019 0.433 14.183 6.88 5.5 4.7
M6 1 5.350 4.773 0.541 20.121 8.88 6.6 5.2
M8 1.25 7.188 6.466 0.677 36.606 11.63 9 6.8
M10 1.5 9.026 8.160 0.812 57.994 14.63 11 8.4
M12 1.75 10.863 9.853 0.947 84.264 16.63 13.5 10.8
M14 2 12.701 11.546 1.083 115.437 19.64 15.5 12.8
M16 2 14.701 13.546 1.083 156.666 22.49 17.5 14.8
M20 2.5 18.376 16.933 1.353 244.794 28.19 22 18
M24 3 22.051 20.319 1.624 352.490 33.61 26 21.5
M30 3.5 27.727 25.706 1.894 560.595 42.75 33 25.6
M36 4 33.402 31.093 2.165 816.737 51.11 39 31
M42 4.5 39.077 36.479 2.436 1120.902 59.95 45 34
M48 5 44.752 41.866 2.706 1473.147 69.45 52 38
M8x1 1 7.350 6.773 0.541 39.164 11.63 9 6.8
M10x1.25 1.25 9.188 8.466 0.677 61.195 14.63 11 8.4
M12x1.25 1.25 11.188 10.466 0.677 92.067 16.63 13.5 10.8
M16x1.5 1.5 15.026 14.160 0.812 167.255 22.49 17.5 14.8
M20x1.5 1.5 19.026 18.160 0.812 271.512 28.19 22 18
M24x2 2 22.701 21.546 1.083 384.413 33.61 26 21.5
M30x2 2 28.701 27.546 1.083 621.196 42.75 33 25.6
M36x3 3 34.051 32.319 1.624 864.915 51.11 39 31
M42x3 3 40.051 38.319 1.624 1205.951 59.95 45 34
M48x3 3 46.051 44.319 1.624 1603.535 69.45 52 38
"""


def test_thread_table():
    rows = [line.split() for line in THREAD_TABLE.split("\n") if line]
    assert [name for name, *_ in rows] == list(THREADS)
    for name, *numbers in rows:
        t = THREADS[name]
        assert (t.pitch, t.d2, t.d3, t.h1, round(t.area, 3), t.head, t.hole, t.nut) == tuple(map(float, numbers)), name
        assert t.d == float(name[1:].split("x")[0]) and math.isclose(t.ds, (t.d2 + t.d3) / 2)


@pytest.mark.parametrize("grade, expected", [
    ("3.6", 180), ("4.6", 240), ("4.8", 320), ("5.6", 300), ("5.8", 400), ("6.6", 360), ("6.8", 480), ("6.9", 540), ("8.8", 640),
    ("10.9", 900), ("12.9", 1080)])
def test_yield_strength(grade, expected):
    assert yield_strength(grade) == expected
