"""Kayış PDF raporu: metinler, renkler, sayfa düzeni (K1, K5, K7, K4, V7)."""
import re
from pathlib import Path

import pytest

pytest.importorskip("reportlab")
fitz = pytest.importorskip("pymupdf")

from belt_sizing.cad_model import BeltModelResult  # noqa: E402
from belt_sizing.pdf_report import SOURCES  # noqa: E402
from belt_sizing.pipeline import create_plots, write_pdf  # noqa: E402
from belt_sizing.report import (  # noqa: E402
    assumption_lines,
    calculation_sections,
    candidate_columns,
    candidate_rows,
    summary_rows,
    summary_text,
)
from shaft_sizing.text_report import JoinedLine, print_sections  # noqa: E402
from tests.kayis_ornekleri import belt, case, changed, design, example  # noqa: E402
from tests.test_kayis_belge import DOC  # noqa: E402

NAMES = ("K1", "K5", "K7", "K4", "V7")
GREEN, RED = "#006c10", "#b3261e"
STEP = BeltModelResult(Path("tahrik_kasnak.step"), (472064.06, 1512219.43), (3.39886, 10.888), ("Deneme uyarısı.",))
COUNTS = {"V7": 1}               # şekil sayısı, ötekilerde 4


def norm(text):
    return " ".join(text.split())


def squeeze(text):
    return "".join(text.split())


def make(folder, data, name="a", model=None):
    plan = design(data)
    path = write_pdf(plan, create_plots(plan, folder, name), folder / f"{name}_rapor.pdf", model)
    return plan, fitz.open(path)


def body(doc):
    """Alt bilgisiz metin."""
    return "\n".join(re.sub(r"Kayış-kasnak hesap raporu\s+Sayfa \d+ / \d+\s*", "", p.get_text()) for p in doc)


def spans(page):
    return [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]]


def steps_of(plan):
    """Raporun numaralı bölümleri, deneme tablosu PDF'teki gibi başlığıyla hücre hücre."""
    lines = []
    print_sections(calculation_sections(plan, lambda d, out: out(" ".join(
        cell for row in (candidate_columns(d.inp), *candidate_rows(d)) for cell in row))), lines.append)
    return lines


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    folder = tmp_path_factory.mktemp("pdf")
    made = {name: make(folder, case(name), name, STEP if name == "K1" else None) for name in NAMES}
    yield made
    for _, doc in made.values():
        doc.close()


@pytest.mark.parametrize("name", NAMES)
def test_pages_fonts_and_margins(reports, name):
    doc = reports[name][1]
    for i, page in enumerate(doc, start=1):
        text = page.get_text()
        assert f"Sayfa {i} / {len(doc)}" in text and text.count("Kayış-kasnak hesap raporu") == 1
        assert (round(page.rect.width), round(page.rect.height)) == (595, 842)
        assert all("DejaVuSans" in f[3] and f[1] == "ttf" for f in page.get_fonts())
        rects = [fitz.Rect(w[:4]) for w in page.get_text("words")]
        assert len(rects) > 7           # alt bilgi 7 sözcük; boş sayfa yok
        rects += [fitz.Rect(im["bbox"]) for im in page.get_image_info()]
        for r in rects:
            assert r.x0 >= 50 and r.x1 <= 595 - 50 and r.y0 >= 40 and r.y1 <= 842 - 20, (i, r)


@pytest.mark.parametrize("name", NAMES)
def test_no_heading_left_alone_at_page_bottom(reports, name):
    for i, page in enumerate(reports[name][1], start=1):
        last = max((s for s in spans(page) if s["bbox"][1] < 842 - 57), key=lambda s: s["bbox"][1])
        assert not ("Bold" in last["font"] and last["size"] > 9), (i, last["text"])


@pytest.mark.parametrize("name", NAMES)
def test_sections_are_in_order(reports, name):
    lines = [ln.strip() for ln in body(reports[name][1]).splitlines()]
    titles = [ln for ln in lines if re.fullmatch(r"[A-Z]\. \w.*", ln)]
    assert titles == ["A. Girdiler", "B. Hesaplar", "C. Özet", "D. Çizimler", "E. Varsayımlar", "F. Kaynaklar"]


@pytest.mark.parametrize("name", NAMES)
def test_every_calculation_step_is_there_once(reports, name):
    """B bölümü, rapordaki numaralı hesap bölümlerinin aynısıdır; girdiler ve özet tekrarlanmaz."""
    plan, doc = reports[name]
    text = squeeze(body(doc))
    steps = text[text.index("B.Hesaplar") + len("B.Hesaplar"):text.index("C.Özet")]
    assert steps == squeeze("".join(ln for ln in steps_of(plan) if not ln or set(ln) != {"-"}))
    assert ("Kontroller" in steps) == (name != "V7") and "KAYIŞ-KASNAKHESABI" not in text


@pytest.mark.parametrize("name", NAMES)
def test_tables_and_formulas_are_not_split(reports, name):
    plan, doc = reports[name]
    joined = {squeeze(ln) for ln in steps_of(plan) if isinstance(ln, JoinedLine)}
    for page in list(doc)[1:]:
        first = min(spans(page), key=lambda s: (round(s["bbox"][1]), s["bbox"][0]))
        row = "".join(s["text"] for s in spans(page) if abs(s["bbox"][1] - first["bbox"][1]) < 2)
        assert not any(j.startswith(squeeze(row)) for j in joined), row


@pytest.mark.parametrize("name", NAMES)
def test_every_table_is_on_one_page(reports, name):
    """Bölünen tablonun başlık satırı sonraki sayfada yinelenir."""
    lines = [ln.strip() for ln in body(reports[name][1]).splitlines()]
    assert lines.count("Değer") == 3 and lines.count("Büyüklük") == 3 + (name != "V7")
    assert lines.count("Durum") == (name in ("K1", "K7", "V7")) and lines.count("Hacim [mm³]") == (name == "K1")


def test_long_candidate_table_is_split_with_its_header(tmp_path):
    from dataclasses import replace
    plan = design(case("V7"))
    plan = replace(plan, candidates=plan.candidates * 3)
    with fitz.open(write_pdf(plan, [], tmp_path / "a.pdf")) as doc:
        lines = [ln.strip() for ln in body(doc).splitlines()]
        assert lines.count("Durum") == 2 and lines.count("SPC") == 3 * 8


def test_cover(reports):
    cover = norm(reports["K1"][1][0].get_text())
    report = example("govdeli")["report"]
    assert cover.startswith(f"Kayış-Kasnak Hesap Raporu {report['project']} Hazırlayan: {report['author']} Tarih: ")
    assert ("GENEL SONUÇ UYGUN Uyarı sayısı: 1 (1 uyarı, 0 not) Seçilen kayış: SPZ dar V kayışı, L = 1400 mm, z = 5 adet "
            "Eksen aralığı a = 382,9 mm, mil kuvveti Fr = 2764,4 N") in cover
    meta = reports["K1"][1].metadata
    assert (meta["title"], meta["author"]) == ("Kayış-Kasnak Hesap Raporu", report["author"])
    cover = norm(reports["K4"][1][0].get_text())
    assert "GENEL SONUÇ YETERSİZ Uyarı sayısı: 0" in cover and "Hazırlayan" not in cover and "Seçilen" not in cover
    assert "Kayış: Kösele HG düz kayış, b = 180 mm, L = 4148,8 mm" in norm(reports["K5"][1][0].get_text())
    assert "Seçilen kayış: H dişli kayış, zb = 60 diş, L = 762 mm, b = 50,8 mm" in norm(reports["K7"][1][0].get_text())


@pytest.mark.parametrize("name, status, color", [
    ("K1", "UYGUN", GREEN), ("K5", "UYGUN", GREEN), ("K7", "UYGUN", GREEN), ("K4", "YETERSİZ", RED), ("V7", "YETERSİZ", RED)])
def test_result_and_its_color(reports, name, status, color):
    plan, doc = reports[name]
    fills = {"#" + "".join(f"{round(255 * c):02x}" for c in d["fill"]) for d in doc[0].get_drawings() if d.get("fill")}
    assert plan.status == status and fills == {color}
    colored = [(s["text"].strip(), f"#{s['color']:06x}") for p in list(doc)[1:] for s in spans(p) if "Bold" in s["font"]
               and s["text"].strip() in ("UYGUN", "YETERSİZ")]
    assert colored == [(status, color)]


def test_no_selection_is_still_a_report(reports):
    plan, doc = reports["V7"]
    cover, text = norm(doc[0].get_text()), norm(body(doc))
    assert plan.result is None
    assert "YETERSİZ Denenen kesit ve çapların hiçbiri uygun değil." in cover and "Uyarı sayısı" not in cover and "Fr" not in cover
    assert "SPC 224 900 1063,0 4000 3,52 5,837 72,768 73 uygun değil: kayış sayısı" in text
    assert "YETERSİZ gerekçeleri • Denenen kesit ve çapların hiçbiri uygun değil. Denemeler B bölümündeki tablodadır." in text
    assert "Şekil 1. Seçim diyagramı" in text and "Şekil 2" not in text and "Özet tablo" not in text


def test_nothing_to_try_is_still_a_report(tmp_path):
    """Bu devirde hiçbir hatve denenemez: tablo da yoktur."""
    plan, doc = make(tmp_path, belt("type: timing, power_kw: 1, speed_rpm: 9000, ratio: 2, service_factor: 1"))
    text = norm(body(doc))
    assert plan.candidates == () and text.count("Bu devirde denenebilecek hatve yok.") == 3
    assert "Denemeler B" not in text and "Durum" not in text


def test_input_tables(reports, tmp_path):
    expected = {
        "K1": ("Güç P 11 kW (girildi)", "Küçük kasnağın devri n1 1450 d/dk (girildi)",
               "İşletme faktörü C 1,3 (tablodan: normal kalkış, ağır iş makinesi, günde 12 saat)", "Kayış türü dar V kayışı",
               "Kesit program seçer", "Kayış sayısı z program seçer, en çok 5 (varsayılan)", "Küçük kasnağın çapı d1 program seçer",
               "Büyük kasnağın çapı d2 istenen oran d2/d1 = 2,5 (girildi), standart çaplardan",
               "Eksen aralığı a d1 + d2 dolayında, program seçer", "Göbek deliği küçük kasnakta 42 mm, büyük kasnakta 50 mm (girildi)",
               "Gövde iki kasnakta da yer varsa perdeli (varsayılan)", "Göbek çapı (perdeli gövdede) iki kasnakta da 2·delik (varsayılan)",
               "Yoğunluk iki kasnakta da 7200 kg/m³ (varsayılan)"),
        "K5": ("Malzeme Kösele HG: σem = 4,5 MPa", "Sürtünme katsayısı μ 0,3 (tablodan)", "Kalınlık s 7 mm (girildi)",
               "Genişlik b program seçer", "Sarılış düz (varsayılan)", "Küçük kasnağın çapı d1 250 mm (girildi)",
               "Eksen aralığı a 1300 mm (girildi)", "Feder yuvası iki kasnakta da yok (varsayılan)"),
        "K7": ("Kayış türü dişli kayış", "Hatve program seçer", "Küçük kasnağın diş sayısı z1 program seçer",
               "Büyük kasnağın diş sayısı z2 istenen oran z2/z1 = 2 (girildi)", "küçük kasnakta b = 8 mm, t2 = 3,3 mm (DIN 6885)"),
        "K4": ("Kesit SPZ (girildi)", "İşletme faktörü C 1,1 (girildi)", "Küçük kasnağın çapı d1 63 mm (girildi)"),
        "V7": ("Kasnak gövdesi deliksiz ve dolu (varsayılan)", "Yoğunluk iki kasnakta da 7200 kg/m³ (varsayılan)")}
    for name, rows in expected.items():
        text = norm(body(reports[name][1]))
        for row in rows:
            assert row in text, row
    assert "Göbek" not in norm(reports["V7"][1][1].get_text())
    for name, rows in {
            "F1": ("Sarılış çapraz (girildi)", "Büyük kasnağın çapı d2 300 mm (girildi)"),
            "F2": ("Küçük kasnaktaki tork T1 90 N·m (girildi)", "Malzeme σem = 6 MPa", "(girildi) Sürtünme katsayısı μ 0,4 (girildi)"),
            "V1": ("Kayış sayısı z 3 (girildi)",), "V8": ("Kayış sayısı z program seçer, en çok 3 (girildi)",),
            "V2": ("Eldeki kayışın etken boyu L 1337 mm (girildi)", "Eksen aralığı a eldeki kayışın boyundan bulunur"),
            "T7": ("Hatve XL, p = 5,08 mm (girildi)", "Eldeki kayışın diş sayısı zb 83 (girildi)", "Küçük kasnağın diş sayısı z1 16 (girildi)",
                   "Büyük kasnağın diş sayısı z2 40 (girildi)", "Eksen aralığı a eldeki kayışın boyundan bulunur"),
            "T1": ("Genişlik b 25,4 mm (girildi)", "İstenen eksen aralığı a0 250 mm (girildi); en yakın standart boy seçilir")}.items():
        plan = design(case(name))
        with fitz.open(write_pdf(plan, [], tmp_path / f"{name}.pdf")) as doc:
            text = norm(body(doc))
        for row in rows:
            assert row in text, row
        assert "Çizim eklenmedi." in text


@pytest.mark.parametrize("name", ["K1", "K5", "K7", "K4"])
def test_summary(reports, name):
    plan, doc = reports[name]
    text = norm(body(doc))
    summary = text[text.index("C. Özet"):text.index("D. Çizimler")]
    assert norm(summary_text(plan.inp, plan.result)) in summary
    for row in summary_rows(plan.inp, plan.result):
        assert " ".join(row) in summary, row
    assert ("YETERSİZ gerekçeleri" in summary) == bool(plan.result.failures) == (name == "K4")
    for item in (*plan.result.failures, *(f"{n.kind}: {n.text}" for n in plan.result.notices)):
        assert summary.count(norm(item)) == 1, item
    count = len(plan.result.notices) + (name == "K1")
    assert f"Uyarılar ve notlar ({count})" in summary and ("Uyarı yok." in summary) == (count == 0)


@pytest.mark.parametrize("name", NAMES)
def test_figures(reports, name):
    doc = reports[name][1]
    text = norm(body(doc))
    part = text[text.index("D. Çizimler"):text.index("E. Varsayımlar")]
    titles = {"K1": ("Kayış düzeni", "Kasnak kesitleri", "Yiv ayrıntısı", "Seçim diyagramı"),
              "K5": ("Kayış düzeni", "Kasnak kesitleri", "Kayış boyunca gerilme", "Güç ve hız"),
              "K7": ("Kayış düzeni", "Kasnak kesitleri", "Diş boşluğu", "Seçim diyagramı"),
              "K4": ("Kayış düzeni", "Kasnak kesitleri", "Yiv ayrıntısı", "Seçim diyagramı"), "V7": ("Seçim diyagramı",)}[name]
    assert part.count("Şekil") == len(titles) == sum(len(p.get_image_info()) for p in doc) == COUNTS.get(name, 4)
    for i, title in enumerate(titles, start=1):
        assert f"Şekil {i}. {title}" in part


def test_step_model(reports, tmp_path):
    text = norm(body(reports["K1"][1]))
    assert ("Küçük kasnak 472064,1 7200 3,399 tahrik_kasnak.step Büyük kasnak 1512219,4 7200 10,89 tahrik_kasnak.step") in text
    assert "UYARI: Deneme uyarısı." in text and "STEP modeli" not in body(reports["K5"][1])
    # hesabın zaten verdiği uyarı ikinci kez yazılmaz
    plan = design(case("K12"))
    (known,) = [n.text for n in plan.result.notices]
    model = BeltModelResult(Path("a.step"), (1.0, 1.0), (1.0, 1.0), (known,))
    with fitz.open(write_pdf(plan, [], tmp_path / "a.pdf", model)) as doc:
        assert norm(body(doc)).count(norm(known)) == 1 and "Uyarı sayısı: 1 (1 uyarı, 0 not)" in norm(doc[0].get_text())
        assert norm(plan.result.failures[0]) in norm(body(doc))


@pytest.mark.parametrize("name", NAMES)
def test_assumptions_and_sources(reports, name):
    plan, doc = reports[name]
    assumptions, sources = norm(body(doc)).split("E. Varsayımlar")[1].split("F. Kaynaklar")
    for item in assumption_lines(plan.inp):
        assert norm(item) in assumptions, item
    own = {"K1": ("ISO 5292", "DIN 2211", "DIN 6885", "Optibelt"), "K5": ("ISO 22 ve ISO 100",),
           "K7": ("ISO 5295", "ISO 5294", "DIN 6885"), "K4": ("ISO 5292", "DIN 2211", "DIN 6885", "Optibelt"),
           "V7": ("ISO 5292", "DIN 2211", "Optibelt")}[name]
    known = ("ISO 5292", "ISO 5295", "DIN 2211", "ISO 5294", "ISO 22 ve ISO 100", "DIN 6885", "Optibelt")
    assert {word for word in known if word in sources} == set(own)
    assert "uygunluk belgesi değildir" in sources


def test_sources_match_the_document():
    document = DOC.split("## Kaynaklar")[1].replace("*", "")
    assert [line[2:] for line in document.strip().splitlines()] == [source for _, source in SOURCES]


def test_names_are_escaped(tmp_path):
    data = changed(example("duz"), material={"allowable_stress_mpa": 4, "bending_modulus_mpa": 60, "density_kg_m3": 1000},
                   friction=0.3)
    data["report"] = {"project": "A <b>& B", "author": "C & <i>D"}
    cover = norm(make(tmp_path, data)[1][0].get_text())
    assert "A <b>& B Hazırlayan: C & <i>D" in cover and "Kayış: Düz kayış, b = " in cover


def test_step_table_has_both_densities(tmp_path):
    plan, model = design(case("K6")), BeltModelResult(Path("a.step"), (1000.0, 2000.0), (3.0, 4.0), ())
    with fitz.open(write_pdf(plan, [], tmp_path / "a.pdf", model)) as doc:
        assert "Küçük kasnak 1000,0 7850 3,000 a.step Büyük kasnak 2000,0 2700 4,000 a.step" in norm(body(doc))
