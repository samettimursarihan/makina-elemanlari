"""Cıvata bağlantısı sayfası. Yalnızca girdi toplar ve sonuç gösterir; hesaplar bolt_sizing paketindedir."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import streamlit as st

from bolt_sizing import form_data as bfd
from bolt_sizing.design import compare, design_joint
from bolt_sizing.input_loader import parse_bolt_input
from bolt_sizing.models import JointDesign, JointResult
from bolt_sizing.pipeline import create_plots, write_pdf
from bolt_sizing.report import (
    NO_SELECTION,
    advice_lines,
    assumption_lines,
    bolt_rows,
    bolt_text,
    calculation_sections,
    candidate_columns,
    candidate_rows,
    check_lines,
    short_number,
    summary_rows,
)
from shaft_sizing.pipeline import pdf_path
from shaft_sizing.text_report import plain as number
from ui.ortak import (
    BOLT,
    Form,
    count_cell,
    load_error_shown,
    overall_box,
    plain,
    render_choice,
    render_files,
    render_inputs,
    render_notices,
    render_numbers,
    render_report_fields,
    render_sections,
    save_button,
    show_failure,
    show_images,
    show_table,
)

Words = Callable[[str], str]


# --------------------------------------------------------------------------- form

def optional(f: Form, box, field: str, label: str) -> None:
    """Boş bırakılabilen sayı; boşken geçerli olan soluk yazıyla görünür."""
    f.number(box, field, label, hint=bfd.HINTS[field])


def render_alike(f: Form) -> None:
    a, b = st.columns(2)
    optional(f, a, "count", "Cıvata sayısı z")
    optional(f, b, "shear_n", "Toplam enine kuvvet FQ [N]")
    axial = f.select(a, "axial", "Eksenel yük", list(bfd.AXIAL_CHOICES))
    if axial == bfd.AXIAL:
        f.number(b, "axial_n", "Toplam eksenel kuvvet F [N]")
    elif axial == bfd.PRESSURE:
        f.number(b, "pressure_bar", "Basınç p [bar]")
        f.number(a, "pressure_diameter_mm", "Basıncın etkidiği çap D [mm]")


def render_group(f: Form) -> None:
    st.markdown("**Cıvataların yerleri**")
    f.table(st, "positions", {"x_mm": "x [mm]", "y_mm": "y [mm]"}, False)
    for fields, title in ((bfd.FORCES, "{} [N]"), (bfd.POINTS, "{} [mm]")):
        for box, (field, name) in zip(st.columns(3), fields.items()):
            f.number(box, field, title.format(name))
    st.caption("Kuvvet Fx, Fy, Fz; etkidiği nokta X, Y, Z. x sağa, y yukarı, z parçadan dışarı; z = 0 birleşme yüzeyidir. "
               "Olmayan bileşene 0 yazın.")


def render_load(f: Form) -> None:
    if f.select(st, "loading", "Cıvatalar", list(bfd.LOADING_CHOICES)) == bfd.GROUP:
        render_group(f)
    else:
        render_alike(f)
    a, b = st.columns(2)
    if bfd.has_load(f.base | f.values):
        optional(f, a, "load_ratio", "Yük oranı R (en küçük / en büyük)")
        optional(f, b, "min_clamp_n", "Kalması istenen sıkma kuvveti Fmin [N]")
        optional(f, a, "load_plane_factor", "Yük düzlemi faktörü n")
        a, b = st.columns(2)
    optional(f, a, "joint_friction", "Parçalar arasındaki sürtünme μT")
    optional(f, b, "surfaces", "Sürtünen yüzey sayısı i")
    st.caption("Yükler bağlantının bütünündedir. Yük sıfırla en büyük değeri arasında değişiyorsa R = 0, tam değişkense R = -1.")


def render_bolt(f: Form) -> None:
    a, b = st.columns(2)
    sized = f.select(a, "size", "Ölçü", list(bfd.SIZE_CHOICES)) != bfd.PROGRAM
    f.select(b, "grade", "Kalite", list(bfd.GRADE_CHOICES))
    if f.select(st, "nut", "Karşı diş", list(bfd.NUT_CHOICES)) == bfd.TAPPED:
        a, b = st.columns(2)
        f.number(a, "depth_mm", "Vidalama derinliği [mm]")
        f.select(b, "body_material", "Gövdenin malzemesi", list(bfd.BODY_MATERIALS))
    a, b = st.columns(2)
    optional(f, a, "thread_friction", "Sürtünme katsayısı, dişte")
    optional(f, b, "head_friction", "Sürtünme katsayısı, baş altında")
    if sized:
        optional(f, a, "bearing_friction_diameter_mm", "Baş altı sürtünme çapı DK [mm]")
    optional(f, b, "fatigue_limit_mpa", "Yorulma dayanımı σA [MPa]")
    optional(f, a, "thread_pressure_mpa", "Dişte izin verilen basınç [MPa]")
    st.markdown("**İstenen en az emniyetler**")
    for box, (field, _), title in zip(st.columns(3), bfd.SAFETY.values(), ("Akma SA", "Yorulma SD", "Kayma SK")):
        optional(f, box, field, title)


def render_shank(f: Form) -> None:
    """Cıvatanın gövdesi; boyu ve şaftı yalnız ölçü verilmişken yazılabilir."""
    a, b = st.columns(2)
    if sized := f.values["size"] != bfd.PROGRAM:
        body = f.select(a, "body", "Cıvatanın gövdesi", list(bfd.BODY_CHOICES))
        if body == bfd.LENGTH:
            f.number(a, "length_mm", "Boy l [mm]")
        elif body == bfd.SEGMENTS:
            f.table(st, "segments", {"diameter_mm": "Çap [mm]", "length_mm": "Boy [mm]"}, False)
            st.caption("Baştan uca, sıkma boyu içindeki parçalar. Dişli kısmın çapına d3 yazın.")
    optional(f, b if sized else a, "bolt_modulus_mpa", "Cıvatanın E'si [MPa]")


def render_parts(f: Form) -> None:
    stiffness = f.select(st, "stiffness", "Rijitlik", list(bfd.STIFFNESS_CHOICES))
    if stiffness == bfd.RATIO:
        f.number(st, "stiffness_ratio", "Rijitlik oranı CD/Cz")
    if stiffness != bfd.PARTS:
        if stiffness == bfd.NOT_GIVEN:
            st.caption("Eksenel yük yoksa rijitlikler gerekmez.")
        return
    f.table(st, "layers", {"thickness_mm": "Kalınlık [mm]", "modulus_mpa": "E [MPa]"}, False)
    st.caption(f"Sıkılan parçalar, baştan aşağı; en çok {bfd.MAX_LAYERS} parça. E boşsa {bfd.HINTS['bolt_modulus_mpa']} MPa (çelik).")
    a, b = st.columns(2)
    way = f.select(a, "parts", "Parçaların rijitliği", list(bfd.PARTS_CHOICES))
    f.number(b, bfd.PARTS_FIELDS[way][0], {bfd.OUTER: "DA [mm]", bfd.AREA: "AD [mm²]", bfd.STIFFNESS: "CD [N/mm]"}[way],
             hint=bfd.HINTS["outer_diameter_mm"] if way == bfd.OUTER else None)
    if f.values["size"] != bfd.PROGRAM:
        optional(f, a, "hole_mm", "Delik dh [mm]")
        optional(f, b, "bearing_diameter_mm", "Başın oturma çapı dw [mm]")
    if way != bfd.STIFFNESS and f.toggle(st, "gasket", "Conta var"):
        for box, (field, _), title in zip(st.columns(3), bfd.GASKET.values(), ("Kalınlık [mm]", "E [MPa]", "Alan [mm²]")):
            f.number(box, field, title)
        st.caption("Alan, contanın bir cıvataya düşen payıdır.")
    render_shank(f)


def render_preload(f: Form) -> None:
    a, b = st.columns(2)
    titles = dict(zip(bfd.PRELOADS, ("FM [N]", "Ms [N·m]", "Akma sınırının oranı (0,05…1)", "FM / Fiş")))
    way = f.select(a, "preload", "Ön gerilme", list(bfd.PRELOAD_CHOICES))
    if way != bfd.FOUND:
        f.number(b, bfd.PRELOADS[way][1], titles[way])
    if f.values["stiffness"] == bfd.PARTS:
        a, b = st.columns(2)
        titles = dict(zip(bfd.SETTLINGS, ("Rz [µm]", "δo [µm]")))
        way = f.select(a, "settling", "Oturma", list(bfd.SETTLING_CHOICES))
        if way != bfd.IGNORED:
            f.number(b, bfd.SETTLINGS[way][1], titles[way])
    st.caption("“Program bulsun” seçiliyken yükün gerektirdiği en küçük ön gerilme alınır.")


def render_form(f: Form) -> None:
    tabs = st.tabs(["Yük", "Cıvata", "Parçalar", "Ön gerilme", "Rapor"])
    for tab, render in zip(tabs, (render_load, render_bolt, render_parts, render_preload, render_report_fields)):
        with tab:
            render(f)
    f.keep_last(*(field for field in f.base if field not in f.values))       # seçimler yüzünden görünmeyenler


# --------------------------------------------------------------------------- hesap

def compute(form: dict[str, Any]) -> dict[str, Any]:
    """Güncel girdinin sonucu. Girdi değişmediyse saklanan sonucu döndürür."""
    data = bfd.form_to_data(form)

    def run(folder: Path, stem: str) -> dict[str, Any]:
        design = design_joint(parse_bolt_input(data))
        return {"design": design, "images": create_plots(design, folder, stem)}

    return BOLT.compute(data, None, run)


# --------------------------------------------------------------------------- sonuç ekranı

def notices_of(design: JointDesign, words: Words) -> list[tuple[str, str]]:
    return [] if design.result is None else [(n.kind, words(n.text)) for n in design.result.notices]


def bolt_cell(r: JointResult) -> tuple[str, str]:
    """('8 × M10', 'kalite 8.8, l = 60 mm')"""
    name, _, rest = bolt_text(r).partition(", ")
    return name, rest


def render_header(design: JointDesign, words: Words) -> None:
    overall_box(design.status)
    inp, r = design.inp, design.result
    cells = None
    if r is None:
        st.markdown(f"**{NO_SELECTION}**")
    else:
        safety, _ = compare(r.yield_safety, inp.yield_safety)        # yuvarlanınca eşit görünmesin
        cells = (bolt_cell(r), (short_number(r.tightening_torque / 1e3), ""), (short_number(r.mounting / 1e3), ""),
                 (safety, f"en az {number(inp.yield_safety)}"), count_cell(notices_of(design, words)))
    with st.container(key="civata_sayilar"):                 # başlıkları iki satıra sarar (app.py)
        render_numbers([1.5, 1.2, 1.1, 1, 1],
                       ("Cıvata", "Sıkma momenti Ms [N·m]", "Ön gerilme FM [kN]", "Akma emniyeti SA", "Uyarı sayısı"), cells)


def render_downloads(result: dict[str, Any]) -> None:
    path = pdf_path("bolt_sizing", result["folder"], result["stem"])
    render_files(BOLT, None, lambda _: write_pdf(result["design"], result["images"], path))


def render_summary(design: JointDesign, words: Words) -> None:
    inp, r = design.inp, design.result
    if r is None:
        st.markdown(f"**YETERSİZ gerekçesi**\n- {NO_SELECTION} Denemeler Seçim sekmesindedir.")
        st.markdown("**Ne yapılabilir**\n" + "\n".join(f"- {plain(words(line))}" for line in advice_lines(design)))
        return
    if r.failures:
        st.markdown("**YETERSİZ gerekçeleri**\n" + "\n".join(f"- {plain(words(text))}" for text in r.failures))
    st.markdown(f"**{plain(bolt_text(r))}**")
    show_table(["Büyüklük", "Değer"], summary_rows(inp, r), height="content")
    st.markdown("**Kontroller**\n" + "\n".join(f"- {plain(words(line))}" for line in check_lines(inp, r)))
    if inp.group is not None:
        st.markdown("**Cıvata cıvata**")
        columns, *rows = bolt_rows(inp, r)
        show_table(columns, rows)


def render_candidates(design: JointDesign) -> None:
    """Denemeler; "Durum" sütunu, dar ekranda da görünsün diye ölçünün hemen ardındadır."""
    def reordered(row) -> list[str]:
        return [*row[:2], row[-1], *row[2:-1]]
    st.caption("Her kalitede ölçüler küçükten büyüğe denenir; UYGUN çıkan ilk deneme seçilir.")
    show_table(reordered(candidate_columns(design.inp)), [reordered(row) for row in candidate_rows(design)], height="content")


def render_tabs(result: dict[str, Any], words: Words) -> None:
    design: JointDesign = result["design"]
    chosen = design.inp.size is None or design.inp.grade is None
    names = ["Özet", "Çizimler", *(["Seçim"] if chosen else []), "Hesap adımları", "Uyarılar"]
    tabs = dict(zip(names, st.tabs(names)))
    with tabs["Özet"]:
        render_summary(design, words)
    with tabs["Çizimler"]:
        if not result["images"]:
            st.info("Seçilmiş bir cıvata olmadan çizilecek bir şey yok.")
        show_images(result["images"])
    if chosen:
        with tabs["Seçim"]:
            render_candidates(design)
    with tabs["Hesap adımları"]:
        render_sections(calculation_sections(design), list(assumption_lines(design.inp)), words)
    with tabs["Uyarılar"]:
        render_notices(notices_of(design, words))


# --------------------------------------------------------------------------- sayfa

def main() -> None:
    BOLT.enter()
    form, save_slot = render_inputs(BOLT, render_form)
    st.title("Cıvata bağlantısı")
    if load_error_shown(BOLT):
        return

    def words(text: str) -> str:
        return bfd.form_words(text, form)
    try:
        result = compute(form)
    except Exception as exc:
        show_failure(BOLT, exc, words)
        return
    save_button(BOLT, save_slot, bfd.dump_yaml(result["data"]))
    render_header(result["design"], words)
    render_downloads(result)
    render_tabs(result, words)


main()
