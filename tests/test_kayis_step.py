"""Kasnakların STEP modeli: katılar, adlar, hacimler, yerler, delik ve yuva (cadquery yoksa atlanır)."""
import math
from dataclasses import replace

import pytest

cq = pytest.importorskip("cadquery")

from belt_sizing import cad_model  # noqa: E402
from belt_sizing.cad_model import CadError, build_pulley, create_belt_step, step_problem  # noqa: E402
from belt_sizing.step_worker import generate_belt_step  # noqa: E402
from tests.kayis_ornekleri import BODY_CASES, belt, case, design  # noqa: E402

BIG = belt("type: timing, power_kw: 5, speed_rpm: 1450, pitch: H, teeth: [24, 120], service_factor: 1.4, "
           "pulleys: {bore_mm: [28, 48], keyway: true}")
NAMES = ("K1", "K5", "K7", "K8", "K10", "H120")
KEYS = {28: (8, 3.3), 42: (12, 3.3), 50: (14, 3.8), 38: (10, 3.3), 14: (5, 2.3), 48: (14, 3.8)}    # delik → (b, t2)


def solids_of(path):
    return sorted(cq.importers.importStep(str(path)).solids().vals(), key=lambda s: s.Center().x)


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    """Bütün modeller Türkçe karakterli bir klasöre yazılır, kopyalarından geri okunur."""
    folder, made = tmp_path_factory.mktemp("step"), {}
    for name in NAMES:
        plan = design(BIG if name == "H120" else case(name))
        path = folder / "Türkçe ğşı" / f"{name}.step"
        model = create_belt_step(plan.inp, plan.result, path)
        copy = folder / f"{name}.step"
        copy.write_bytes(path.read_bytes())
        made[name] = plan, model, copy, solids_of(copy)
    return made


@pytest.mark.parametrize("name", NAMES)
def test_two_valid_solids_with_names(models, name):
    plan, model, copy, solids = models[name]
    bodies = plan.result.bodies
    assert len(solids) == 2 and all(s.isValid() for s in solids)
    assert model.volumes == pytest.approx([b.volume for b in bodies], rel=1e-6)
    assert model.masses == pytest.approx([b.mass for b in bodies], rel=1e-6) and model.warnings == ()
    assert [s.Volume() for s in solids] == pytest.approx(model.volumes, rel=1e-6)
    text = copy.read_text(encoding="utf-8", errors="replace")
    for part in ("kayis_kasnak", "kucuk_kasnak", "buyuk_kasnak"):
        assert f"PRODUCT('{part}'" in text
    assert "SI_UNIT(.MILLI.,.METRE.)" in text.replace(" ", "")


@pytest.mark.parametrize("name", [n for n in NAMES if n in BODY_CASES])
def test_expected_volumes(models, name):
    """Hacim ve kütle, programdan bağımsız bulunan değerlerdir."""
    for i, row in enumerate(BODY_CASES[name][3:5]):
        volume, mass = (float(cell) for cell in row.split(" | ")[5:7])
        assert (models[name][1].volumes[i], models[name][1].masses[i]) == pytest.approx((volume, mass), rel=1e-5)


@pytest.mark.parametrize("name", NAMES)
def test_places_and_bounding_boxes(models, name):
    r = models[name][0].result
    for solid, body, x in zip(models[name][3], r.bodies, (0, r.center_distance)):
        box, radius = solid.BoundingBox(), (body.flange_diameter or body.outer_diameter) / 2
        assert (box.zmin, box.zmax) == pytest.approx((-body.total_width / 2, body.total_width / 2), abs=1e-4)
        assert (box.center.x, box.center.y) == pytest.approx((x, 0), abs=0.05)
        reach = max(math.hypot(v.X - x, v.Y) for v in solid.Vertices())
        assert reach == pytest.approx(radius, abs=1e-6)
        if body.flange_diameter or not hasattr(r, "teeth"):         # bileziksiz dişli kasnakta eksene boşluk düşebilir
            assert (box.xlen, box.ylen) == pytest.approx((2 * radius, 2 * radius), abs=0.05)
        else:
            assert 2 * radius - 1 < max(box.xlen, box.ylen) <= 2 * radius + 0.05


def test_center_distance_is_the_expected_one(models):
    assert models["K1"][3][1].BoundingBox().center.x == pytest.approx(382.872, abs=0.01)
    assert models["K8"][3][1].BoundingBox().center.x == pytest.approx(232.871, abs=0.01)


@pytest.mark.parametrize("name", NAMES)
def test_bore_is_a_cylinder_with_a_keyway(models, name):
    plan, _, _, solids = models[name]
    r = plan.result
    for solid, body, center in zip(solids, r.bodies, (0, r.center_distance)):
        def filled(x, y, z, solid=solid, center=center):
            return solid.isInside(cq.Vector(center + x, y, z), 1e-6)
        radii = {round(f._geomAdaptor().Cylinder().Radius(), 6) for f in solid.Faces() if f.geomType() == "CYLINDER"}
        assert not body.bore or round(body.bore / 2, 6) in radii
        radius = body.bore / 2
        for z in (-body.total_width / 2 + 0.05, 0, body.total_width / 2 - 0.05):        # yuva Bt boyunca, yalnız +y'de
            if not body.bore:
                assert filled(0, 0, z)
                continue
            assert not filled(0, -radius + 0.05, z) and filled(0, -radius - 0.05, z)
            if body.keyway:
                width, depth = KEYS[body.bore]
                assert not filled(0, radius + depth - 0.05, z) and filled(0, radius + depth + 0.05, z)
                assert not filled(width / 2 - 0.05, radius + 1, z) and filled(width / 2 + 0.05, radius + 1, z)
            else:
                assert filled(0, radius + 0.05, z)


@pytest.mark.parametrize("name", ["K1", "K5", "K7", "K10"])
def test_web_is_in_the_middle(models, name):
    """Perdenin iki yanı boş, perde z = 0'ın çevresinde dolu."""
    solid, body = models[name][3][1], models[name][0].result.bodies[1]
    radius, center = (body.hub_diameter + body.rim_inner) / 4, models[name][0].result.center_distance
    for z, full in ((0, True), (body.web / 2 - 0.05, True), (0.05 - body.web / 2, True), (body.web / 2 + 0.05, False),
                    (-body.web / 2 - 0.05, False)):
        assert solid.isInside(cq.Vector(center - radius, 0, z), 1e-6) == full, z


def test_grooves_and_teeth(models):
    """V kasnağında orta yiv z = 0'da; dişli kasnakta diş boşluğu +y'de, bilezik iki yanda."""
    solid, body = models["K1"][3][0], models["K1"][0].result.bodies[0]
    for z, full in ((0, False), (6, True), (12, False)):
        assert solid.isInside(cq.Vector(0, -body.outer_diameter / 2 + 1, z), 1e-6) == full
    solid, body = models["K7"][3][0], models["K7"][0].result.bodies[0]
    radius, half = body.outer_diameter / 2 - 1, math.pi / 18
    assert not solid.isInside(cq.Vector(0, radius, 0), 1e-6)
    assert solid.isInside(cq.Vector(radius * math.sin(half), radius * math.cos(half), 0), 1e-6)
    for side in (-1, 1):
        assert solid.isInside(cq.Vector(0, body.flange_diameter / 2 - 0.1, side * (body.total_width / 2 - 0.1)), 1e-6)
    kinds = {f.geomType() for f in solid.Faces()}
    assert kinds == {"PLANE", "CYLINDER"}               # diş yüzeyleri gerçek düzlem ve silindir


def test_contact_is_a_warning(tmp_path):
    plan = design(case("K12"))
    model = create_belt_step(plan.inp, plan.result, tmp_path / "a.step")
    assert [w.startswith("Kasnaklar birbirine değiyor") for w in model.warnings] == [True]


@pytest.mark.parametrize("name, message", [
    ("K4", "üretilemez: gövde: küçük kasnakta delik ya da feder yuvası yiv dibine ulaşıyor (s = 0,2 mm); deliği küçültün "
           "ya da kasnağı büyütün."), ("V7", "Seçim yapılamadığı için STEP modeli üretilemez.")])
def test_no_model_without_a_body(tmp_path, name, message):
    plan = design(case(name))
    assert step_problem(plan).endswith(message)
    with pytest.raises(CadError) as error:
        create_belt_step(plan.inp, plan.result, tmp_path / "a.step")
    assert str(error.value) == step_problem(plan) and list(tmp_path.iterdir()) == []
    assert step_problem(design(case("K1"))) is None


def test_large_pulley_is_named_too(tmp_path):
    plan = design(belt("type: v, power_kw: 1.5, speed_rpm: 1450, profile: SPZ, small_diameter_mm: 63, ratio: 1, "
                       "service_factor: 1, pulleys: {bore_mm: [0, 45]}"))
    assert "büyük kasnakta" in step_problem(plan) and "küçük kasnakta" not in step_problem(plan)


def test_wrong_volume_stops_the_model(tmp_path):
    plan = design(case("K1"))
    r = plan.result
    for i, name in enumerate(("küçük kasnak", "büyük kasnak")):
        for factor, wrong in ((1 + 5e-7, False), (1 + 2e-6, True)):
            body = replace(r.bodies[i], volume=r.bodies[i].volume * factor)
            changed = replace(r, bodies=(body, r.bodies[1]) if i == 0 else (r.bodies[0], body))
            if not wrong:
                build_pulley(changed, i)
                continue
            with pytest.raises(CadError, match=f"hacmi beklenenden farklı \\({name}: "):
                create_belt_step(plan.inp, changed, tmp_path / "a.step")
    assert list(tmp_path.iterdir()) == []


def test_kernel_error_is_a_turkish_message(monkeypatch, tmp_path):
    def broken(*_):
        raise RuntimeError("StdFail_NotDone")
    monkeypatch.setattr(cad_model, "build_pulley", broken)
    plan = design(case("K1"))
    with pytest.raises(CadError, match=r"CAD çekirdeği hata verdi \(RuntimeError\)"):
        create_belt_step(plan.inp, plan.result, tmp_path / "a.step")


def test_separate_process(tmp_path):
    target = tmp_path / "ğş" / "kasnak.step"
    model = generate_belt_step(case("K8"), target)
    bodies = design(case("K8")).result.bodies
    assert model.path == target.resolve() and model.masses == pytest.approx([b.mass for b in bodies], rel=1e-6)
    assert model.warnings == () and [p.name for p in target.parent.iterdir()] == ["kasnak.step"]


def test_each_mass_is_from_its_own_density(tmp_path):
    plan = design(case("K6"))
    model = create_belt_step(plan.inp, plan.result, tmp_path / "a.step")
    assert model.masses == pytest.approx((110.052, 886.774), rel=1e-5)          # 7850 ve 2700 kg/m³
