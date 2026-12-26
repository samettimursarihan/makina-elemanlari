"""Raporun kasnak gövdeleriyle ilgili satırları: girdiler, ölçüler, cidar, perde, hacim ve kütle."""

from __future__ import annotations

import math

from shaft_sizing.hub_bore import bore_reach, keyway_area, keyway_size
from shaft_sizing.report import fmt
from shaft_sizing.text_report import Out, _formula, plain

from .body import (
    FLAT_FACE_LIMIT,
    FLAT_FACE_SHARE,
    FLAT_FACE_STEP,
    FLAT_RIM_SHARE,
    HUB_RATIO,
    LARGE_FLANGE_DISTANCE,
    MIN_WEB,
    RIM_ALLOWANCE,
    WEB_DEPTH,
    WEB_HEIGHT,
    WEB_SHARE,
    groove_section,
)
from .design import PULLEYS, ROOT_NAMES, compare
from .formatting import ASSUMED, FROM_TABLE, GIVEN, NAMES, _sig, _size, mass_text
from .geometry import TOL, round_up
from .models import (
    RIM_FAIL,
    RIM_OK,
    RIM_THIN,
    BeltInput,
    BeltResult,
    FlatResult,
    PulleyBody,
    PulleyInput,
    TimingResult,
    VResult,
)
from .profile import SMALL_ANGLE, groove_widths, tooth_area
from .tables import GROOVES, PROFILES, TOOTH_SPACES, WIDE_PULLEY

# ------------------------------------------------------------------ girdiler

def for_both(values: tuple, text) -> str:
    """'iki kasnakta da 42 mm' ya da 'küçük kasnakta 42 mm, büyük kasnakta 50 mm'"""
    first, second = map(text, values)
    return f"iki kasnakta da {first}" if first == second else f"küçük kasnakta {first}, büyük kasnakta {second}"


def _bore_text(bore: float) -> str:
    return f"{plain(bore)} mm" if bore else "yok"


def _web_text(web: float | None) -> str:
    return "yer varsa perdeli" if web is None else f"{plain(web)} mm perde" if web else "dolu"


def pulley_rows(pulleys: PulleyInput) -> list[tuple[str, str, str]]:
    """(büyüklük, değer, kaynağı); PDF'teki tabloda da bunlar yazar."""
    def row(field: str, name: str, value: str) -> tuple[str, str, str]:
        return name, value, GIVEN if field in pulleys.given else ASSUMED
    keyways = tuple(keyway_size(bore) if cut else None for bore, cut in zip(pulleys.bore, pulleys.keyway))
    return [
        row("bore_mm", "Göbek deliği", for_both(pulleys.bore, _bore_text)),
        row("keyway", "Feder yuvası", for_both(keyways, lambda size: "yok" if size is None else
            f"b = {plain(size[0])} mm, t2 = {plain(size[1])} mm (DIN 6885)")),
        row("web_mm", "Gövde", for_both(pulleys.web, _web_text)),
        row("hub_diameter_mm", "Göbek çapı (perdeli gövdede)", for_both(
            pulleys.hub_diameter, lambda hub: f"{plain(HUB_RATIO)}·delik" if hub is None else f"{plain(hub)} mm")),
        row("density_kg_m3", "Yoğunluk", for_both(pulleys.density, lambda density: f"{plain(density)} kg/m³"))]


def print_pulley_inputs(inp: BeltInput, out: Out) -> None:
    if not inp.pulleys.given:
        out(f"Kasnaklar: deliksiz ve dolu gövdeli, yoğunluk {plain(inp.pulleys.density[0])} kg/m³ ({ASSUMED})")
        return
    out("Kasnaklar:")
    for name, value, source in pulley_rows(inp.pulleys):
        out(f"  {name}: {value} ({source})")


# ------------------------------------------------------------------ gövdeler

def _print_v_table(r: VResult, out: Out) -> None:
    groove, profile = GROOVES[r.size], PROFILES[r.size]
    e, f, c = plain(profile.spacing), plain(profile.edge), plain(profile.groove)
    out(f"{r.size} yivi: bd = {plain(groove.width)} mm, t = {plain(groove.depth)} mm, e = {e} mm, f = {f} mm, c = {c} mm, yiv açısı "
        f"α = 34° (d ≤ {plain(groove.small_angle_limit)} mm) ya da 38° ({FROM_TABLE}, DIN 2211)")
    out(f"δ = {plain(groove.rim)} mm (jantın yiv altındaki en küçük kalınlığı, yaygın tasarım tablosu)")
    out(f"B = Bt = (z − 1)·e + 2f = ({r.belts} − 1)·{e} + 2·{f} = {plain(r.bodies[0].face_width)} mm (iki kasnakta da)")


def _print_flat_table(r: FlatResult, out: Out) -> None:
    b, face = plain(r.width), plain(r.bodies[0].face_width)
    if r.width > FLAT_FACE_LIMIT * (1 + TOL):
        out(f"B = Bt = {plain(FLAT_FACE_SHARE)}·b = {plain(FLAT_FACE_SHARE)}·{b} = {_size(FLAT_FACE_SHARE * r.width)} mm → "
            f"{FLAT_FACE_STEP} mm'nin katına yukarı yuvarlanır, {face} mm (iki kasnakta da)")
    else:
        out(f"B = Bt = {face} mm (iki kasnakta da; ISO 22 dizisinde b = {b} mm'ye yeten ilk genişliğin bir sonrası)")
    heights = [f"{name} h = " + ("tabloda yok" if body.crown is None else f"{plain(body.crown)} mm")
               for name, body in zip(("küçük kasnakta", "büyük kasnakta"), r.bodies)]
    wide = f", {WIDE_PULLEY} mm'den geniş kasnak" if r.bodies[0].total_width > WIDE_PULLEY else ""
    out(f"Bombe (ISO 100{wide}, en az): {', '.join(heights)}; genellikle büyük kasnağa verilir; kütleye ve modele girmez")


def _print_timing_table(r: TimingResult, out: Out) -> None:
    shape = TOOTH_SPACES[r.size]
    out(f"{r.size} diş boşluğu: 2u = {plain(shape.pitch_line)} mm, bw = {plain(shape.bottom_width)} mm, "
        f"hg = {plain(shape.depth)} mm, φ = {plain(shape.flank_degrees)}°, rb = {plain(shape.root_radius)} mm, "
        f"rt = {plain(shape.tip_radius)} mm ({FROM_TABLE}, ISO 5294)")
    out(f"Bilezik: yükseklik K = {plain(shape.flange_height)} mm, kalınlık tb = {plain(shape.flange_width)} mm ({FROM_TABLE})")
    limit, d1 = LARGE_FLANGE_DISTANCE * r.diameter[0], _size(r.diameter[0])
    flanged = r.bodies[1].flange_diameter is not None
    out(f"Küçük kasnak iki yandan bileziklidir; a ≥ {LARGE_FLANGE_DISTANCE}·d1 ise büyük kasnak da:")
    out(f"  {LARGE_FLANGE_DISTANCE}·d1 = {LARGE_FLANGE_DISTANCE}·{d1} = {_size(limit)} mm {'≤' if flanged else '>'} "
        f"a = {fmt(r.center_distance, 4)} mm → büyük kasnak {'bilezikli' if flanged else 'bileziksiz'}")
    belt = next(b for b in shape.faces if b >= r.width * (1 - TOL))
    standard = "" if abs(belt - r.width) < 1e-9 else f" standart değil, sonraki standart genişlik {plain(belt)} mm:"
    with_flange, without = map(plain, shape.faces[belt])
    out(f"Dişli kısmın genişliği B, b = {plain(r.width)} mm{standard or ' için'} bilezikli kasnakta {with_flange} mm, bileziksizde "
        f"{without} mm ({FROM_TABLE})")
    out(f"δ = hg + {RIM_ALLOWANCE} = {plain(shape.depth)} + {RIM_ALLOWANCE} = {plain(shape.depth + RIM_ALLOWANCE)} mm (jantın diş dibi "
        "altındaki en küçük kalınlığı)")


def _print_v_sizes(r: VResult, i: int, out: Out) -> None:
    body, groove, c = r.bodies[i], GROOVES[r.size], PROFILES[r.size].groove
    d, da, t = plain(r.diameter[i]), _size(body.outer_diameter), plain(groove.depth)
    small = body.groove_angle == SMALL_ANGLE
    angle, (top, bottom) = "34°" if small else "38°", groove_widths(r.size, r.diameter[i])
    out(f"  da = d + 2c = {d} + 2·{plain(c)} = {da} mm (dış çap)")
    out(f"  dr = da − 2t = {da} − 2·{t} = {_size(body.root_diameter)} mm (yiv dibi)")
    out(f"  α = {angle} (d {'≤' if small else '>'} {plain(groove.small_angle_limit)} mm)")
    out(f"  b1 = bd + 2c·tan(α/2) = {plain(groove.width)} + 2·{plain(c)}·tan({angle}/2) = {fmt(top, 5)} mm (yivin dış çaptaki "
        "genişliği)")
    out(f"  b3 = bd − 2(t − c)·tan(α/2) = {plain(groove.width)} − 2·({t} − {plain(c)})·tan({angle}/2) = {fmt(bottom, 5)} mm (dipteki "
        "genişliği)")


def _print_timing_sizes(r: TimingResult, i: int, out: Out) -> None:
    body, shape = r.bodies[i], TOOTH_SPACES[r.size]
    d, da = _size(r.diameter[i]), _size(body.outer_diameter)
    out(f"  da = d − 2u = {d} − {plain(shape.pitch_line)} = {da} mm (dış çap)")
    out(f"  dr = da − 2hg = {da} − 2·{plain(shape.depth)} = {_size(body.root_diameter)} mm (diş dibi)")
    face = plain(body.face_width)
    if body.flange_diameter is None:
        out(f"  B = Bt = {face} mm (bileziksiz)")
    else:
        out(f"  de = da + 2K = {da} + 2·{plain(shape.flange_height)} = {_size(body.flange_diameter)} mm (bileziğin dış çapı)")
        out(f"  Bt = B + 2tb = {face} + 2·{plain(shape.flange_width)} = {plain(body.total_width)} mm (B = {face} mm)")


def _print_flat_sizes(r: FlatResult, i: int, out: Out) -> None:
    d = plain(r.diameter[i])
    out(f"  da = dr = d = {d} mm")
    out(f"  δ = {plain(FLAT_RIM_SHARE)}·d + {RIM_ALLOWANCE} = {plain(FLAT_RIM_SHARE)}·{d} + {RIM_ALLOWANCE} = "
        f"{_size(r.bodies[i].rim)} mm (jantın en küçük kalınlığı)")


def _print_wall(body: PulleyBody, kind: str, out: Out) -> None:
    if body.wall is None:
        out("  Delik yok; cidar denetlenmez")
        return
    dr, bore, depth, minus = _size(body.root_diameter), plain(body.bore), "", ""
    if body.keyway:
        width, t2 = keyway_size(body.bore)
        depth, minus = f" − {plain(t2)}", f", feder yuvası b_y = {plain(width)} mm, t2 = {plain(t2)} mm, DIN 6885"
    out(f"  s = dr/2 − delik/2{' − t2' if body.keyway else ''} = {dr}/2 − {bore}/2{depth} = {_size(body.wall)} mm (delik ile {ROOT_NAMES[kind][0]} "
        f"arasındaki cidar; delik {bore} mm{minus})")
    if body.keyway:
        reach, limit, digits = bore_reach(body.bore, True), body.root_diameter / 2, 4
        while reach != limit and digits < 12 and fmt(reach, digits) == fmt(limit, digits):
            digits += 1
        inside = reach < limit * (1 - TOL)
        _formula(out, "yuvanın köşesi", "√[(delik/2 + t2)² + (b_y/2)²]",
                 f"√[({bore}/2 + {plain(t2)})² + ({plain(width)}/2)²] = {fmt(reach, digits)} mm {'<' if inside else '≥'} dr/2 = "
                 f"{fmt(limit, digits)} mm" + ("" if inside else f" → {ROOT_NAMES[kind][1]} ulaşıyor"), indent="  ")


def _print_web(inp: BeltInput, i: int, body: PulleyBody, out: Out) -> None:
    """Gövdenin biçimi: dolu ya da perdeli, nedeniyle."""
    given, hub_given, bore = inp.pulleys.web[i], inp.pulleys.hub_diameter[i], body.bore
    if given == 0:
        out(f"  Gövde dolu ({GIVEN})")
        return
    if hub_given is None and not bore:
        out("  Gövde dolu (delik ve göbek çapı verilmediği için perde yapılmaz)")
        return
    width, dr, rim = plain(body.total_width), _size(body.root_diameter), _size(body.rim)
    hub, inner = hub_given or HUB_RATIO * bore, body.root_diameter - 2 * body.rim
    web = float(max(MIN_WEB, _web_steps(body, out))) if given is None else given
    if given is not None:
        out(f"  S = {plain(given)} mm ({GIVEN}; perdenin kalınlığı)")
    out(f"  Dh = {plain(hub)} mm ({GIVEN}; göbek çapı)" if hub_given else
        f"  Dh = {plain(HUB_RATIO)}·delik = {plain(HUB_RATIO)}·{plain(bore)} = {plain(hub)} mm (göbek çapı)")
    out(f"  Di = dr − 2δ = {dr} − 2·{rim} = {_size(inner)} mm (jantın iç çapı)")
    height, depth = (inner - hub) / 2, (body.total_width - web) / 2
    signs = ["≥" if value >= limit * (1 - TOL) else "<" for value, limit in ((height, WEB_HEIGHT), (depth, WEB_DEPTH))]
    out(f"  (Di − Dh)/2 = ({_size(inner)} − {plain(hub)})/2 = {_size(height)} mm {signs[0]} {WEB_HEIGHT} mm")
    out(f"  (Bt − S)/2 = ({width} − {plain(web)})/2 = {_size(depth)} mm {signs[1]} {WEB_DEPTH} mm → "
        + ("perdeli gövde" if body.web is not None else "perdeye yer yok, gövde dolu"))


def _web_steps(body: PulleyBody, out: Out) -> int:
    """S'nin program seçerken yuvarlanmadan önceki adımı."""
    share = body.total_width / WEB_SHARE
    out(f"  S: Bt/{WEB_SHARE} = {plain(body.total_width)}/{WEB_SHARE} = {_size(share)} mm → tam mm'ye yukarı yuvarlanır, en az "
        f"{MIN_WEB} mm: S = {max(MIN_WEB, round_up(share))} mm (perdenin kalınlığı)")
    return round_up(share)


def _print_volume(r: BeltResult, i: int, out: Out) -> None:
    body = r.bodies[i]
    da, face, width, parts = _size(body.outer_diameter), plain(body.face_width), plain(body.total_width), []
    if body.volume is None:
        out("  V = –, m = –: delik ya da feder yuvası gövdeye sığmıyor")
        return
    if isinstance(r, VResult):
        (top, bottom), t = (fmt(b, 5) for b in groove_widths(r.size, r.diameter[i])), plain(GROOVES[r.size].depth)
        area, radius = groove_section(r.size, r.diameter[i])
        outer = math.pi / 4 * body.outer_diameter ** 2 * body.face_width - 2 * math.pi * radius * area * r.belts
        out(f"  A = (b1 + b3)/2·t = ({top} + {bottom})/2·{t} = {_sig(area)} mm² (bir yivin kesiti)")
        _formula(out, "rA", "da/2 − t/3·(b1 + 2·b3)/(b1 + b3) (kesitin ağırlık merkezinin yarıçapı)",
                 f"{da}/2 − {t}/3·({top} + 2·{bottom})/({top} + {bottom}) = {_sig(radius)} mm", indent="  ")
        _formula(out, "V_dış", "π/4·da²·B − z·2π·rA·A",
                 f"π/4·{da}²·{face} − {r.belts}·2π·{_sig(radius)}·{_sig(area)} = {_sig(outer)} mm³", indent="  ")
    elif isinstance(r, TimingResult):
        area = tooth_area(r.size, r.teeth[i])
        outer = area * body.face_width
        out(f"  A_diş = {_sig(area)} mm² (deliksiz enine kesit; alan, {r.teeth[i]} dişin profilinden bulunur: doğru ve yaylar)")
        if body.flange_diameter is None:
            out(f"  V_dış = A_diş·B = {_sig(area)}·{face} = {_sig(outer)} mm³")
        else:
            de, tb = _size(body.flange_diameter), TOOTH_SPACES[r.size].flange_width
            outer += 2 * math.pi / 4 * body.flange_diameter ** 2 * tb
            out(f"  V_dış = A_diş·B + 2·π/4·de²·tb = {_sig(area)}·{face} + 2·π/4·{de}²·{plain(tb)} = {_sig(outer)} mm³")
    else:
        outer = math.pi / 4 * body.outer_diameter ** 2 * body.face_width
        out(f"  V_dış = π/4·d²·B = π/4·{da}²·{face} = {_sig(outer)} mm³")
    names = ["V_dış"]
    if body.bore:
        bore, volume = plain(body.bore), math.pi / 4 * body.bore ** 2 * body.total_width
        out(f"  V_delik = π/4·delik²·Bt = π/4·{bore}²·{width} = {_sig(volume)} mm³")
        names, parts = [*names, "V_delik"], [*parts, volume]
    if body.keyway:
        (b, t2), half, area = map(plain, keyway_size(body.bore)), plain(body.bore / 2), keyway_area(body.bore, True)
        _formula(out, "A_yuva", "b_y·(R + t2) − [b_y/2·√(R² − b_y²/4) + R²·asin(b_y/(2R))], R = delik/2 (delik dışında kalan)",
                 f"{b}·({half} + {t2}) − [{b}/2·√({half}² − {b}²/4) + {half}²·asin({b}/(2·{half}))] = {_sig(area)} mm²", indent="  ")
        out(f"  V_yuva = A_yuva·Bt = {_sig(area)}·{width} = {_sig(area * body.total_width)} mm³")
        names, parts = [*names, "V_yuva"], [*parts, area * body.total_width]
    if body.web is not None:
        inner, hub, web = _size(body.rim_inner), plain(body.hub_diameter), plain(body.web)
        gap = math.pi / 4 * (body.rim_inner ** 2 - body.hub_diameter ** 2) * (body.total_width - body.web)
        out(f"  V_boşluk = π/4·(Di² − Dh²)·(Bt − S) = π/4·({inner}² − {hub}²)·({width} − {web}) = {_sig(gap)} mm³ (perdenin iki yanı)")
        names, parts = [*names, "V_boşluk"], [*parts, gap]
    numbers = " − ".join(map(_sig, (outer, *parts)))
    out(f"  V = {' − '.join(names)} = {numbers} = {_sig(body.volume)} mm³" if parts else f"  V = V_dış = {_sig(body.volume)} mm³")
    out(f"  m = ρ·V/10⁹ = {plain(body.density)}·{_sig(body.volume)}/10⁹ = {_sig(body.mass)} kg")


TABLES = {VResult: _print_v_table, FlatResult: _print_flat_table, TimingResult: _print_timing_table}
SIZES = {VResult: _print_v_sizes, FlatResult: _print_flat_sizes, TimingResult: _print_timing_sizes}


def print_bodies(inp: BeltInput, r: BeltResult, out: Out) -> None:
    TABLES[type(r)](r, out)
    for i, (name, body) in enumerate(zip(NAMES, r.bodies)):
        out(f"{name}:")
        SIZES[type(r)](r, i, out)
        _print_wall(body, inp.type, out)
        _print_web(inp, i, body, out)
        _print_volume(r, i, out)
    masses = ", ".join(f"{name} " + ("hesaplanamadı" if body.mass is None else f"{mass_text(body.mass)} kg")
                       for name, body in zip(PULLEYS, r.bodies))
    out(f"Bu kütle mil tasarımında stiffness.masses_kg alanına yazılır: {masses}.")


# ------------------------------------------------------------------ kontrol ve özet

WALL_RESULTS = {RIM_OK: "uygun", RIM_THIN: "ince", RIM_FAIL: "SAĞLANMIYOR"}


def wall_checks(inp: BeltInput, r: BeltResult) -> list[str]:
    """Delikli kasnaklarda s ile δ."""
    lines = []
    for name, body in zip(PULLEYS, r.bodies):
        if body.wall is None:
            continue
        shown, limit = compare(body.wall, body.rim, 3)
        corner = f", yuvanın köşesi {ROOT_NAMES[inp.type][1]} ulaşıyor" if body.state == RIM_FAIL and body.wall > TOL else ""
        lines.append(f"cidar, {name}: s = {shown} {'≥' if body.state == RIM_OK else '<'} δ = {limit} mm{corner} → "
                     f"{WALL_RESULTS[body.state]}")
    return lines


def body_summary(r: BeltResult) -> list[list[str]]:
    outer = [] if isinstance(r, FlatResult) else [["Dış çap da [mm]", *(_size(body.outer_diameter) for body in r.bodies)]]
    return [*outer, ["Toplam genişlik Bt [mm]", *(plain(body.total_width) for body in r.bodies)],
            ["Kütle [kg]", *(mass_text(body.mass) for body in r.bodies)]]
