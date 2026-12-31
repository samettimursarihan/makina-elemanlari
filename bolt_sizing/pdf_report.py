"""Cıvata bağlantısı hesabının PDF raporu (reportlab, A4).

Hesap yapmaz: adımlar terminal raporunun bölümlerinden, tablolar sonuç nesnelerinden alınır.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.platypus import CondPageBreak, Paragraph

from shaft_sizing.pdf_base import (
    BODY,
    H2,
    SECTION_ROOM,
    WIDTH,
    build_pdf,
    bullets,
    calc_flow,
    cover,
    figures,
    headed_table,
    notice_count,
    notice_flow,
    register_fonts,
    section,
    status_color,
    status_markup,
    style,
    table,
    whole_table,
)
from shaft_sizing.text_report import ASSUMED, FROM_TABLE, GIVEN, Out, plain, print_sections

from .design import FRICTION_DIAMETER
from .models import JointDesign, JointInput
from .report import (
    LEVELS,
    NO_SELECTION,
    advice_lines,
    assumption_lines,
    bolt_text,
    calculation_sections,
    check_lines,
    preload_text,
    segment_text,
    size_text,
    source_of,
    summary_rows,
    summary_text,
    tightening_text,
)

SOURCES = (                      # (raporda da yazılır mı, kaynak)
    (True, "DIN 13: metrik diş"),
    (True, "ISO 4014, ISO 4032 ve ISO 273: cıvata başı, somun ve delik"),
    (True, "ISO 898-1: cıvata kaliteleri"),
    (True, "VDI 2230: eşdeğer silindir, oturma, yorulma dayanımı ve vidalama derinliği"),
    (False, "M. Gediktaş ve ark., Makina Elemanları Problemleri: sayısal karşılaştırma örnekleri"),
    (False, "İTÜ Makina Elemanları I uygulamaları: sayısal karşılaştırma örnekleri"),
)
DISCLAIMER = "Bu rapor standartlara uygunluk belgesi değildir."
CHOSEN = "program seçer"
PLACE = "\0"                     # hesap satırları arasında tabloların yeri; ardında tablonun sırası
SHORT = 25                       # bundan kısa tablo bölünmez
LISTED = 20                      # girdi tablosunun bir satırına yazılan cıvata ya da şaft parçası; satır sayfada bölünemez
TABLE_NAME = style("tablename", 9, spaceBefore=6, spaceAfter=3)
Rows = list[list[str]]


# ------------------------------------------------------------------ A. girdiler

def _given(text: str) -> str:
    return f"{text} ({GIVEN})"


def _listed(name: str, items: list[str]) -> Rows:
    """Girilen liste; uzunsa birkaç satırda."""
    return [["" if start else name, _given("; ".join(items[start:start + LISTED]))] for start in range(0, len(items), LISTED)]


def _load_rows(inp: JointInput) -> Rows:
    rows = []
    if inp.group is not None:
        places = [f"{i}:\u00a0({plain(x)};\u00a0{plain(y)})" for i, (x, y) in enumerate(inp.group.positions, start=1)]
        rows += [*_listed("Cıvata grubu, yerler (x; y) [mm]", places),
                 ["Kuvvet Fx; Fy; Fz", _given("; ".join(map(plain, inp.group.force)) + " N")],
                 ["Etkidiği nokta X; Y; Z", _given("; ".join(map(plain, inp.group.point)) + " mm")]]
    if inp.pressure is not None:
        rows.append(["Eksenel yük basınçtan: p; D", _given(f"{plain(inp.pressure[0])} bar; {plain(inp.pressure[1])} mm")])
    elif inp.axial is not None:
        rows.append(["Toplam eksenel yük F", _given(f"{plain(inp.axial)} N")])
    if inp.shear is not None:
        rows.append(["Toplam enine yük FQ", _given(f"{plain(inp.shear)} N")])
    if not (inp.has_axial or inp.has_shear):
        return [["Yük", "yok; yalnız sıkma hesaplanır"]]
    level = LEVELS.get(inp.load_ratio, "en küçük yük en büyüğün R katıdır")
    rows.append(["Yük oranı R", f"{plain(inp.load_ratio)} ({source_of(inp, 'load_ratio')}); {level}"])
    if inp.has_axial:
        rows.append(["Yükün etkidiği düzlemlerin faktörü n", f"{plain(inp.load_plane_factor)} ({source_of(inp, 'load_plane_factor')})"])
        rows.append(["Kalması istenen sıkma kuvveti Fmin", f"{plain(inp.min_clamp)} N ({source_of(inp, 'min_clamp_n')})"])
    elif inp.min_clamp:
        rows.append(["Kalması istenen sıkma kuvveti Fmin", _given(f"{plain(inp.min_clamp)} N")])
    if inp.has_shear:
        rows += [["Parçalar arasındaki sürtünme μT", f"{plain(inp.joint_friction)} ({source_of(inp, 'joint.friction')})"],
                 ["Sürtünen yüzey sayısı i", f"{inp.surfaces} ({source_of(inp, 'joint.surfaces')})"]]
    return rows


def _bolt_rows(inp: JointInput) -> Rows:
    rows = [["Ölçü", CHOSEN if inp.size is None else _given(size_text(inp.size))],
            ["Kalite", CHOSEN if inp.grade is None else _given(inp.grade)],
            ["Cıvata sayısı z", f"{inp.count} ({GIVEN if inp.group else source_of(inp, 'count')})"]]
    if inp.tapped is None:
        rows.append(["Karşı diş", f"somun ({ASSUMED})"])
    else:
        rows.append(["Karşı diş", _given(f"gövdeye vidalanır, derinlik {plain(inp.tapped.depth)} mm")])
        rows.append(["Gövdenin malzemesi", _given(inp.tapped.material) if inp.tapped.material else "girilmedi, derinlik denetlenmez"])
    friction = source_of(inp, "friction")
    rows += [["Sürtünme katsayısı, dişte", f"{plain(inp.thread_friction)} ({friction})"],
             ["Sürtünme katsayısı, baş altında", f"{plain(inp.head_friction)} ({friction})"],
             ["Baş altı sürtünme çapı DK", f"{plain(FRICTION_DIAMETER)}·d ({ASSUMED})" if inp.bearing_friction_diameter is None else
              _given(f"{plain(inp.bearing_friction_diameter)} mm")]]
    if inp.has_axial and inp.load_ratio != 1:
        rows.append(["Yorulma dayanımı σA", FROM_TABLE if inp.fatigue_limit is None else _given(f"{plain(inp.fatigue_limit)} MPa")])
    rows.append(["Dişte izin verilen yüzey basıncı", "girilmedi, denetlenmez" if inp.thread_pressure is None else
                 _given(f"{plain(inp.thread_pressure)} MPa")])
    return rows


def _grip_rows(inp: JointInput) -> Rows:
    grip = inp.grip
    if grip is None:
        return [["Rijitlik oranı CD/Cz", _given(plain(inp.stiffness_ratio))]] if inp.stiffness_ratio is not None else \
            [["Sıkılan parçalar", "girilmedi"]]
    rows = [[f"{i}. parça", f"{_given(f'{plain(layer.thickness)} mm')}, E = {plain(layer.modulus)} MPa "
             f"({GIVEN if layer.given else ASSUMED})"] for i, layer in enumerate(grip.layers, start=1)]
    if grip.gasket is not None:
        rows.append(["Conta", _given(f"{plain(grip.gasket.thickness)} mm, E = {plain(grip.gasket.modulus)} MPa, bir cıvataya düşen alan "
                                     f"{plain(grip.gasket.area)} mm²")])
    if grip.stiffness is not None:
        rows.append(["Parçaların rijitliği CD", _given(f"{plain(grip.stiffness)} N/mm")])
    elif grip.area is not None:
        rows.append(["Eşdeğer silindirin alanı AD", _given(f"{plain(grip.area)} mm²")])
    else:
        rows.append(["Parçaların dış çapı DA", f"geniş ({ASSUMED})" if grip.outer_diameter is None else
                     _given(f"{plain(grip.outer_diameter)} mm")])
    for name, value in (("Delik çapı dh", grip.hole), ("Başın oturma çapı dw", grip.bearing_diameter)):
        rows.append([name, FROM_TABLE if value is None else _given(f"{plain(value)} mm")])
    body = inp.bolt
    if body.segments is not None:
        rows += _listed("Cıvatanın şaftı", [f"{segment_text(d)} × {plain(length)} mm" for d, length in body.segments])
    else:
        rows.append(["Cıvata boyu l", CHOSEN if body.length is None else _given(f"{plain(body.length)} mm")])
    rows.append(["Cıvatanın elastiklik modülü E", f"{plain(body.modulus)} MPa ({source_of(inp, 'bolt.modulus_mpa')})"])
    return rows


def _preload_rows(inp: JointInput) -> Rows:
    rows = [["Ön gerilme", preload_text(inp)]]
    if inp.settling is None:
        rows.append(["Oturma", f"hesaba katılmaz ({ASSUMED})"])
    elif inp.settling.loss is not None:
        rows.append(["Oturma δo", _given(f"{plain(inp.settling.loss)} µm")])
    else:
        rows.append(["Yüzey pürüzlülüğü Rz", _given(f"{plain(inp.settling.roughness)} µm") + "; oturma tablodan"])
    wanted = [("akma", inp.yield_safety, "yield")]
    if inp.has_axial and inp.load_ratio != 1:
        wanted.append(("yorulma", inp.fatigue_safety, "fatigue"))
    if inp.has_shear:
        wanted.append(("kayma", inp.slip_safety, "slip"))
    return [*rows, *([f"İstenen {name} emniyeti", f"{plain(value)} ({source_of(inp, f'safety.{key}')})"] for name, value, key in wanted)]


def _inputs(inp: JointInput) -> list:
    flow, heading = [], section("A. Girdiler")[1:]
    for title, rows in (("Yük", _load_rows(inp)), ("Cıvata", _bolt_rows(inp)), ("Sıkılan parçalar", _grip_rows(inp)),
                        ("Ön gerilme ve istenen emniyetler", _preload_rows(inp))):
        made = table(["Büyüklük", "Değer"], rows, [1, 2])
        flow += headed_table([*heading, Paragraph(title, H2)], made, whole=made.wrap(WIDTH, A4[1])[1] <= A4[1] / 2)
        heading = []
    return flow


# ------------------------------------------------------------------ B. hesaplar

def _fitted(rows: Sequence[Sequence[str]], headings: list[Paragraph]) -> list:
    """Raporun bir tablosu; sütunlar içindeki en uzun yazıya göre. Uzun tablo bölünür, başlık satırı yinelenir."""
    widths = [min(max(len(row[i]) for row in rows) + 2, 45) for i in range(len(rows[0]))]
    made = table(list(rows[0]), [list(row) for row in rows[1:]], widths)
    if not headings:
        made.spaceBefore = 5
    return headed_table(headings, made, whole=len(rows) <= SHORT)


def _calculations(design: JointDesign) -> list:
    """Raporun numaralı bölümleri. Tablolar eş aralıklı satıra sığmaz, gerçek tablo olarak araya girer."""
    tables: list[Sequence[Sequence[str]]] = []
    lines: list[str] = []

    def keep(out: Out, rows: Sequence[Sequence[str]], _left: int) -> None:
        tables.append(rows)
        out(f"{PLACE}{len(tables) - 1}")
    print_sections(calculation_sections(design, keep), lines.append)
    flow, block, headings = [CondPageBreak(SECTION_ROOM)], [], section("B. Hesaplar")[1:]
    for line in lines:
        if not line.startswith(PLACE):
            block.append(line)
            continue
        title = [Paragraph(escape(block.pop()), TABLE_NAME)] if block and block[-1].endswith(":") else []       # tablonun adı
        flow += [*calc_flow(block, headings), *_fitted(tables[int(line[1:])], title)]
        block, headings = [], []
    return [*flow, *calc_flow(block, headings)]


# ------------------------------------------------------------------ C. özet

def _summary(design: JointDesign) -> list:
    inp, r = design.inp, design.result
    flow: list = [*section("C. Özet"),
                  Paragraph(f"Genel sonuç: {status_markup(design.status)}", style("overall", 12, spaceAfter=6))]
    if r is None:
        return [*flow, Paragraph("YETERSİZ gerekçeleri", H2), *bullets([f"{NO_SELECTION} Denemeler B bölümündeki tablodadır."]),
                Paragraph("Ne yapılabilir", H2), *bullets(advice_lines(design))]
    flow.append(Paragraph(escape(summary_text(r)), BODY))
    if r.failures:
        flow += [Paragraph("YETERSİZ gerekçeleri", H2), *bullets(r.failures)]
    flow += notice_flow(r.notices)
    flow += whole_table([Paragraph("Kuvvetler ve momentler (bir cıvatada)", H2)],
                        table(["Büyüklük", "Değer"], summary_rows(inp, r), [1.5, 1]))
    return [*flow, Paragraph("Kontroller", H2), *bullets(check_lines(inp, r))]


# ------------------------------------------------------------------ D–F ve belge

def _drawings(images: tuple[tuple[str, Path], ...]) -> list:
    title = "D. Çizimler"
    return figures(title, images) if images else [*section(title), Paragraph("Çizim eklenmedi.", BODY)]


def _sources() -> Iterator[str]:
    yield from (source for shown, source in SOURCES if shown)
    yield DISCLAIMER


def _cover_lines(design: JointDesign) -> list[str]:
    inp, r = design.inp, design.result
    if r is None:
        return [NO_SELECTION]
    chosen = "Seçilen cıvata" if design.candidates else "Cıvata"
    return [notice_count(r.notices), escape(f"{chosen}: {bolt_text(r)}"), escape(tightening_text(r))]


def create_bolt_pdf(design: JointDesign, images: tuple[tuple[str, Path], ...], path: str | Path) -> Path:
    """Raporu yazar ve dosya yolunu döndürür. images: (başlık, dosya)."""
    register_fonts()
    inp, title = design.inp, "Cıvata Bağlantısı Hesap Raporu"
    story = [*cover(title, inp.project, inp.author, design.status, status_color(design.status), _cover_lines(design)),
             *_inputs(inp), *_calculations(design), *_summary(design), *_drawings(images),
             *section("E. Varsayımlar"), *bullets(assumption_lines(inp)),
             *section("F. Kaynaklar"), *bullets(_sources())]
    return build_pdf(path, story, title, inp.author, "Cıvata bağlantısı hesap raporu")
