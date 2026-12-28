"""Kayış-kasnak hesabının PDF raporu (reportlab, A4).

Hesap yapmaz: adımlar terminal raporunun bölümlerinden, tablolar sonuç nesnelerinden alınır.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

from reportlab.platypus import CondPageBreak, Paragraph

from shaft_sizing.pdf_base import (
    BODY,
    H2,
    SECTION_ROOM,
    build_pdf,
    bullets,
    calc_flow,
    cover,
    figures,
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
from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain, print_sections

from .body_report import pulley_rows
from .formatting import ASSUMED, FROM_TABLE, GIVEN, NAMES, mass_text
from .models import (
    FLAT,
    TIMING,
    TYPE_NAMES,
    WARNING,
    BeltDesign,
    BeltInput,
    BeltResult,
    FlatInput,
    Notice,
    TimingInput,
    V,
    VInput,
)
from .report import (
    SUMMARY_COLUMNS,
    assumption_lines,
    belt_text,
    calculation_sections,
    candidate_columns,
    candidate_rows,
    material_text,
    needs_selection,
    no_selection_text,
    service_text,
    summary_rows,
    summary_text,
)
from .tables import PITCHES

if TYPE_CHECKING:
    from .cad_model import BeltModelResult

KEYWAY_SOURCE = "DIN 6885: feder yuvası"
SOURCES = (                      # (ilgilendirdiği kayış türleri, kaynak)
    ((V,), "ISO 5292: V kayışında güç bağıntısı ve C1"),
    ((TIMING,), "ISO 5295 ve ISO 5296: dişli kayışlar"),
    ((V,), "DIN 7753-1 ve DIN 2211: dar V kayışı ve kasnak yivi"),
    ((TIMING,), "ISO 5294: dişli kayış kasnağı"),
    ((FLAT,), "ISO 22 ve ISO 100: düz kayış kasnağının genişliği ve bombesi"),
    ((FLAT, V, TIMING), KEYWAY_SOURCE),
    ((V,), "Optibelt, V kayışı teknik el kitabı: güç değerleri"),
    ((), "M. Gediktaş ve ark., Makina Elemanları Problemleri: sayısal karşılaştırma örnekleri"),      # yalnız belgede
)
DISCLAIMER = "Bu rapor standartlara uygunluk belgesi değildir."
AUTO = "program seçer"
CANDIDATES = "\0"                # hesap satırları arasında deneme tablosunun yeri
CANDIDATE_WIDTHS = {VInput: [0.7, 0.95, 0.95, 0.9, 0.85, 0.9, 0.95, 1.05, 0.7, 2.9],
                    TimingInput: [0.8, 0.5, 0.5, 0.95, 0.9, 0.6, 0.9, 0.5, 0.9, 1.1, 2.9]}
Rows = list[list[str]]


# ------------------------------------------------------------------ A. girdiler

def _given(text: str) -> str:
    return f"{text} ({GIVEN})"


def _length(value: float | None) -> str:
    return AUTO if value is None else _given(f"{plain(value)} mm")


def _load_rows(inp: BeltInput) -> Rows:
    load = ["Güç P", _given(f"{plain(inp.power_kw)} kW")] if inp.torque is None else \
        ["Küçük kasnaktaki tork T1", _given(f"{plain(inp.torque / 1e3)} N·m")]
    name, value = service_text(inp).split(" C = ", 1)
    return [load, ["Küçük kasnağın devri n1", _given(f"{plain(inp.speed_rpm)} d/dk")], [f"{name} C", value]]


def _belt_rows(inp: BeltInput) -> Rows:
    rows = [["Kayış türü", TYPE_NAMES[inp.type]]]
    if isinstance(inp, FlatInput):
        rows += [["Malzeme", material_text(inp.material)],
                 ["Sürtünme katsayısı μ", f"{plain(inp.friction)} ({GIVEN if 'friction' in inp.given else FROM_TABLE})"],
                 ["Kalınlık s", _length(inp.thickness)], ["Genişlik b", _length(inp.width)],
                 ["Sarılış", f"{'çapraz' if inp.crossed else 'düz'} ({GIVEN if 'crossed' in inp.given else ASSUMED})"]]
    elif isinstance(inp, VInput):
        belts = f"{AUTO}, en çok {inp.max_belts} ({GIVEN if 'max_belts' in inp.given else ASSUMED})"
        rows += [["Kesit", AUTO if inp.profile is None else _given(inp.profile)],
                 ["Kayış sayısı z", belts if inp.belts is None else _given(str(inp.belts))]]
        if inp.belt_length is not None:
            rows.append(["Eldeki kayışın etken boyu L", _length(inp.belt_length)])
    else:
        rows += [["Hatve", AUTO if inp.pitch is None else _given(f"{inp.pitch}, p = {plain(PITCHES[inp.pitch].pitch)} mm")],
                 ["Genişlik b", _length(inp.width)]]
        if inp.belt_teeth is not None:
            rows.append(["Eldeki kayışın diş sayısı zb", _given(str(inp.belt_teeth))])
    return rows


def _distance_row(inp: BeltInput) -> list[str]:
    if getattr(inp, "belt_length", None) or getattr(inp, "belt_teeth", None):
        return ["Eksen aralığı a", "eldeki kayışın boyundan bulunur"]
    if inp.center_distance is None:
        return ["Eksen aralığı a", f"d1 + d2 dolayında, {AUTO}"]
    nearest = "" if isinstance(inp, FlatInput) else "; en yakın standart boy seçilir, a ondan bulunur"
    return ["Eksen aralığı a" if not nearest else "İstenen eksen aralığı a0", _length(inp.center_distance) + nearest]


def _pulley_rows(inp: BeltInput) -> Rows:
    if isinstance(inp, TimingInput):
        teeth = [_given(str(z)) for z in inp.teeth] if inp.teeth is not None else \
            [AUTO, f"istenen oran z2/z1 = {plain(inp.ratio)} ({GIVEN})"]
        rows = [["Küçük kasnağın diş sayısı z1", teeth[0]], ["Büyük kasnağın diş sayısı z2", teeth[1]]]
    else:
        large = _length(inp.large_diameter) if inp.large_diameter is not None else \
            f"istenen oran d2/d1 = {plain(inp.ratio)} ({GIVEN}), standart çaplardan"
        rows = [["Küçük kasnağın çapı d1", _length(inp.small_diameter)], ["Büyük kasnağın çapı d2", large]]
    body = pulley_rows(inp.pulleys)
    if not inp.pulleys.given:
        body = [("Kasnak gövdesi", "deliksiz ve dolu", ASSUMED), body[-1]]
    return [*rows, _distance_row(inp), *([name, f"{value} ({source})"] for name, value, source in body)]


def _inputs(inp: BeltInput) -> list:
    flow, heading = [], section("A. Girdiler")[1:]
    for title, rows in (("Yük", _load_rows(inp)), ("Kayış", _belt_rows(inp)), ("Kasnaklar", _pulley_rows(inp))):
        flow += whole_table([*heading, Paragraph(title, H2)], table(["Büyüklük", "Değer"], rows, [1, 2]))
        heading = []
    return flow


# ------------------------------------------------------------------ B. hesaplar

def _calculations(design: BeltDesign) -> list:
    """Raporun numaralı bölümleri. Deneme tablosu eş aralıklı satıra sığmaz, gerçek tablo olarak araya girer."""
    lines: list[str] = []
    print_sections(calculation_sections(design, lambda _, out: out(CANDIDATES)), lines.append)
    heading = section("B. Hesaplar")[1:]
    if CANDIDATES not in lines:
        return [CondPageBreak(SECTION_ROOM), *calc_flow(lines, heading)]
    at = lines.index(CANDIDATES)
    tried = table(list(candidate_columns(design.inp)), candidate_rows(design), CANDIDATE_WIDTHS[type(design.inp)])
    tried.spaceBefore = 5
    return [CondPageBreak(SECTION_ROOM), *calc_flow(lines[:at], heading), *whole_table([], tried), *calc_flow(lines[at + 1:], [])]


# ------------------------------------------------------------------ C. özet

def _summary(design: BeltDesign, notices: tuple[Notice, ...], model: BeltModelResult | None) -> list:
    inp, r = design.inp, design.result
    flow: list = [*section("C. Özet"),
                  Paragraph(f"Genel sonuç: {status_markup(design.status)}", style("overall", 12, spaceAfter=6))]
    if r is not None:
        flow.append(Paragraph(escape(summary_text(inp, r)), BODY))
    reasons = (no_selection_text(design),) if r is None else r.failures
    if reasons:
        flow += [Paragraph("YETERSİZ gerekçeleri", H2), *bullets(reasons)]
    if r is None:
        return [*flow, *([Paragraph("Denemeler B bölümündeki tablodadır.", BODY)] if design.candidates else [])]
    flow += notice_flow(notices)
    flow += whole_table([Paragraph("Özet tablo", H2)], table(list(SUMMARY_COLUMNS), summary_rows(inp, r), [1.2, 1.6, 1.6]))
    if model is not None:
        flow += whole_table([Paragraph("STEP modeli", H2)], table(
            ["Kasnak", "Hacim [mm³]", "Yoğunluk [kg/m³]", "Kütle [kg]", "STEP dosyası"],
            [[name, fmt(volume, 1), plain(body.density), mass_text(mass), model.path.name]
             for name, volume, body, mass in zip(NAMES, model.volumes, r.bodies, model.masses)],
            [1, 1.2, 1.3, 1, 2]))
    return flow


# ------------------------------------------------------------------ D–F ve belge

def _drawings(images: tuple[tuple[str, Path], ...]) -> list:
    title = "D. Çizimler"
    return figures(title, images) if images else [*section(title), Paragraph("Çizim eklenmedi.", BODY)]


def _sources(inp: BeltInput) -> Iterator[str]:
    for types, source in SOURCES:
        if inp.type in types and (source != KEYWAY_SOURCE or any(inp.pulleys.keyway)):
            yield source
    yield DISCLAIMER


def _cover_lines(design: BeltDesign, notices: tuple[Notice, ...]) -> list[str]:
    inp, r = design.inp, design.result
    if r is None:
        return [no_selection_text(design)]
    chosen = "Seçilen kayış" if needs_selection(inp) else "Kayış"
    return [notice_count(notices), escape(f"{chosen}: {belt_text(inp, r)}"),
            f"Eksen aralığı a = {fmt(r.center_distance, 1)} mm, mil kuvveti Fr = {fmt(r.shaft_force, 1)} N"]


def _notices(r: BeltResult | None, model: BeltModelResult | None) -> tuple[Notice, ...]:
    """Hesabın uyarı ve notları, modelin bunlarda olmayan uyarılarıyla."""
    if r is None:
        return ()
    known = {n.text for n in r.notices}
    extra = [text for text in (model.warnings if model is not None else ()) if text not in known]
    return (*r.notices, *(Notice(WARNING, "step", text) for text in extra))


def create_belt_pdf(design: BeltDesign, images: tuple[tuple[str, Path], ...], path: str | Path,
                    model: BeltModelResult | None = None) -> Path:
    """Raporu yazar ve dosya yolunu döndürür. images: (başlık, dosya)."""
    register_fonts()
    inp, notices, title = design.inp, _notices(design.result, model), "Kayış-Kasnak Hesap Raporu"
    story = [*cover(title, inp.project, inp.author, design.status, status_color(design.status), _cover_lines(design, notices)),
             *_inputs(inp), *_calculations(design), *_summary(design, notices, model), *_drawings(images),
             *section("E. Varsayımlar"), *bullets(assumption_lines(inp)),
             *section("F. Kaynaklar"), *bullets(_sources(inp))]
    return build_pdf(path, story, title, inp.author, "Kayış-kasnak hesap raporu")
