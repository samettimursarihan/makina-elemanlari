"""Kayış-kasnak sayfası. Yalnızca girdi toplar ve sonuç gösterir; hesaplar belt_sizing paketindedir."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from belt_sizing import form_data as kfd
from belt_sizing import step_worker
from belt_sizing.cad_model import step_problem
from belt_sizing.design import compare, design_belt
from belt_sizing.formatting import mass_text
from belt_sizing.input_loader import parse_belt_input
from belt_sizing.models import FLAT, TIMING, WARNING, BeltDesign, BeltInput, BeltResult, V
from belt_sizing.pipeline import create_plots, write_pdf
from belt_sizing.report import (
    SUMMARY_COLUMNS,
    assumption_lines,
    belt_text,
    calculation_sections,
    candidate_columns,
    candidate_rows,
    check_lines,
    needs_selection,
    no_selection_text,
    summary_rows,
)
from belt_sizing.tables import DRIVERS, MACHINES, TIMING_SERVICE, flat_materials
from belt_sizing.transfer import ASSUMPTION, preview_text, shaft_values, transfer_text
from shaft_sizing import form_data as fd
from shaft_sizing.pipeline import pdf_path
from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain as number
from ui.ortak import (
    BELT,
    PDF_WITHOUT_MODEL,
    Form,
    Transfer,
    count_cell,
    load_error_shown,
    overall_box,
    plain,
    render_bore,
    render_choice,
    render_files,
    render_inputs,
    render_notices,
    render_numbers,
    render_report_fields,
    render_sections,
    render_transfer,
    save_button,
    show_failure,
    show_images,
    show_table,
)

DISTANCE = ("center_distance_mm", "Eksen aralığı a [mm]")


# --------------------------------------------------------------------------- form

def render_load(f: Form, kind: str) -> None:
    a, b = st.columns(2)
    render_choice(f, a, "load", "Yük", {kfd.POWER: ("power_kw", "Güç [kW]"), kfd.TORQUE: ("torque_nm", "Tork T1 [N·m]")})
    f.number(b, "speed_rpm", "Küçük kasnağın devri n1 [d/dk]")
    st.caption("Küçük kasnak döndürür; güç, tork ve devir onundur.")
    if f.select(st, "factor", "İşletme faktörü C", list(kfd.FACTOR_CHOICES)) == kfd.FACTOR_GIVEN:
        f.number(st, "service_factor", "C (1…3)")
        return
    a, b, c = st.columns(3)
    f.select(a, "driver", "Tahrik", list(DRIVERS))
    f.select(b, "machine", "İş makinesi", list(MACHINES))
    f.number(c, "hours_per_day", "Günde saat")
    if kind == TIMING:
        st.caption(f"Tablodaki değer dişli kayışta {number(TIMING_SERVICE)} ile çarpılır.")


def render_large(f: Form, box) -> None:
    render_choice(f, box, "size", "Büyük kasnak", {kfd.RATIO: ("ratio", "Oran d2/d1"), kfd.LARGE: ("large_diameter_mm", "Çap d2 [mm]")})


def render_v(f: Form) -> None:
    a, b = st.columns(2)
    f.select(a, "profile", "Kesit", list(kfd.PROFILE_CHOICES))
    f.number(b, "small_diameter_mm", "Küçük kasnak d1 [mm]", hint=kfd.CHOSEN_HINT)
    a, b = st.columns(2)
    render_large(f, a)
    if fd.is_blank(f.number(b, "belts", "Kayış sayısı z", hint=kfd.CHOSEN_HINT)):
        f.number(b, "max_belts", "En çok kayış sayısı", hint=kfd.MAX_BELTS_HINT)
    a, b = st.columns(2)
    f.number(a, *DISTANCE, hint=kfd.CHOSEN_HINT)
    f.number(b, "belt_length_mm", "Eldeki kayışın boyu L [mm]", hint=kfd.NONE_HINT)
    st.caption("Çaplar ve L etken ölçülerdir. a yazılırsa en yakın standart boy seçilir; L yazılırsa a ondan bulunur.")


def render_flat(f: Form) -> None:
    a, b = st.columns(2)
    f.number(a, "small_diameter_mm", "Küçük kasnak d1 [mm]")
    f.number(b, "thickness_mm", "Kalınlık s [mm]")
    a, b = st.columns(2)
    render_large(f, a)
    f.number(b, *DISTANCE, hint=kfd.CHOSEN_HINT)
    f.number(b, kfd.WIDTHS[FLAT], "Genişlik b [mm]", hint=kfd.CHOSEN_HINT)
    a, b = st.columns(2)
    manual = f.select(a, "material", "Malzeme", [*flat_materials(), kfd.MANUAL]) == kfd.MANUAL
    f.number(b, "friction", "Sürtünme katsayısı μ", hint=None if manual else kfd.TABLE_HINT)
    if manual:
        boxes = st.columns(2)
        titles = ("σem [MPa]", "Eb [MPa]", "Yoğunluk [kg/m³]", "E [MPa]", "Vmax [m/s]", "fmax [1/s]")
        for k, ((field, _, needed), title) in enumerate(zip(kfd.MATERIAL_FIELDS.values(), titles)):
            f.number(boxes[k % 2], field, title, hint=None if needed else kfd.NOT_GIVEN)
    f.toggle(st, "crossed", "Çapraz sarılış (kasnaklar ters yönde döner)")


def render_timing(f: Form) -> None:
    a, b = st.columns(2)
    f.select(a, "pitch", "Hatve", list(kfd.PITCH_CHOICES))
    by_teeth = f.select(b, "teeth", "Diş sayıları", list(kfd.TEETH_CHOICES)) == kfd.TEETH
    a, b = st.columns(2)
    if by_teeth:
        f.number(a, "z1", "Küçük kasnak z1")
        f.number(b, "z2", "Büyük kasnak z2")
        a, b = st.columns(2)
    else:
        f.number(a, "ratio", "İstenen oran z2/z1")
    f.number(b, kfd.WIDTHS[TIMING], "Genişlik b [mm]", hint=kfd.CHOSEN_HINT)
    f.number(a, *DISTANCE, hint=kfd.CHOSEN_HINT)
    f.number(b, "belt_teeth", "Eldeki kayışın diş sayısı zb", hint=kfd.NONE_HINT)
    st.caption("a yazılırsa en yakın standart boy seçilir; zb yazılırsa a ondan bulunur.")


def render_pulley(f: Form, i: int, box) -> None:
    """Kasnağın deliği, yuvası ve gövdesi."""
    def name(field: str) -> str:
        return kfd.pulley_field(i, field)

    box.markdown(f"**{kfd.NAMES[i]}**")
    render_bore(f, box, name("bore_mm"), name("keyway"))
    body = f.select(box, name("body"), "Gövde", list(kfd.BODY_CHOICES))
    if body == kfd.WEB:
        f.number(box, name("web_mm"), "Perde kalınlığı S [mm]")
    if body != kfd.SOLID:
        f.number(box, name("hub_diameter_mm"), "Göbek çapı Dh [mm]", hint=kfd.hub_hint(f.values, i))
    f.number(box, name("density_kg_m3"), "Yoğunluk [kg/m³]", hint=number(kfd.DEFAULT_DENSITY))


def render_form(f: Form) -> None:
    kind = kfd.KINDS[f.select(st, "kind", "Kayış türü", list(kfd.KINDS))]
    tabs = st.tabs(["Yük", "Kayış ve kasnaklar", "Kasnak gövdesi", "Rapor"])
    with tabs[0]:
        render_load(f, kind)
    with tabs[1]:
        {V: render_v, FLAT: render_flat, TIMING: render_timing}[kind](f)
    with tabs[2]:
        for i, box in enumerate(st.columns(2)):
            render_pulley(f, i, box)
        st.caption("Otomatik: delikli kasnak, yer varsa perdeli yapılır. Delik yazılınca program o mile sığan kasnağı seçer.")
    with tabs[3]:
        render_report_fields(f)
    f.keep_last(*(field for field in f.base if field not in f.values))       # öteki türlerin ve seçeneklerin alanları


# --------------------------------------------------------------------------- hesap

def compute(form: dict[str, Any]) -> dict[str, Any]:
    """Güncel girdinin sonucu. Girdi değişmediyse saklanan sonucu döndürür."""
    data = kfd.form_to_data(form)

    def run(folder: Path, stem: str) -> dict[str, Any]:
        design = design_belt(parse_belt_input(data))
        return {"design": design, "images": create_plots(design, folder, stem)}

    return BELT.compute(data, None, run)


# --------------------------------------------------------------------------- sonuç ekranı

def notices_of(design: BeltDesign, model) -> list[tuple[str, str]]:
    """(tür, metin): hesabın uyarı ve notları, ardından üretilen modelin uyarıları."""
    if design.result is None:
        return []
    return [(n.kind, n.text) for n in design.result.notices] + [(WARNING, w) for w in (model.warnings if model else ())]


def belt_cell(inp: BeltInput, r: BeltResult) -> tuple[str, str]:
    """Seçilen kayış: (kayış sayısı ya da genişlik, altındaki yazı)."""
    if inp.type == V:
        return str(r.belts), f"{r.size}, {number(r.length)} mm"
    if inp.type == TIMING:
        return number(r.width), f"{r.size}, {r.belt_teeth} diş"
    return number(r.width), "elle girilen malzeme" if inp.material.given else r.size


def render_header(design: BeltDesign, model) -> None:
    overall_box(design.status)
    inp, r = design.inp, design.result
    cells = None
    if r is None:
        st.markdown(f"**{no_selection_text(design)}**")
    else:
        capacity, _ = compare(r.capacity, r.design_power)            # yuvarlanınca eşit görünmesin
        wanted = fmt(r.design_power, len(capacity.partition(",")[2]))
        cells = (belt_cell(inp, r), (fmt(r.center_distance, 1), ""), (capacity, f"en az {wanted}"), (fmt(r.shaft_force, 1), ""),
                 count_cell(notices_of(design, model)))
    render_numbers([1.05, 1.2, 1, 1.15, .9],                # başlıklar 1366 px genişlikte de sığar
                   ("Kayış sayısı z" if inp.type == V else "Genişlik b [mm]", "Eksen aralığı a [mm]", "Kapasite [kW]",
                    "Mil kuvveti Fr [N]", "Uyarı sayısı"), cells)


def render_downloads(result: dict[str, Any]) -> None:
    design: BeltDesign = result["design"]
    path = result["folder"] / result["stem"]
    render_files(
        BELT, lambda: step_worker.generate_belt_step(result["data"], path.with_name(f"{path.name}_kasnak.step")),
        lambda model: write_pdf(design, result["images"], pdf_path("belt_sizing", path.parent, path.name), model),
        step_problem(design), lambda m: f"Küçük {mass_text(m.masses[0])} kg, büyük {mass_text(m.masses[1])} kg", PDF_WITHOUT_MODEL)


def transfer_of(design: BeltDesign) -> Transfer:
    return Transfer("transfer_pulley", "Kasnak", kfd.NAMES, ASSUMPTION, lambda i: shaft_values(design, i), preview_text,
                    transfer_text, fd.place_pulley)


def render_summary(design: BeltDesign) -> None:
    inp, r = design.inp, design.result
    if r is None:
        st.markdown(f"**YETERSİZ gerekçesi**\n- {no_selection_text(design)} Denemeler Seçim sekmesindedir.")
        return
    if r.failures:
        st.markdown("**YETERSİZ gerekçeleri**\n" + "\n".join(f"- {plain(text)}" for text in r.failures))
    st.markdown(f"**{plain(belt_text(inp, r))}**")
    show_table(SUMMARY_COLUMNS, summary_rows(inp, r), height="content")
    st.markdown("**Kontroller**\n" + "\n".join(f"- {plain(line)}" for line in check_lines(inp, r)))
    st.markdown(f"**Kayışı germek için:** dururken bir kolda F0 = {fmt(r.pretension, 1)} N; kola vurulunca titreşim fkol = "
                f"{fmt(r.span_frequency, 1)} Hz")


def render_candidates(design: BeltDesign) -> None:
    """Denemeler; "Durum" sütunu, dar ekranda da görünsün diye kesit ve çapların hemen ardındadır."""
    def reordered(row) -> list[str]:
        return [*row[:3], row[-1], *row[3:-1]]
    st.caption("Denemeler yukarıdan aşağıya yapılır; UYGUN çıkan ilk deneme seçilir. Seçim diyagramı Çizimler sekmesindedir.")
    show_table(reordered(candidate_columns(design.inp)), [reordered(row) for row in candidate_rows(design)], height="content")


def render_tabs(result: dict[str, Any], model) -> None:
    design: BeltDesign = result["design"]
    chosen = needs_selection(design.inp)
    names = ["Özet", "Çizimler", *(["Seçim"] if chosen else []), "Hesap adımları", "Uyarılar"]
    tabs = dict(zip(names, st.tabs(names)))
    with tabs["Özet"]:
        render_summary(design)
    with tabs["Çizimler"]:
        show_images(result["images"])
    if chosen:
        with tabs["Seçim"]:
            render_candidates(design)
    with tabs["Hesap adımları"]:
        render_sections(calculation_sections(design), assumption_lines(design.inp))
    with tabs["Uyarılar"]:
        render_notices(notices_of(design, model))


# --------------------------------------------------------------------------- sayfa

def main() -> None:
    BELT.enter()
    form, save_slot = render_inputs(BELT, render_form)
    st.title("Kayış-kasnak")
    if load_error_shown(BELT):
        return
    try:
        result = compute(form)
    except Exception as exc:
        show_failure(BELT, exc, kfd.form_words)
        return
    save_button(BELT, save_slot, kfd.dump_yaml(result["data"]))
    header = st.container()                  # üst bölüm, yeni üretilen modelin uyarısını da saysın diye sonra dolar
    render_downloads(result)
    render_transfer(BELT, transfer_of(result["design"]),
                    "Seçilmiş bir kayış olmadan aktarılacak değer yoktur." if result["design"].result is None else None)
    model = BELT.model()
    with header:
        render_header(result["design"], model)
    render_tabs(result, model)


main()
