"""Cıvata bağlantısının tasarım dosyası: varsayılanlar, yazım biçimleri, aralıklar ve hata iletileri."""
import math
from pathlib import Path

import pytest
import yaml

from bolt_sizing import load_bolt_input, parse_bolt_input
from bolt_sizing.input_loader import BLOCKS, FIELDS
from bolt_sizing.models import BoltBody, Gasket, GroupInput, JointInput, Layer, Preload, Settling, Tapped
from shaft_sizing.input_loader import InputError

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "civata"
GROUP = {"positions_mm": [[0, 0], [60, 0]], "force_n": [0, 0, 100], "point_mm": [30, 0, 0]}
GRIP = {"layers": [20, 25]}
AXIAL = {"axial_n": 1000, "stiffness_ratio": 4}
SHEAR = {"shear_n": 1000}
SIZED = SHEAR | {"size": "M10", "grip": GRIP}


def parse(**joint):
    return parse_bolt_input({"bolted_joint": joint})


def error(joint):
    with pytest.raises(InputError) as info:
        parse(**joint)
    return str(info.value)


def test_defaults():
    inp = parse(**SHEAR)
    assert inp == JointInput(shear=1000.0, given=frozenset({"shear_n"}))
    assert (inp.size, inp.grade, inp.count, inp.load_ratio, inp.load_plane_factor) == (None, None, 1, 1, 1)
    assert (inp.thread_friction, inp.head_friction, inp.joint_friction, inp.surfaces) == (0.15, 0.15, 0.15, 1)
    assert (inp.min_clamp, inp.yield_safety, inp.fatigue_safety, inp.slip_safety) == (0, 1.1, 1.5, 1.5)
    assert inp.preload == Preload("auto") and inp.bolt.modulus == 210000
    assert inp.settling is inp.fatigue_limit is inp.thread_pressure is inp.tapped is inp.bearing_friction_diameter is None


def test_every_field_reaches_the_model():
    inp = parse(size="m12X1.25", grade=10.9, count=6, pressure={"pressure_bar": 20, "diameter_mm": 100}, shear_n=50, load_ratio=-0.5,
                grip={"layers": [10, [12.5, 70000]], "gasket": {"thickness_mm": 2, "modulus_mpa": 1500, "area_mm2": 300},
                      "outer_diameter_mm": 40, "hole_mm": 13, "bearing_diameter_mm": 18},
                load_plane_factor=0.5, bolt={"length_mm": 45, "modulus_mpa": 200000}, tapped={"depth_mm": 20, "material": "celik 500"},
                friction=[0.1, 0.12], bearing_friction_diameter_mm=16, joint={"friction": 0.2, "surfaces": 2},
                preload={"torque_nm": 75}, settling={"roughness_um": 25}, min_clamp_n=100,
                safety={"yield": 1.2, "fatigue": 2, "slip": 1.8}, fatigue_limit_mpa=45, thread_pressure_mpa=200)
    assert (inp.size, inp.grade, inp.count, inp.shear, inp.load_ratio, inp.load_plane_factor) == ("M12x1.25", "10.9", 6, 50, -0.5, 0.5)
    assert inp.pressure == (20, 100) and inp.axial == pytest.approx(2 * math.pi / 4 * 100 ** 2)
    assert inp.grip.layers == (Layer(10.0), Layer(12.5, 70000.0, given=True)) and inp.grip.gasket == Gasket(2, 1500, 300)
    assert (inp.grip.outer_diameter, inp.grip.hole, inp.grip.bearing_diameter) == (40, 13, 18)
    assert (inp.grip.length, inp.grip.parts) == (24.5, 3)
    assert inp.bolt == BoltBody(None, 45, 200000) and inp.tapped == Tapped(20, "Çelik 500")
    assert (inp.thread_friction, inp.head_friction, inp.bearing_friction_diameter) == (0.1, 0.12, 16)
    assert (inp.joint_friction, inp.surfaces) == (0.2, 2) and inp.preload == Preload("torque_nm", 75000)
    assert inp.settling == Settling(roughness=25) and inp.min_clamp == 100
    assert (inp.yield_safety, inp.fatigue_safety, inp.slip_safety) == (1.2, 2, 1.8)
    assert (inp.fatigue_limit, inp.thread_pressure) == (45, 200)
    assert {"grip.hole_mm", "safety.slip", "pressure", "friction"} <= inp.given


def test_group_reaches_the_model():
    inp = parse(group=GROUP, stiffness_ratio=3)
    assert inp.group == GroupInput(((0, 0), (60, 0)), (0, 0, 100), (30, 0, 0)) and inp.count == 2


@pytest.mark.parametrize("written, grade", [(8.8, "8.8"), ("8.8", "8.8"), (12.9, "12.9"), ("AUTO", None), ("auto", None)])
def test_grade_may_be_a_number_or_a_text(written, grade):
    assert parse(**SHEAR, grade=written).grade == grade


@pytest.mark.parametrize("written, preload", [
    ("auto", Preload()), ({"force_n": 5}, Preload("force_n", 5)), ({"torque_nm": 5}, Preload("torque_nm", 5000)),
    ({"yield_ratio": 0.7}, Preload("yield_ratio", 0.7)), ({"load_multiple": 3}, Preload("load_multiple", 3))])
def test_preload(written, preload):
    assert parse(**AXIAL, preload=written).preload == preload


def test_other_ways_of_the_grip_and_the_bolt():
    assert parse(**SIZED | {"grip": GRIP | {"area_mm2": 400}}).grip.area == 400
    assert parse(**SIZED | {"grip": GRIP | {"stiffness_n_mm": 1e6}}).grip.stiffness == 1e6
    assert parse(**SIZED, bolt={"segments_mm": [[9, 30], [8.16, 15]]}).bolt.segments == ((9, 30), (8.16, 15))
    for word in ("d3", "D3", " d3 "):
        assert parse(**SIZED, bolt={"segments_mm": [[9, 30], [word, 15]]}).bolt.segments == ((9, 30), (None, 15))
    assert parse(**SIZED, settling={"um": 0}).settling == Settling(loss=0)
    assert parse(**SIZED, tapped={"depth_mm": 12}).tapped == Tapped(12, None)


def test_a_clamped_joint_needs_no_load():
    for preload in ({"force_n": 1}, {"torque_nm": 1}, {"yield_ratio": 0.7}):
        inp = parse(preload=preload)
        assert not inp.has_axial and not inp.has_shear


@pytest.mark.parametrize("force, point, axial, shear", [
    ([0, 0, 5], [0, 0, 0], True, False), ([5, 0, 0], [0, 0, 0], False, True), ([0, 5, 0], [9, 9, 0], False, True),
    ([5, 0, 0], [0, 0, 3], True, True), ([0, 5, 0], [0, 0, 3], True, True)])
def test_which_loads_a_group_gives(force, point, axial, shear):
    group = GROUP | {"force_n": force, "point_mm": point}
    inp = parse(group=group, stiffness_ratio=3)
    assert (inp.has_axial, inp.has_shear) == (axial, shear)
    if axial:
        assert "bolted_joint.grip" in error({"group": group}) and "bolted_joint.stiffness_ratio" in error({"group": group})
    else:
        assert not parse(group=group).has_axial


# ------------------------------------------------------------------ aralıklar: (alan, kabul edilenler, edilmeyenler)

RANGES = [
    ("count", [1, 200], [0, 201, 2.5]), ("axial_n", [0.1], [0, -5]), ("shear_n", [0.1], [0, -5]),
    ("pressure.pressure_bar", [0.1], [0, -1]), ("pressure.diameter_mm", [0.1], [0, -1]), ("load_ratio", [-1, 0, 1], [-1.01, 1.01]),
    ("stiffness_ratio", [0.01], [0, -1]), ("load_plane_factor", [0, 1], [-0.01, 1.01]),
    ("bolt.length_mm", [1], [0, -1]), ("bolt.modulus_mpa", [1], [0]), ("tapped.depth_mm", [1], [0, -1]),
    ("friction", [0.05, 0.5], [0.049, 0.51]), ("bearing_friction_diameter_mm", [1], [0]), ("joint.friction", [0.05, 1], [0.049, 1.01]),
    ("joint.surfaces", [1, 10], [0, 11, 1.5]), ("preload.force_n", [1], [0, -1]), ("preload.torque_nm", [1], [0]),
    ("preload.yield_ratio", [0.05, 1], [0.049, 1.01]), ("preload.load_multiple", [0.1], [0]), ("settling.um", [0], [-0.1]),
    ("settling.roughness_um", [0.1, 160], [0, 160.1]), ("min_clamp_n", [0], [-1]), ("safety.yield", [1, 10], [0.99, 10.1]),
    ("safety.fatigue", [1, 10], [0.99, 10.1]), ("safety.slip", [1, 10], [0.99, 10.1]), ("fatigue_limit_mpa", [1], [0]),
    ("thread_pressure_mpa", [1], [0]), ("grip.outer_diameter_mm", [1], [0]), ("grip.hole_mm", [10, 14], [0]),
    ("grip.bearing_diameter_mm", [12], [0]), ("grip.area_mm2", [1], [0]), ("grip.stiffness_n_mm", [1], [0]),
]


def _joint(field, value):
    """Alanın yazılabildiği en küçük tasarım."""
    block, _, name = field.rpartition(".")
    base = {"size": "M10", "axial_n": 100, "grip": dict(GRIP)}
    if field.startswith("pressure"):
        del base["axial_n"]
        return base | {"pressure": {"pressure_bar": 1, "diameter_mm": 10} | {name: value}}
    if field == "stiffness_ratio":
        del base["grip"]
    return base | ({block: base.get(block, {}) | {name: value}} if block else {name: value})


@pytest.mark.parametrize("field, good, bad", RANGES, ids=[row[0] for row in RANGES])
def test_ranges(field, good, bad):
    for value in good:
        parse(**_joint(field, value))
    for value in (*bad, "abc", True, None, float("nan"), float("inf")):
        assert f"'bolted_joint.{field}'" in error(_joint(field, value)), value


# ------------------------------------------------------------------ hatalar: (alanlar, iletide geçmesi gerekenler)

ERRORS = [
    ({}, ["Bağlantıda yük yok", "'bolted_joint.preload'", "force_n, torque_nm ya da yield_ratio", "shear_n"]),
    ({"preload": {"load_multiple": 2}}, ["Bağlantıda yük yok"]),
    ({"preload": {"force_n": 5}, "load_ratio": 0}, ["'bolted_joint.load_ratio' yalnız yük varken"]),
    ({"preload": {"force_n": 5}, "min_clamp_n": 0}, ["'bolted_joint.min_clamp_n' yalnız yük varken"]),
    ({"preload": {"force_n": 5}, "load_plane_factor": 1}, ["'bolted_joint.load_plane_factor' yalnız yük varken"]),
    ({"axial_n": 5}, ["'bolted_joint.grip'", "'bolted_joint.stiffness_ratio'"]),
    ({"pressure": {"pressure_bar": 1, "diameter_mm": 10}}, ["'bolted_joint.grip'", "'bolted_joint.stiffness_ratio'"]),
    (SHEAR | {"size": "M7"}, ["Bilinmeyen ölçü ('bolted_joint.size'): 'M7'", "M8x1", "auto"]),
    (SHEAR | {"size": 10}, ["Bilinmeyen ölçü ('bolted_joint.size'): 10"]),
    (SHEAR | {"grade": 9.8}, ["Bilinmeyen kalite ('bolted_joint.grade'): '9.8'", "12.9"]),
    (SHEAR | {"grade": True}, ["Bilinmeyen kalite ('bolted_joint.grade')"]),
    (SHEAR | {"tapped": {"depth_mm": 5, "material": "Bakır"}}, ["Bilinmeyen malzeme ('bolted_joint.tapped.material'): 'Bakır'", "GG25"]),
    (SHEAR | {"sise": "M8"}, ["sise"]),
    (SHEAR | {"grip": GRIP | {"da": 5}}, ["da", "bolted_joint.grip"]),
    (SHEAR | {"grip": {"hole_mm": 5}}, ["bolted_joint.grip", "layers"]),
    (SHEAR | {"grip": {"layers": []}}, ["'bolted_joint.grip.layers' 1…10 öğeli"]),
    (SHEAR | {"grip": {"layers": [1] * 11}}, ["'bolted_joint.grip.layers' 1…10 öğeli"]),
    (SHEAR | {"grip": {"layers": 20}}, ["'bolted_joint.grip.layers' 1…10 öğeli"]),
    (SHEAR | {"grip": {"layers": [20, -1]}}, ["'bolted_joint.grip.layers[2]'", "sıfırdan büyük"]),
    (SHEAR | {"grip": {"layers": [[20, 0]]}}, ["'bolted_joint.grip.layers[1][2]'", "sıfırdan büyük"]),
    (SHEAR | {"grip": {"layers": [[20, 1, 2]]}}, ["'bolted_joint.grip.layers[1]'", "[kalınlık, E]"]),
    (SHEAR | {"grip": GRIP | {"gasket": {"thickness_mm": 2, "modulus_mpa": 5}}}, ["bolted_joint.grip.gasket", "area_mm2"]),
    (SHEAR | {"grip": GRIP | {"gasket": {"thickness_mm": 2, "modulus_mpa": 0, "area_mm2": 5}}},
     ["'bolted_joint.grip.gasket.modulus_mpa'", "sıfırdan büyük"]),
    (SHEAR | {"grip": GRIP | {"area_mm2": 5, "outer_diameter_mm": 50}},
     ["'bolted_joint.grip.outer_diameter_mm' ile 'bolted_joint.grip.area_mm2' birlikte verilemez"]),
    (SHEAR | {"grip": GRIP | {"stiffness_n_mm": 5, "outer_diameter_mm": 50}}, ["birlikte verilemez"]),
    (SHEAR | {"grip": GRIP | {"stiffness_n_mm": 5, "area_mm2": 50}}, ["birlikte verilemez"]),
    (SHEAR | {"grip": GRIP | {"stiffness_n_mm": 5, "gasket": {"thickness_mm": 2, "modulus_mpa": 5, "area_mm2": 5}}},
     ["'bolted_joint.grip.stiffness_n_mm' ile 'bolted_joint.grip.gasket' birlikte verilemez"]),
    (SHEAR | {"grip": GRIP, "stiffness_ratio": 3}, ["'bolted_joint.grip' ile 'bolted_joint.stiffness_ratio' birlikte verilemez"]),
    (AXIAL | {"pressure": {"pressure_bar": 1, "diameter_mm": 10}},
     ["'bolted_joint.axial_n' ile 'bolted_joint.pressure' birlikte verilemez"]),
    (SHEAR | {"pressure": {"pressure_bar": 1}}, ["bolted_joint.pressure", "diameter_mm"]),
    (SHEAR | {"bolt": {"modulus_mpa": 5}}, ["'bolted_joint.bolt' yalnız 'bolted_joint.grip' ile"]),
    (SHEAR | {"settling": {"um": 5}}, ["'bolted_joint.settling' yalnız 'bolted_joint.grip' ile"]),
    (SIZED | {"settling": {}}, ["'bolted_joint.settling.um' ya da 'bolted_joint.settling.roughness_um'"]),
    (SIZED | {"settling": {"um": 5, "roughness_um": 5}}, ["yalnız biri"]),
    (SIZED | {"bolt": {"segments_mm": [[8, 20]], "length_mm": 50}},
     ["'bolted_joint.bolt.segments_mm' ile 'bolted_joint.bolt.length_mm' birlikte verilemez"]),
    (SIZED | {"bolt": {"segments_mm": []}}, ["'bolted_joint.bolt.segments_mm'", "[[çap, boy], …]"]),
    (SIZED | {"bolt": {"segments_mm": [[8, 20], [8]]}}, ["'bolted_joint.bolt.segments_mm[2]'", "[çap, boy]"]),
    (SIZED | {"bolt": {"segments_mm": [[0, 20]]}}, ["'bolted_joint.bolt.segments_mm[1][1]'", "sıfırdan büyük"]),
    (SIZED | {"bolt": {"segments_mm": [["d2", 20]]}}, ["'bolted_joint.bolt.segments_mm[1][1]'", "d3", "'d2'"]),
    (SIZED | {"bolt": {"segments_mm": [[8, "d3"]]}}, ["'bolted_joint.bolt.segments_mm[1][2]'"]),
    (SIZED | {"grip": GRIP | {"hole_mm": 9.9}}, ["'bolted_joint.grip.hole_mm'", "cıvatadan küçük", "dh = 9,9 mm", "d = 10 mm"]),
    (SIZED | {"bolt": {"segments_mm": [[8, 20], [11.1, 5]]}},
     ["'bolted_joint.bolt.segments_mm[2][1]'", "deliğe sığmıyor", "11,1 mm", "dh = 11 mm"]),
    (SIZED | {"grip": GRIP | {"hole_mm": 10.5}, "bolt": {"segments_mm": [[10.6, 20]]}}, ["10,6 mm", "dh = 10,5 mm"]),
    (SIZED | {"grip": GRIP | {"hole_mm": 14.63}}, ["'bolted_joint.grip.hole_mm'", "dw = 14,63 mm, dh = 14,63 mm"]),
    (SIZED | {"grip": GRIP | {"bearing_diameter_mm": 10.9}}, ["'bolted_joint.grip.bearing_diameter_mm'", "dw = 10,9 mm, dh = 11 mm"]),
    (SHEAR | {"friction": [0.1]}, ["'bolted_joint.friction'", "[dişte, baş altında]"]),
    (SHEAR | {"friction": [0.1, 0.6]}, ["'bolted_joint.friction[2]'", "0,05…0,5"]),
    (SHEAR | {"preload": {}}, ["'bolted_joint.preload'", "tam biri"]),
    (SHEAR | {"preload": {"force_n": 5, "torque_nm": 5}}, ["'bolted_joint.preload'", "tam biri", "force_n, torque_nm)"]),
    (SHEAR | {"preload": 5000}, ["'bolted_joint.preload' auto ya da {force_n}"]),
    (SHEAR | {"preload": {"kuvvet": 5}}, ["kuvvet"]),
    *((SHEAR | {"grip": GRIP | {name: 12}}, [f"'bolted_joint.grip.{name}'", "'bolted_joint.size' auto iken"])
      for name in ("hole_mm", "bearing_diameter_mm")),
    (SHEAR | {"size": "auto", "bearing_friction_diameter_mm": 12}, ["'bolted_joint.bearing_friction_diameter_mm'", "auto iken"]),
    (SHEAR | {"grip": GRIP, "bolt": {"segments_mm": [[8, 45]]}}, ["'bolted_joint.bolt.segments_mm'", "auto iken"]),
    (SHEAR | {"grip": GRIP, "bolt": {"length_mm": 60}}, ["'bolted_joint.bolt.length_mm'", "auto iken"]),
    *(({"group": GROUP, "stiffness_ratio": 2, name: value}, [f"'bolted_joint.group' ile 'bolted_joint.{name}' birlikte verilemez"])
      for name, value in (("count", 2), ("axial_n", 5), ("pressure", {"pressure_bar": 1, "diameter_mm": 5}), ("shear_n", 5))),
    ({"group": {"positions_mm": [[0, 0], [1, 0]], "force_n": [1, 0, 0]}}, ["bolted_joint.group", "point_mm"]),
    ({"group": GROUP | {"positions_mm": [[0, 0]]}}, ["'bolted_joint.group.positions_mm' 2…200 öğeli"]),
    ({"group": GROUP | {"positions_mm": [[i, 0] for i in range(201)]}}, ["2…200 öğeli", "201 öğeli"]),
    ({"group": GROUP | {"positions_mm": [[0, 0], [1]]}}, ["'bolted_joint.group.positions_mm[2]'", "[x, y]"]),
    ({"group": GROUP | {"positions_mm": [[0, 0], [1, "a"]]}}, ["'bolted_joint.group.positions_mm[2][2]'"]),
    ({"group": GROUP | {"positions_mm": [[0, 0], [5.5, 1], [0.0, 0]]}}, ["1. ve 3. cıvata aynı yerde", "positions_mm"]),
    ({"group": GROUP | {"force_n": [1, 2]}}, ["'bolted_joint.group.force_n' 3 öğeli", "[Fx, Fy, Fz]"]),
    ({"group": GROUP | {"force_n": [0, 0, 0]}}, ["'bolted_joint.group.force_n'", "üç bileşeni de 0"]),
    ({"group": GROUP | {"point_mm": [1, 2, float("inf")]}}, ["'bolted_joint.group.point_mm[3]'"]),
]


@pytest.mark.parametrize("joint, words", ERRORS, ids=range(len(ERRORS)))
def test_errors(joint, words):
    message = error(joint)
    assert all(word in message for word in words), message


def test_bolt_and_shank_may_just_fill_the_hole():
    """dh = d ve şaft çapı = dh olabilir; ince dişte de d'ye bakılır."""
    for size, hole in (("M10", 10), ("M12x1.25", 12), ("M12", 13)):
        assert parse(**SIZED | {"size": size, "grip": GRIP | {"hole_mm": hole}}, bolt={"segments_mm": [[hole, 20]]}).grip.hole == hole
    assert parse(**SIZED, bolt={"segments_mm": [[11, 20], ["d3", 5]]}).bolt.segments[0] == (11, 20)       # dh tablodan


BIG = 10 ** 400


@pytest.mark.parametrize("joint, path", [
    ({"axial_n": BIG, "stiffness_ratio": 4}, "axial_n"), (SHEAR | {"grade": BIG}, "grade"), (SHEAR | {"count": BIG}, "count"),
    (SIZED | {"bolt": {"segments_mm": [[8, BIG]]}}, "bolt.segments_mm[1][2]"), (SHEAR | {"friction": [0.1, BIG]}, "friction[2]")])
def test_integer_with_hundreds_of_digits(joint, path):
    message = error(joint)
    assert f"'bolted_joint.{path}' çok büyük bir sayı" in message and "0000" not in message


def test_two_hundred_bolts_are_accepted():
    group = GROUP | {"positions_mm": [[i, i * i] for i in range(200)]}
    assert parse(group=group, stiffness_ratio=1).count == 200


@pytest.mark.parametrize("data, word", [
    ({}, "bolted_joint"), ([1], "en üst seviyesi"), ({"bolted_joint": None}, "bolted_joint"), ({"bolted_joint": [1]}, "bolted_joint"),
    ({"bolted_joint": SHEAR, "cad": {}}, "cad"), ({"bolted_joint": SHEAR, "report": {"yazar": "x"}}, "yazar"),
    ({"bolted_joint": SHEAR | {"grip": None}}, "bolted_joint.grip"), ({"bolted_joint": SHEAR | {"joint": 5}}, "bolted_joint.joint")])
def test_wrong_shape(data, word):
    with pytest.raises(InputError) as info:
        parse_bolt_input(data)
    assert word in str(info.value)


def test_report_block():
    inp = parse_bolt_input({"bolted_joint": SHEAR, "report": {"project": " Kapak ", "author": None}})
    assert (inp.project, inp.author) == ("Kapak", "")


def test_fields_and_blocks_agree():
    assert set(BLOCKS) < set(FIELDS)


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.yaml")), ids=lambda path: path.stem)
def test_examples_start_with_a_comment_and_open(path):
    assert path.read_text(encoding="utf-8").startswith("# ")
    assert load_bolt_input(path) == parse_bolt_input(yaml.safe_load(path.read_text(encoding="utf-8")))
