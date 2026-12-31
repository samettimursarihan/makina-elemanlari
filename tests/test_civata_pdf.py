"""Cıvata PDF raporu: metinler, renkler, sayfa düzeni, gerçek tablolar (kapak, konsol, contali, B7, S1, 60 cıvata)."""
import re

import pytest

pytest.importorskip("reportlab")
fitz = pytest.importorskip("pymupdf")

from bolt_sizing import design_joint, parse_bolt_input  # noqa: E402
from bolt_sizing.pdf_report import SOURCES  # noqa: E402
from bolt_sizing.pipeline import create_plots, write_pdf  # noqa: E402
from bolt_sizing.report import (  # noqa: E402
    advice_lines,
    assumption_lines,
    calculation_sections,
    check_lines,
    summary_rows,
    summary_text,
)
from shaft_sizing.text_report import JoinedLine, plain, print_sections  # noqa: E402
from tests.civata_ornekleri import NAMES as EVERY  # noqa: E402
from tests.civata_ornekleri import joint_design  # noqa: E402
from tests.test_civata_belge import DOC  # noqa: E402
from tests.test_civata_girdi import parse  # noqa: E402
from tests.test_kayis_pdf import norm, spans, squeeze  # noqa: E402

NAMES = ("kapak", "konsol", "contali", "B7", "S1", "60 cıvata")
GREEN, RED = "#006c10", "#b3261e"
FIGURES = {"kapak": 3, "konsol": 4, "contali": 3, "B7": 3, "S1": 0, "60 cıvata": 3}


def body(doc):
    """Alt bilgisiz metin."""
    return "\n".join(re.sub(r"Cıvata bağlantısı hesap raporu\s+Sayfa \d+ / \d+\s*", "", p.get_text()) for p in doc)


def steps_of(design):
    """Raporun numaralı bölümleri; tablolar PDF'teki gibi hücre hücre."""
    lines = []
    print_sections(calculation_sections(design, lambda out, rows, left: out(" ".join(c for row in rows for c in row))), lines.append)
    return lines


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    folder, made = tmp_path_factory.mktemp("pdf"), {}
    for number, name in enumerate(NAMES):
        design = joint_design(name)
        images = create_plots(design, folder, f"a{number}")
        made[name] = design, fitz.open(write_pdf(design, images, folder / f"a{number}.pdf"))
    yield made
    for _, doc in made.values():
        doc.close()


@pytest.mark.parametrize("name", NAMES)
def test_pages_fonts_and_margins(reports, name):
    doc = reports[name][1]
    for i, page in enumerate(doc, start=1):
        text = page.get_text()
        assert f"Sayfa {i} / {len(doc)}" in text and text.count("Cıvata bağlantısı hesap raporu") == 1
        assert (round(page.rect.width), round(page.rect.height)) == (595, 842)
        assert all("DejaVuSans" in f[3] and f[1] == "ttf" for f in page.get_fonts())
        rects = [fitz.Rect(w[:4]) for w in page.get_text("words")]
        assert len(rects) > 8                    # alt bilgi 8 sözcük; boş sayfa yok
        rects += [fitz.Rect(im["bbox"]) for im in page.get_image_info()]
        for r in rects:
            assert r.x0 >= 50 and r.x1 <= 595 - 50 and r.y0 >= 40 and r.y1 <= 842 - 20, (i, r)


@pytest.mark.parametrize("name", NAMES)
def test_no_heading_left_alone_at_page_bottom(reports, name):
    for i, page in enumerate(reports[name][1], start=1):
        last = max((s for s in spans(page) if s["bbox"][1] < 842 - 57), key=lambda s: s["bbox"][1])
        assert not ("Bold" in last["font"] and last["size"] > 9), (i, last["text"])
        assert not last["text"].startswith("Cıvata cıvata"), i           # tablonun adı da


@pytest.mark.parametrize("name", NAMES)
def test_sections_are_in_order(reports, name):
    lines = [ln.strip() for ln in body(reports[name][1]).splitlines()]
    titles = [ln for ln in lines if re.fullmatch(r"[A-Z]\. \w.*", ln)]
    assert titles == ["A. Girdiler", "B. Hesaplar", "C. Özet", "D. Çizimler", "E. Varsayımlar", "F. Kaynaklar"]


def header_rows(design):
    """Raporun tablolarının başlık satırları, boşluksuz."""
    found = []
    print_sections(calculation_sections(design, lambda out, rows, left: found.append(squeeze("".join(rows[0])))), lambda _: None)
    return found


@pytest.mark.parametrize("name", NAMES)
def test_every_calculation_step_is_there_once(reports, name):
    """B bölümü, rapordaki numaralı hesap bölümlerinin aynısıdır; yalnız bölünen tablonun başlığı yinelenir."""
    design, doc = reports[name]
    text = squeeze(body(doc))
    steps = text[text.index("B.Hesaplar") + len("B.Hesaplar"):text.index("C.Özet")]
    wanted = squeeze("".join(ln for ln in steps_of(design) if not ln or set(ln) != {"-"}))
    for header in header_rows(design):
        assert steps.count(header) >= 1
        steps, wanted = steps.replace(header, ""), wanted.replace(header, "")
    assert steps == wanted
    assert ("Kontroller" in steps) == (name != "S1") and "CIVATABAĞLANTISIHESABI" not in text


@pytest.mark.parametrize("name", NAMES)
def test_formulas_are_not_split(reports, name):
    design, doc = reports[name]
    joined = {squeeze(ln) for ln in steps_of(design) if isinstance(ln, JoinedLine)}
    for page in list(doc)[1:]:
        first = min(spans(page), key=lambda s: (round(s["bbox"][1]), s["bbox"][0]))
        row = "".join(s["text"] for s in spans(page) if abs(s["bbox"][1] - first["bbox"][1]) < 2)
        assert not row.lstrip().startswith(("=", "≤")) and not any(j.startswith(squeeze(row)) for j in joined), row


def rows_starting(page, words):
    """Sayfada bu sözcükle başlayan satırların yüksekliği."""
    return sorted(s["bbox"][1] for s in spans(page) if s["text"].strip() == words and s["bbox"][0] < 80)


def test_long_tables_are_split_with_their_header(reports):
    """60 cıvata: yük tablosu ve kalan ön gerilme tablosu bölünür; her sayfada satırların üstünde başlık vardır."""
    doc, seen = reports["60 cıvata"][1], 0
    for page in doc:
        rows = [s for s in spans(page) if s["bbox"][0] < 80 and s["size"] == 7.5 and s["text"].strip().isdigit()]
        heads = rows_starting(page, "Cıvata")
        if rows:
            seen += len(rows)
            assert heads and min(s["bbox"][1] for s in rows) > heads[0]
    assert seen == 120
    lines = [ln.strip() for ln in body(doc).splitlines()]
    assert lines.count("Qx [N]") == 2 and lines.count("Fkal [N]") == 2 and lines.count("← en çok zorlanan") == 1


def test_longest_lists_fit_the_pages(tmp_path):
    """200 cıvatanın yerleri ve sınırsız şaft tablosu: tablo satırı sayfada bölünemez, liste satırlara ayrılır."""
    places = [[-1000.123 - 7.001 * i, -2000.457 - 3.003 * (i % 13)] for i in range(200)]
    shank = [[round(11 - 0.001 * i, 3), 0.1] for i in range(400)]
    design = design_joint(parse(size="M12", grade="8.8", group={"positions_mm": places, "force_n": [0, 0, 9000], "point_mm": [-1700, -2018, 0]},
                                grip={"layers": [20, 20]}, bolt={"segments_mm": shank}))
    with fitz.open(write_pdf(design, [], tmp_path / "r.pdf")) as doc:
        text = norm(" ".join(page.get_text() for page in doc))
    inputs = text.split("B. Hesaplar")[0]
    assert all(f"{i}: ({plain(x)}; {plain(y)})" in inputs for i, (x, y) in enumerate(places, start=1))
    assert inputs.count("× 0,1 mm") == 400 and inputs.count("Cıvata grubu, yerler") == inputs.count("Cıvatanın şaftı") == 1


@pytest.mark.parametrize("name", ["kapak", "konsol", "contali", "B7", "S1"])
def test_short_tables_are_on_one_page(reports, name):
    lines = [ln.strip() for ln in body(reports[name][1]).splitlines()]
    assert lines.count("Değer") == 4 + (name != "S1")
    assert lines.count("Durum") == (name in ("kapak", "konsol", "S1"))
    assert lines.count("Qx [N]") == lines.count("← en çok zorlanan") == (name == "konsol")


def test_cover(reports, tmp_path):
    cover = norm(reports["kapak"][1][0].get_text())
    assert cover.startswith("Cıvata Bağlantısı Hesap Raporu Tarih: ") and "Hazırlayan" not in cover
    assert ("GENEL SONUÇ UYGUN Uyarı sayısı: 0 (0 uyarı, 0 not) Seçilen cıvata: 8 × M10, kalite 8.8, l = 60 mm "
            "Ms = 38,4 N·m, FM = 18,4 kN") in cover
    meta = reports["kapak"][1].metadata
    assert (meta["title"], meta["author"]) == ("Cıvata Bağlantısı Hesap Raporu", "")
    cover = norm(reports["B7"][1][0].get_text())
    assert "YETERSİZ Uyarı sayısı: 1 (1 uyarı, 0 not) Cıvata: 1 × M12×1,25, kalite 12.9, l = 35 mm" in cover
    data = {"size": "M10", "grade": "8.8", "preload": {"torque_nm": 40}}
    design = design_joint(parse_bolt_input({"bolted_joint": data, "report": {"project": "A <b>& B", "author": "C & <i>D"}}))
    with fitz.open(write_pdf(design, [], tmp_path / "a.pdf")) as doc:
        assert "A <b>& B Hazırlayan: C & <i>D" in norm(doc[0].get_text())
        text = norm(body(doc))
    assert "Yük yok; yalnız sıkma hesaplanır" in text and "Çizim eklenmedi." in text and "Sıkılan parçalar girilmedi" in text


@pytest.mark.parametrize("name, status, color", [("kapak", "UYGUN", GREEN), ("contali", "UYGUN", GREEN), ("B7", "YETERSİZ", RED),
                                                 ("S1", "YETERSİZ", RED)])
def test_result_and_its_color(reports, name, status, color):
    design, doc = reports[name]
    fills = {"#" + "".join(f"{round(255 * c):02x}" for c in d["fill"]) for d in doc[0].get_drawings() if d.get("fill")}
    assert design.status == status and fills == {color}
    colored = [(s["text"].strip(), f"#{s['color']:06x}") for p in list(doc)[1:] for s in spans(p) if "Bold" in s["font"]
               and s["text"].strip() in ("UYGUN", "YETERSİZ")]
    assert colored == [(status, color)]


def test_no_selection_is_still_a_report(reports):
    design, doc = reports["S1"]
    cover, text = norm(doc[0].get_text()), norm(body(doc))
    assert "YETERSİZ Denenen ölçü ve kalitelerin hiçbiri uygun değil." in cover and "Uyarı sayısı" not in cover and "Ms" not in cover
    assert text.count("delik parçaya sığmıyor") == 3 + 2 and "Çizim eklenmedi." in text and "Şekil" not in text
    summary = text[text.index("C. Özet"):]
    for line in advice_lines(design):
        assert norm(line) in summary


def test_input_tables(reports, tmp_path):
    expected = {
        "kapak": ("Eksenel yük basınçtan: p; D 10 bar; 250 mm (girildi)", "Yük oranı R 0 (girildi); yük sıfırla en büyük değeri arasında değişir",
                  "Ölçü program seçer", "Kalite 8.8 (girildi)", "Cıvata sayısı z 8 (girildi)", "Karşı diş somun (varsayılan)",
                  "Sürtünme katsayısı, dişte 0,15 (varsayılan)", "Baş altı sürtünme çapı DK 1,4·d (varsayılan)",
                  "1. parça 20 mm (girildi), E = 210000 MPa (varsayılan)", "Parçaların dış çapı DA geniş (varsayılan)",
                  "Delik çapı dh tablodan", "Cıvata boyu l program seçer", "Ön gerilme yükten bulunur (varsayılan)",
                  "Yüzey pürüzlülüğü Rz 16 µm (girildi); oturma tablodan", "İstenen akma emniyeti 1,1 (varsayılan)",
                  "Yorulma dayanımı σA tablodan", "Dişte izin verilen yüzey basıncı girilmedi, denetlenmez"),
        "konsol": ("Cıvata grubu, yerler (x; y) [mm] 1: (-60; 80); 2: (60; 80); 3: (-60; -80); 4: (60; -80) (girildi)",
                   "Kuvvet Fx; Fy; Fz 0; -9000; 2000 N (girildi)", "Etkidiği nokta X; Y; Z 0; 0; 260 mm (girildi)",
                   "Cıvata sayısı z 4 (girildi)", "Parçalar arasındaki sürtünme μT 0,2 (girildi)", "Sürtünen yüzey sayısı i 1 (varsayılan)",
                   "Oturma hesaba katılmaz (varsayılan)", "İstenen kayma emniyeti 1,5 (varsayılan)"),
        "contali": ("Karşı diş gövdeye vidalanır, derinlik 24 mm (girildi)", "Gövdenin malzemesi GG25 (girildi)",
                    "Conta 2 mm, E = 1500 MPa, bir cıvataya düşen alan 1800 mm² (girildi)", "1. parça 24 mm (girildi), E = 110000 MPa (girildi)",
                    "Kalması istenen sıkma kuvveti Fmin 5000 N (girildi)", "Ön gerilme akma sınırının 0,6 katı (girildi)",
                    "Sürtünme katsayısı, baş altında 0,14 (girildi)"),
        "B7": ("Dişte izin verilen yüzey basıncı 300 MPa (girildi)", "Toplam eksenel yük F 20000 N (girildi)", "Toplam enine yük FQ 3000 N (girildi)"),
        "60 cıvata": ("Rijitlik oranı CD/Cz 5 (girildi)", "Ön gerilme sıkma momenti Ms = 80 N·m (girildi)")}
    for name, rows in expected.items():
        text = norm(body(reports[name][1]))
        for row in rows:
            assert row in text, row
    more = {"uzar": ("Cıvatanın şaftı Ø9 × 52 mm; dişli kısım (d3) × 18 mm (girildi)", "Parçaların dış çapı DA 36 mm (girildi)", "Oturma δo 8 µm (girildi)"),
            "B8": ("Delik çapı dh 10,5 mm (girildi)", "Başın oturma çapı dw 16 mm (girildi)", "Cıvata boyu l 48 mm (girildi)"),
            "B10": ("Yorulma dayanımı σA 38 MPa (girildi)",), "B4": ("faktörü n 0,5 (girildi)",),
            "B11": ("Parçaların rijitliği CD 1500000 N/mm (girildi)", "modülü E 200000 MPa (girildi)"),
            "B13": ("Eşdeğer silindirin alanı AD 400 mm² (girildi)", "DK 15 mm (girildi)", "dişte 0,12 (girildi)", "baş altında 0,16 (girildi)")}
    for number, (name, rows) in enumerate(more.items()):
        with fitz.open(write_pdf(joint_design(name), [], tmp_path / f"{number}.pdf")) as doc:
            text = norm(body(doc))
        for row in rows:
            assert row in text, row


@pytest.mark.parametrize("name", ["kapak", "konsol", "contali", "B7", "60 cıvata"])
def test_summary(reports, name):
    design, doc = reports[name]
    r, text = design.result, norm(body(doc))
    summary = text[text.index("C. Özet"):text.index("D. Çizimler")]
    assert norm(summary_text(r)) in summary
    for row in summary_rows(design.inp, r):
        assert " ".join(row) in summary, row
    assert ("YETERSİZ gerekçeleri" in summary) == bool(r.failures) == (name == "B7")
    for item in (*r.failures, *(f"{n.kind}: {n.text}" for n in r.notices), *check_lines(design.inp, r)):
        assert summary.count(norm(item)) == 1, item
    assert f"Uyarılar ve notlar ({len(r.notices)})" in summary and ("Uyarı yok." in summary) == (not r.notices)


@pytest.mark.parametrize("name", NAMES)
def test_figures(reports, name):
    doc = reports[name][1]
    text = norm(body(doc))
    part = text[text.index("D. Çizimler"):text.index("E. Varsayımlar")]
    titles = [t for t, wanted in (("Cıvata grubu", name in ("konsol", "60 cıvata")), ("Bağlantı kesiti", name not in ("S1", "60 cıvata")),
                                  ("Ön gerilme üçgeni", name != "S1"), ("Emniyetler", name != "S1")) if wanted]
    assert part.count("Şekil") == len(titles) == sum(len(p.get_image_info()) for p in doc) == FIGURES[name]
    for i, title in enumerate(titles, start=1):
        assert f"Şekil {i}. {title}" in part


def test_assumptions_and_sources(reports):
    for design, doc in reports.values():
        assumptions, sources = norm(body(doc)).split("E. Varsayımlar")[1].split("F. Kaynaklar")
        for item in assumption_lines(design.inp):
            assert norm(item) in assumptions, item
        assert all((source in sources) == shown for shown, source in SOURCES) and "uygunluk belgesi değildir" in sources
        for word in ("Gediktaş", "İTÜ", "Ders", "kitap"):
            assert word not in norm(body(doc)), word


def test_sources_match_the_document():
    document = DOC.split("## Kaynaklar")[1].replace("*", "")
    assert [line[2:] for line in document.strip().splitlines()] == [source for _, source in SOURCES]


def test_every_design_makes_a_report(tmp_path):
    for number, name in enumerate(EVERY):
        with fitz.open(write_pdf(joint_design(name), [], tmp_path / f"{number}.pdf")) as doc:
            assert joint_design(name).status in doc[0].get_text(), name
