"""Kasnak gövdeleri: dış ölçüler, cidar, perde, hacim ve kütle; seçime etkisi, uyarılar ve pulleys girdileri."""
import dataclasses
import math
import re

import pytest

from belt_sizing.body import flat_face, groove_section
from belt_sizing.input_loader import parse_belt_input
from belt_sizing.models import PulleyInput
from belt_sizing.profile import groove_widths, tooth_area
from belt_sizing.tables import GROOVES, TOOTH_SPACES, crown_height, face_widths
from shaft_sizing.input_loader import DesignError, InputError
from tests.kayis_ornekleri import (
    BODY_CASES,
    CASES,
    EXAMPLE_NAMES,
    K2,
    K3,
    K13,
    SOLID_BODIES,
    belt,
    case,
    changed,
    design,
    example,
)


def close(value, expected):
    return value == pytest.approx(expected, rel=1e-5, abs=1e-9)


# ------------------------------------------------------------------ yiv ve diş boşluğu

@pytest.mark.parametrize("profile, diameter, top, bottom", [
    ("SPZ", 80, 9.72292, 2.99685), ("SPZ", 90, 9.87731, 2.3021), ("SPA", 118, 12.7121, 4.27393), ("SPA", 125, 12.9282, 3.42479),
    ("SPB", 190, 16.1401, 5.43954), ("SPB", 200, 16.4103, 4.35883), ("SPC", 315, 21.935, 7.38223),
    ("SPC", 355, 22.3055, 5.91555)])
def test_groove_widths(profile, diameter, top, bottom):
    assert close(groove_widths(profile, diameter), (top, bottom))


@pytest.mark.parametrize("pitch, teeth, area", [
    ("XL", 10, 158.553), ("XL", 18, 580.46), ("XL", 40, 3095.93), ("L", 14, 1216.24), ("L", 40, 10979.6), ("H", 18, 3714.79),
    ("H", 36, 15742.9), ("H", 300, 1147700), ("XH", 22, 16711.1), ("XXH", 22, 34228.8), ("XXH", 60, 276154)])
def test_tooth_area(pitch, teeth, area):
    assert close(tooth_area(pitch, teeth), area)


def test_groove_section_is_a_trapezoid():
    """Alan ve ağırlık merkezi, yivi ince dilimlere bölerek."""
    top, bottom = groove_widths("SPB", 200)
    steps, depth, outer = 20000, 17.5, 103.5
    widths = [top + (bottom - top) * (k + 0.5) / steps for k in range(steps)]
    area = sum(widths) * depth / steps
    radius = sum(w * (outer - depth * (k + 0.5) / steps) for k, w in enumerate(widths)) / sum(widths)
    assert groove_section("SPB", 200) == pytest.approx((area, radius), rel=1e-8)


# ------------------------------------------------------------------ beklenen gövdeler

FIELDS = {"da": "outer_diameter", "dr": "root_diameter", "Bt": "total_width", "s": "wall", "V": "volume", "m": "mass",
          "B": "face_width", "de": "flange_diameter", "h": "crown"}


def check_body(body, row):
    cells = [c.strip() for c in row.split("|")]
    items = dict(zip(("da", "dr", "Bt", "s", "S / Dh", "V", "m"), cells))
    items |= dict(cell.split() for cell in cells[7:])
    web = items.pop("S / Dh")
    expected = (None, None) if web == "–" else tuple(float(v) for v in web.split(" / "))
    assert (body.web, body.hub_diameter) == expected and (body.rim_inner is None) == (body.web is None)
    if body.web is not None:
        assert body.rim_inner == pytest.approx(body.root_diameter - 2 * body.rim)
    for name, text in items.items():
        value = getattr(body, FIELDS[name])
        assert value is None if text == "–" else close(value, float(text)), (name, value, text)


@pytest.mark.parametrize("name", BODY_CASES)
def test_bodies(name):
    data, chosen, verdict, *rows = BODY_CASES[name]
    found = design(data)
    r, codes = found.result, verdict.split(", ")
    count, _, chosen = chosen.partition(": ")
    first, *others = chosen.split(", ")
    size, small, large = re.fullmatch(r"(.+) (\d+) / (\d+)", first).groups()
    assert (len(found.candidates), r.size) == (int(count), size)
    assert tuple(getattr(r, "teeth", r.diameter)) == (int(small), int(large))
    for item in others:
        field, value = item.split()
        assert close({"z": "belts", "b": "width", "a": "center_distance"} and getattr(
            r, {"z": "belts", "b": "width", "a": "center_distance"}[field]), float(value))
    assert f"{found.status} (gövde)" == codes[0] if r.failures else found.status == codes[0]
    assert sorted(n.code for n in r.notices) == sorted(codes[1:]) and len(r.failures) == ("gövde" in codes[0])
    for body, row in zip(r.bodies, rows, strict=True):
        check_body(body, row)


@pytest.mark.parametrize("name", SOLID_BODIES)
def test_solid_bodies(name):
    found = design(example(name))
    for body, (volume, mass) in zip(found.result.bodies, SOLID_BODIES[name], strict=True):
        assert close((body.volume, body.mass), (volume, mass))
        assert (body.bore, body.keyway, body.wall, body.state, body.web, body.density) == (0, False, None, "uygun", None, 7200)


def test_first_attempts_that_the_body_rejects():
    """K2: SPZ 63 kayışa yeter ama cidarı incedir; K13'te ilk üç diş sayısı da öyle. pulleys silinince ilk deneme seçilir."""
    first = design(K2).candidates[0]
    assert (first.small, first.ok, first.reason, first.result.status) == (63, False, "cidar ince", "UYGUN")
    solid = design(changed(K2, pulleys=...))
    assert len(solid.candidates) == 1 and solid.result.diameter == (63, 125)
    tried = design(K13).candidates
    assert [c.small for c in tried] == [14, 15, 16, 18]
    assert [c.reason for c in tried] == ["cidar ince"] * 3 + [""]
    solid = design(changed(K13, pulleys=...))
    assert len(solid.candidates) == 1 and solid.result.teeth == (14, 28)


def test_reason_of_an_attempt_is_written_once():
    """İki kasnağın gövdesi de yetersiz."""
    found = design(changed(K2, pulleys={"bore_mm": [45, 200]}))
    first = found.candidates[0]
    assert first.reason == "gövde" and len(first.result.failures) == 2


WITH_BORE = belt("type: v, power_kw: 11, speed_rpm: 1450, profile: SPZ, small_diameter_mm: 112, ratio: 2.5, service_factor: 1.3")


@pytest.mark.parametrize("bore, wall, state, codes", [
    (83, 5.5, "uygun", []), (83.2, 5.4, "ince", ["thin_rim_1"]), (93.8, 0.1, "ince", ["thin_rim_1"]), (94, 0, "yetersiz", [])])
def test_wall_limits(bore, wall, state, codes):
    found = design(changed(WITH_BORE, pulleys={"bore_mm": [bore, 0]}))
    body = found.result.bodies[0]
    assert body.wall == pytest.approx(wall, abs=1e-9) and body.state == state
    assert [n.code for n in found.result.notices] == codes and found.candidates[0].ok == (state != "yetersiz")
    assert found.status == ("YETERSİZ" if state == "yetersiz" else "UYGUN")
    assert (body.volume is None) == (body.mass is None) == (state == "yetersiz")


@pytest.mark.parametrize("hub, web, volume, codes", [
    ([137, 110], "auto", 2018920, []), ([137.2, 110], "auto", 2319100, []), ([100, 110], [76, 20], 2250070, []),
    ([100, 110], [76.2, 20], 2319100, ["no_web_1"])])
def test_room_for_the_web(hub, web, volume, codes):
    found = design(changed(example("v_secili"), pulleys={"hub_diameter_mm": hub, "web_mm": web})).result
    assert close(found.bodies[0].volume, volume) and [n.code for n in found.notices] == codes
    assert (found.bodies[0].web is None) == (volume == 2319100) and found.bodies[1].web is not None


def test_program_chooses_the_first_pulley_that_fits_the_shaft():
    found = design(belt("type: v, power_kw: 1.1, speed_rpm: 1450, ratio: 3, service_factor: 1.2, "
                        "pulleys: {bore_mm: 50, keyway: true}"))
    assert len(found.candidates) == 4 and (found.result.size, found.result.diameter, found.result.belts) == ("SPZ", (90, 280), 1)


# ------------------------------------------------------------------ sağlanmayan koşul, uyarı ve notlar

@pytest.mark.parametrize("data, text", [
    (case("K4"), "gövde: küçük kasnakta delik ya da feder yuvası yiv dibine ulaşıyor (s = 0,2 mm); deliği küçültün ya da kasnağı "
                 "büyütün"),
    (changed(example("duz"), pulleys={"bore_mm": [0, 720]}),
     "gövde: büyük kasnakta delik ya da feder yuvası yüzeye ulaşıyor (s = -5 mm); deliği küçültün ya da kasnağı büyütün"),
    (changed(case("K8"), pulleys={"bore_mm": 22.5}),
     "gövde: küçük kasnakta delik ya da feder yuvası diş dibine ulaşıyor (s = -0,218 mm); deliği küçültün ya da kasnağı büyütün"),
])
def test_failure_text(data, text):
    found = design(data)
    assert found.result.failures == (text,) and found.status == "YETERSİZ"


NOTICES = [
    (K3, "thin_rim_1", "UYARI", "Küçük kasnakta cidar ince: delik (feder yuvası) ile yiv dibi arasında s = 5,20 mm < δ = 5,5 mm "
                                "kalıyor. Deliği küçültün ya da kasnağı büyütün."),
    (changed(example("duz"), pulleys={"bore_mm": [0, 700]}), "thin_rim_2", "UYARI",
     "Büyük kasnakta cidar ince: delik (feder yuvası) ile yüzey arasında s = 5,00 mm < δ = 6,55 mm kalıyor. Deliği küçültün ya da "
     "kasnağı büyütün."),
    (case("K9"), "no_web_1", "NOT", "Küçük kasnakta 14 mm kalınlığında perde için yer yok; gövde dolu alındı."),
    (case("K9"), "no_web_2", "NOT", "Büyük kasnakta 60 mm kalınlığında perde için yer yok; gövde dolu alındı."),
    (case("K12"), "flange_contact", "UYARI", "Kasnaklar birbirine değiyor: en dış yarıçapların (bilezikle) toplamı 49,81 mm ≥ a = "
                                             "49,52 mm. Eksen aralığını büyütün."),
    (case("V3"), "pulley_speed", "NOT", "V = 43,25 m/s > 35 m/s: dökme demir kasnaklar için verilen sınır 35 m/s'dir, çelik kasnak "
                                        "ve iki düzlemde balans gerekir."),
]


@pytest.mark.parametrize("data, code, kind, text", NOTICES, ids=[n[1] for n in NOTICES])
def test_notice_texts(data, code, kind, text):
    (notice,) = [n for n in design(data).result.notices if n.code == code]
    assert (notice.kind, notice.text) == (kind, text)


def codes(data):
    return {n.code for n in design(data).result.notices}


@pytest.mark.parametrize("name, field", [
    ("duz", {"small_diameter_mm": 250}), ("v_secili", {"small_diameter_mm": 200}), ("disli_kayis", {"pitch": "H", "teeth": [28, 40],
                                                                                                   "ratio": ...})])
def test_pulley_speed_in_every_type(name, field):
    data = changed(example(name), **field)
    rpm = 35 / math.pi / design(data).result.diameter[0] * 60000
    assert "pulley_speed" not in codes(changed(data, speed_rpm=rpm * (1 - 1e-6)))
    assert "pulley_speed" in codes(changed(data, speed_rpm=rpm * (1 + 1e-6)))


def test_flange_contact_is_measured_with_the_flanges():
    """L 20 / 40: a_min 90,96 mm; bilezikli küçük kasnağın dış yarıçapı da/2 + 1,5'tir."""
    t = belt("type: timing, power_kw: 0.02, speed_rpm: 700, pitch: XL, teeth: [30, 31], service_factor: 1")
    seen = set()
    for teeth in range(50, 60):
        r = design(changed(t, belt_teeth=teeth)).result
        reach = r.bodies[0].outer_diameter / 2 + 1 + r.bodies[1].outer_diameter / 2
        touching = "flange_contact" in {n.code for n in r.notices}
        assert touching == (reach >= r.center_distance)
        seen.add(touching)
    assert seen == {True, False}


def test_no_web_note_only_for_a_given_web():
    small = {"bore_mm": [42, 50], "keyway": True}
    assert codes(changed(example("govdeli"), pulleys=small)) == set()
    assert codes(changed(example("govdeli"), pulleys={**small, "web_mm": 0})) == set()
    assert codes(changed(example("govdeli"), pulleys={**small, "web_mm": ["auto", 60]})) == {"no_web_2"}


# ------------------------------------------------------------------ ölçü kuralları

def test_flat_pulley_faces():
    assert [flat_face(b) for b in (10, 16, 17, 180, 500, 505, 560, 561, 600, 1000)] == [20, 20, 25, 200, 560, 630, 630, 620, 660,
                                                                                       1100]


def test_crowns():
    assert [crown_height(d, 100) for d in (112, 113, 140, 180, 224, 355, 500, 710, 1000, 1400, 2000, 2001)] == [
        0.3, 0.4, 0.4, 0.5, 0.6, 0.8, 1, 1.2, 1.2, 1.5, 1.8, None]
    assert [crown_height(d, 251) for d in (500, 710, 711, 1000, 1400, 2000)] == [1, 1.2, 1.5, 1.5, 2, 2.5]
    assert crown_height(1000, 250) == 1.2


def test_large_pulley_of_a_long_drive_has_flanges():
    t = belt("type: timing, power_kw: 0.05, speed_rpm: 1450, pitch: XL, teeth: [10, 10], service_factor: 1")
    for teeth in range(30, 131, 5):
        r = design(changed(t, belt_teeth=teeth)).result
        assert r.bodies[0].flange_diameter is not None
        assert (r.bodies[1].flange_diameter is not None) == (r.center_distance >= 8 * r.diameter[0])


def test_tables():
    assert {name: dataclasses.astuple(g)[:4] for name, g in GROOVES.items()} == {
        "SPZ": (8.5, 11, 80, 5.5), "SPA": (11, 13.8, 118, 6), "SPB": (14, 17.5, 190, 7.5), "SPC": (19, 23.8, 315, 10)}
    assert [g.belt_height for g in GROOVES.values()] == [8, 10, 13, 18]
    assert {name: dataclasses.astuple(s)[:8] for name, s in TOOTH_SPACES.items()} == {
        "XL": (0.508, 1.32, 1.65, 25, 0.41, 0.64, 1, 1), "L": (0.762, 3.05, 2.67, 20, 1.19, 1.17, 1.5, 1),
        "H": (1.372, 4.19, 3.05, 20, 1.6, 1.6, 2, 1.5), "XH": (2.794, 7.9, 7.14, 20, 1.98, 2.39, 4.8, 4),
        "XXH": (3.048, 12.17, 10.31, 20, 3.96, 3.18, 6.1, 5)}
    text = """XL 6.4: 7.1/8.9, 7.9: 8.6/10.4, 9.5: 10.4/12.2
L 12.7: 14/17, 19.1: 20.3/23.3, 25.4: 26.7/29.7
H 19.1: 20.3/24.8, 25.4: 26.7/31.2, 38.1: 39.4/43.9, 50.8: 52.8/57.3, 76.2: 79/83.5
XH 50.8: 56.6/62.6, 76.2: 83.8/89.8, 101.6: 110.7/116.7
XXH 50.8: 56.6/64.1, 76.2: 83.8/91.3, 101.6: 110.7/118.2, 127: 137.7/145.2"""
    for line in text.splitlines():
        pitch, _, items = line.partition(" ")
        rows = [tuple(map(float, re.split("[:/]", item))) for item in items.split(", ")]
        assert [(b, *faces) for b, faces in TOOTH_SPACES[pitch].faces.items()] == rows
        for (low, *_), (width, *faces) in zip([(0,), *rows], rows):
            assert face_widths(pitch, low + 0.01) == face_widths(pitch, width) == tuple(faces)


# ------------------------------------------------------------------ girdiler

def test_defaults_and_pairs():
    assert parse_belt_input(example("v")).pulleys == PulleyInput() == parse_belt_input(changed(example("v"), pulleys=None)).pulleys
    given = parse_belt_input(changed(example("v"), pulleys={"bore_mm": 30, "keyway": [True, False], "web_mm": [0, "auto"],
                                                            "hub_diameter_mm": ["auto", 48], "density_kg_m3": [7850, 2700]})).pulleys
    assert (given.bore, given.keyway, given.web, given.hub_diameter, given.density) == (
        (30, 30), (True, False), (0, None), (None, 48), (7850, 2700))
    assert given.given == {"bore_mm", "keyway", "web_mm", "hub_diameter_mm", "density_kg_m3"}
    for name in ("duz", "disli_kayis"):
        assert parse_belt_input(changed(example(name), pulleys={"bore_mm": 20})).pulleys.bore == (20, 20)


@pytest.mark.parametrize("pulleys", [
    {"bore_mm": 0, "hub_diameter_mm": 0.1}, {"bore_mm": 50, "keyway": True}, {"bore_mm": 12.1, "keyway": True},
    {"bore_mm": 50, "hub_diameter_mm": 80}, {"web_mm": 0}, {"web_mm": [0, 8], "hub_diameter_mm": ["auto", 60]},
    {"web_mm": 0, "hub_diameter_mm": "auto"}, {"bore_mm": [50, 30], "web_mm": [0, 12], "hub_diameter_mm": 60},
    {"bore_mm": [30, 50], "web_mm": ["auto", 0], "hub_diameter_mm": 60}, {}])
def test_range_ends_are_valid(pulleys):
    parse_belt_input(changed(example("v"), pulleys=pulleys))


@pytest.mark.parametrize("pulleys, message", [
    ({"bore_mm": -1}, r"Göbek deliği \('belt_drive.pulleys.bore_mm'\) en az 0 olmalı \(girilen: -1\)"),
    ({"bore_mm": [20, -1]}, r"bore_mm\[2\]"), ({"bore_mm": [20]}, r"iki öğeli bir liste olmalı: \[küçük, büyük\]"),
    ({"bore_mm": "auto"}, "bore_mm"), ({"keyway": 1, "bore_mm": 20}, "true ya da false"),
    ({"keyway": True}, r"Feder yuvası \('belt_drive.pulleys.keyway'\) için delik gerekir; küçük kasnağın deliği yok. "
                       r"'belt_drive.pulleys.bore_mm' girin ya da yuvayı kasnak kasnak yazın: \[false, true\] yalnız büyük "
                       r"kasnakta yuva açar\."),
    ({"keyway": True, "bore_mm": [20, 0]}, "büyük kasnağın deliği yok"),
    ({"keyway": True, "bore_mm": [12, 20]}, r"küçük kasnağın 12 mm çaplı deliğine açılamaz: DIN 6885 tablosu 12 < d ≤ 50 mm "
                                            r"içindir. Çapı değiştirin ya da o kasnağa false yazın\."),
    ({"keyway": [False, True], "bore_mm": [20, 50.5]}, "büyük kasnağın 50,5 mm çaplı"),
    ({"web_mm": -1}, "Perde kalınlığı .* en az 0"), ({"web_mm": "ince"}, "0 ya da daha büyük bir sayı ya da auto"),
    ({"web_mm": [None, 5]}, r"web_mm\[1\]' 0 ya da daha büyük"), ({"web_mm": [5, 5, 5]}, "iki öğeli"),
    ({"web_mm": 8}, r"Perdeli gövde \('belt_drive.pulleys.web_mm'\) için göbek çapı gerekir; küçük kasnağın deliği de göbek çapı "
                    r"da yok\. 'belt_drive.pulleys.bore_mm' ya da 'belt_drive.pulleys.hub_diameter_mm' girin\."),
    ({"web_mm": [0, 8], "bore_mm": [20, 0]}, "büyük kasnağın deliği de"),
    ({"web_mm": [0, 8], "hub_diameter_mm": [60, "auto"]}, "büyük kasnağın deliği de"),
    ({"hub_diameter_mm": 0}, "Göbek çapı .* sıfırdan büyük"), ({"hub_diameter_mm": "kalın"}, "sıfırdan büyük bir sayı ya da auto"),
    ({"hub_diameter_mm": 60, "web_mm": 0}, r"'belt_drive.pulleys.hub_diameter_mm' yalnız perdeli gövdede yazılabilir"),
    ({"hub_diameter_mm": ["auto", 60], "web_mm": [0, 0]}, "yalnız perdeli gövdede"),
    ({"hub_diameter_mm": 79.9, "bore_mm": 50}, r"deliğin en az 1,6 katı olmalı: küçük kasnağın deliği 50 mm, göbek çapı en az 80 mm "
                                               r"\(girilen: 79,9\)"),
    ({"hub_diameter_mm": 79.9, "bore_mm": [20, 50]}, "büyük kasnağın deliği 50 mm"),
    ({"hub_diameter_mm": 60, "bore_mm": 50, "web_mm": [0, 12]}, "büyük kasnağın deliği 50 mm"),
    ({"density_kg_m3": 0}, "Yoğunluk .* sıfırdan büyük"), ({"density_kg_m3": [7200, "çelik"]}, r"density_kg_m3\[2\]"),
    ({"bore": 20}, "bore"), ([42, 50], "pulleys"), (42, "pulleys"),
])
def test_invalid_pulleys(pulleys, message):
    for name in ("v", "duz", "disli_kayis"):
        with pytest.raises(InputError, match=message) as error:
            parse_belt_input(changed(example(name), pulleys=pulleys))
        assert "YAML" not in str(error.value)


# ------------------------------------------------------------------ pulleys olmadan ve anlamsız değerlerle

@pytest.mark.parametrize("name", [n for n in (*EXAMPLE_NAMES, *CASES) if n != "V7"])
def test_the_belt_does_not_depend_on_the_pulleys(name):
    """Kayışın sonuçları, ölçüleri verilmiş tasarımda gövdeden etkilenmez; yalnız gövdenin kodları eklenebilir."""
    plain = changed(case(name), pulleys=...)
    r = design(plain).result
    data = changed(plain, pulleys={"bore_mm": 5, "web_mm": ["auto", 7], "density_kg_m3": 1000})
    if not hasattr(r, "teeth") and "material" not in data["belt_drive"]:
        data = changed(data, profile=r.size, small_diameter_mm=r.diameter[0])
    elif hasattr(r, "teeth"):
        data = changed(data, pitch=r.size, teeth=list(r.teeth), ratio=...)
    other = design(data).result
    for field in dataclasses.fields(r):
        if field.name not in ("bodies", "notices"):
            assert getattr(r, field.name) == getattr(other, field.name), field.name
    assert [n for n in other.notices if not n.code.startswith("no_web")] == list(r.notices)


@pytest.mark.parametrize("pulleys", [{"density_kg_m3": 1e308}, {"density_kg_m3": [7200, 1e308]}])
@pytest.mark.parametrize("name", ["v_secili", "duz"])
def test_absurd_values_are_an_error(name, pulleys):
    with pytest.raises(DesignError, match="büyük ya da küçük"):
        design(changed(example(name), pulleys=pulleys))


def test_absurd_diameter_is_an_error():
    data = belt("type: flat, small_diameter_mm: 1.0e+160, large_diameter_mm: 1.0e+160, material: Pamuk, thickness_mm: 1, speed_rpm: 1.0e-155, "
                "power_kw: 1, service_factor: 1")
    with pytest.raises(DesignError, match="büyük ya da küçük"):
        design(data)


def test_web_thickness_is_from_the_total_width():
    """Bilezikli kasnakta B = 52,8 mm, Bt = 55,8 mm: S = Bt/5 = 11,16 → 12 mm; B/5 = 10,56 mm olsaydı 11 mm çıkardı."""
    r = design(belt("type: timing, power_kw: 3, speed_rpm: 1450, pitch: H, teeth: [40, 48], width_mm: 50.8, service_factor: 1.4, "
                    "pulleys: {bore_mm: [30, 30]}")).result
    assert (r.bodies[0].face_width, r.bodies[0].total_width, r.bodies[0].web) == pytest.approx((52.8, 55.8, 12))
