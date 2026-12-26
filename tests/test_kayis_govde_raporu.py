"""Raporda kasnak gövdeleri: satırların aritmetiği, girdilerin kaynağı, kontroller, seçim koşulu, özet ve varsayımlar."""
import random

import pytest

from belt_sizing.report import candidate_rows, summary_rows
from shaft_sizing.input_loader import DesignError
from tests.kayis_ornekleri import BODY_CASES, K2, K13, belt, case, changed, design, example
from tests.test_disli_rapor import check_lines, section
from tests.test_kayis_rapor import belt_units, names, report  # noqa: F401

OUTER = {"v": {"da", "dr", "b1", "b3", "A", "rA", "V_dış", "V", "m"}, "flat": {"δ", "V_dış", "m"},
         "timing": {"da", "dr", "V_dış", "m"}}


def bodies(data):
    """(küçük kasnağın satırları, büyük kasnağınkiler)"""
    lines = report(data)
    lines = section(lines, f"{6 if '2. Seçim' in lines else 5}. Kasnak gövdeleri")
    first, second = lines.index("Küçük kasnak:"), lines.index("Büyük kasnak:")
    return lines[first + 1:second], lines[second + 1:-1]


@pytest.mark.parametrize("name", BODY_CASES)
def test_arithmetic(name):
    lines = report(case(name))
    checked, wrong = check_lines(lines)
    assert wrong == [] and "cidar" in "\n".join(lines)
    r, kind = design(case(name)).result, case(name)["belt_drive"]["type"]
    for body, own in zip(r.bodies, bodies(case(name)), strict=True):
        found = names(check_lines(own)[0])
        expected = OUTER[kind] - ({"V_dış", "V", "m", "A", "rA"} if body.mass is None else set())
        expected |= {"s"} if body.bore else set()
        expected |= {"V_delik"} if body.bore and body.mass is not None else set()
        expected |= {"yuvanın köşesi"} if body.keyway else set()
        expected |= {"A_yuva", "V_yuva"} if body.keyway and body.mass is not None else set()
        expected |= {"V_boşluk", "Di"} if body.web is not None else set()
        expected |= {"de", "Bt"} if body.flange_diameter is not None else set()
        assert expected <= found, expected - found


def test_arithmetic_of_random_bodies():
    rng, written = random.Random(5), 0
    for _ in range(260):
        kind = rng.choice(["flat", "v", "timing"])
        fields = {"type": kind, "power_kw": round(10 ** rng.uniform(-2, 1), 3), "speed_rpm": rng.randint(200, 3000),
                  "service_factor": round(rng.uniform(1, 2), 2), "ratio": round(rng.uniform(1, 5), 2)}
        if kind == "flat":
            fields |= {"small_diameter_mm": rng.choice([143.5, 250]), "material": "Pamuk", "thickness_mm": rng.choice([1, 3.3])}
        bore = [rng.choice([0, 12.5, 20, 33.3, 50]), rng.choice([0, 17.77, 42])]
        fields["pulleys"] = {"bore_mm": bore, "keyway": [b > 0 and rng.random() < 0.6 for b in bore],
                             "density_kg_m3": [7200, rng.choice([2700, 7850])],
                             "web_mm": [rng.choice(["auto", 0]), rng.choice(["auto", 0, 7.5]) if bore[1] else "auto"]}
        try:
            lines = report({"belt_drive": fields})
        except DesignError:
            continue
        assert check_lines(lines)[1] == [], fields
        written += 1
    assert written > 200


def test_inputs():
    def inputs(data):
        lines = report(data)
        return lines[:lines.index("1. Tork ve hesap gücü")]
    assert "Kasnaklar: deliksiz ve dolu gövdeli, yoğunluk 7200 kg/m³ (varsayılan)" in inputs(example("v"))
    lines = inputs(example("govdeli"))
    assert lines[lines.index("Kasnaklar:") + 1:-1] == [
        "  Göbek deliği: küçük kasnakta 42 mm, büyük kasnakta 50 mm (girildi)",
        "  Feder yuvası: küçük kasnakta b = 12 mm, t2 = 3,3 mm (DIN 6885), büyük kasnakta b = 14 mm, t2 = 3,8 mm (DIN 6885) "
        "(girildi)", "  Gövde: iki kasnakta da yer varsa perdeli (varsayılan)",
        "  Göbek çapı (perdeli gövdede): iki kasnakta da 2·delik (varsayılan)",
        "  Yoğunluk: iki kasnakta da 7200 kg/m³ (varsayılan)"]
    lines = inputs(case("K10"))
    for text in ("  Göbek deliği: küçük kasnakta yok, büyük kasnakta 50 mm (girildi)",
                 "  Gövde: küçük kasnakta yer varsa perdeli, büyük kasnakta 20 mm perde (girildi)",
                 "  Göbek çapı (perdeli gövdede): küçük kasnakta 90 mm, büyük kasnakta 110 mm (girildi)",
                 "  Yoğunluk: iki kasnakta da 7850 kg/m³ (girildi)"):
        assert text in lines
    assert "  Gövde: küçük kasnakta 40 mm perde, büyük kasnakta dolu (girildi)" in inputs(case("K6"))


def test_shape_of_the_body():
    small, large = bodies(case("K1"))
    assert any(line.endswith("→ perdeye yer yok, gövde dolu") for line in small)
    assert any(line.endswith("→ perdeli gövde") for line in large) and "  α = 38° (d > 80 mm)" in small
    small, _ = bodies(case("K3"))
    assert "  α = 34° (d ≤ 80 mm)" in small
    small, large = bodies(case("K6"))
    assert "  Gövde dolu (girildi)" in large and "  S = 40 mm (girildi; perdenin kalınlığı)" in small
    small, large = bodies(case("K10"))
    assert "  Delik yok; cidar denetlenmez" in small and "  Dh = 110 mm (girildi; göbek çapı)" in large
    small, _ = bodies(case("K4"))
    assert small[-1] == "  V = –, m = –: delik ya da feder yuvası gövdeye sığmıyor"
    assert "                 = √[(38/2 + 3,3)² + (10/2)²] = 22,8537 mm ≥ dr/2 = 22,5000 mm → yiv dibine ulaşıyor" in small
    assert all("Gövde dolu (delik ve göbek çapı verilmediği için perde yapılmaz)" in "\n".join(b) for b in bodies(example("duz")))


def test_type_tables():
    def body_section(name):
        lines = report(case(name))
        return "\n".join(section(lines, f"{6 if '2. Seçim' in lines else 5}. Kasnak gövdeleri"))
    text = body_section("K5")
    assert ("Bombe (ISO 100, en az): küçük kasnakta h = 0,8 mm, büyük kasnakta h = 1,2 mm; genellikle büyük kasnağa verilir; "
            "kütleye ve modele girmez") in text and "b = 180 mm'ye yeten ilk genişliğin bir sonrası" in text
    text = body_section("K6")
    assert "250 mm'den geniş kasnak" in text and "1,1·b = 1,1·600 = 660 mm → 10 mm'nin katına yukarı yuvarlanır, 660 mm" in text
    text = body_section("K8")
    assert "mm ≤ a = 232,8711 mm → büyük kasnak bilezikli" in text and "alan, 16 dişin profilinden bulunur" in text
    assert "mm > a = 194,6118 mm → büyük kasnak bileziksiz" in body_section("K8b")
    assert "b = 30 mm standart değil, sonraki standart genişlik 38,1 mm: bilezikli kasnakta 39,4 mm" in body_section("K14")


@pytest.mark.parametrize("name", BODY_CASES)
def test_each_mass_is_on_its_own_pulley(name):
    found = design(case(name))
    lines = "\n".join(report(case(name)))
    texts = summary_rows(found.inp, found.result)[-1]
    small, large = ("hesaplanamadı" if text == "–" else f"{text} kg" for text in texts[1:])
    assert f"alanına yazılır: küçük kasnak {small}, büyük kasnak {large}." in lines
    for body, own, text in zip(found.result.bodies, bodies(case(name)), texts[1:]):
        if body.mass is None:
            assert text == "–"
            continue
        assert float(text.replace(",", ".")) == pytest.approx(body.mass, rel=2e-3)
        written = float(own[-1].rpartition("= ")[2].removesuffix(" kg").replace(",", "."))
        assert written == pytest.approx(body.mass, rel=1e-5)


def test_checks():
    def checks(data):
        lines = report(data)
        return [line for line in section(lines, f"{7 if '2. Seçim' in lines else 6}. Kontroller") if line.startswith("cidar")]
    assert checks(case("K1")) == ["cidar, küçük kasnak: s = 22,700 ≥ δ = 5,5 mm → uygun",
                                  "cidar, büyük kasnak: s = 102,200 ≥ δ = 5,5 mm → uygun"]
    assert checks(case("K3"))[0] == "cidar, küçük kasnak: s = 5,200 < δ = 5,5 mm → ince"
    assert checks(case("K4"))[0] == ("cidar, küçük kasnak: s = 0,200 < δ = 5,5 mm, yuvanın köşesi yiv dibine ulaşıyor → "
                                     "SAĞLANMIYOR")
    assert checks(changed(example("duz"), pulleys={"bore_mm": [250, 60]}))[0].endswith("s = 0,000 < δ = 4,25 mm → SAĞLANMIYOR")
    assert checks(example("v")) == [] and len(checks(case("K10"))) == 1


def test_selection():
    wanted = "iki kasnakta s ≥ δ (cidar); uygun olan ilk deneme seçilir."
    for data in (K2, K13, changed(K13, ratio=..., teeth=[20, 40], pitch="auto")):
        assert sum(line.endswith(wanted) for line in report(data)) == 1
        assert not any("(cidar)" in line for line in report(changed(data, pulleys=...)))
    assert candidate_rows(design(K2))[0][-1] == "uygun değil: cidar ince"
    assert "gövde" in candidate_rows(design(example("govdeli")))[0][-1]


def test_failed_body_at_the_end_of_the_report():
    lines = report(case("K4"))
    assert lines[-4:] == ["Sağlanmayan koşullar:", "  • gövde: küçük kasnakta delik ya da feder yuvası yiv dibine ulaşıyor (s = 0,2 "
                          "mm); deliği küçültün ya da kasnağı büyütün", "", "SONUÇ: YETERSİZ"]


def test_summary_rows():
    def last(name):
        found = design(case(name))
        return summary_rows(found.inp, found.result)[-3:]
    assert last("K7") == [["Dış çap da [mm]", "71,3936", "144,1593"], ["Toplam genişlik Bt [mm]", "55,8", "57,3"],
                          ["Kütle [kg]", "1,250", "3,428"]]
    assert last("K4")[-1] == ["Kütle [kg]", "–", "1,464"]
    assert last("K5")[0][0] == "Mil kuvveti katsayısı k"            # düzde dış çap, çapın kendisidir


def test_assumptions():
    for name in ("K1", "K5", "K7"):
        text = "\n".join(report(case(name)))
        assert "tek perdelidir" in text and "gerilme hesabı değildir" in text and "kollu kasnak, konik burç" in text
        assert ("düşey milde büyük kasnağa da bilezik gerekir" in text) == (name == "K7")
    assert "belt_drive" not in "\n".join(report(belt("type: v, ratio: 2, power_kw: 1, speed_rpm: 1450, service_factor: 1")))
