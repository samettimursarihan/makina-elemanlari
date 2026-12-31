"""Cıvata bağlantısı hesabının raporu, terminal ve PDF için: formül, sayıların yerine konması, sonuç."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from shaft_sizing.report import fmt
from shaft_sizing.text_report import (
    ASSUMED,
    FROM_TABLE,
    GIVEN,
    Out,
    Section,
    _deg,
    _formula,
    _sig,
    _table,
    plain,
    print_sections,
    significant,
)
from shaft_sizing.verdict import STATUS_OK, TOL, _check, print_notices

from .design import FRICTION_DIAMETER, PROBLEMS, bolt_force, load_levels, preload_factor
from .loads import joint_loads
from .models import (
    AUTO,
    FORCE,
    LOAD_MULTIPLE,
    TORQUE,
    BoltLoad,
    Candidate,
    GripInput,
    GroupResult,
    JointDesign,
    JointInput,
    JointResult,
    Peak,
)
from .stiffness import bearing_diameter, hole_diameter, segment_diameters, settling_counts
from .tables import COARSE_SIZES, LENGTHS, THREAD_LENGTHS, TRIED_GRADES, settling_parts

NO_SELECTION = "Denenen ölçü ve kalitelerin hiçbiri uygun değil."
TableWriter = Callable[[Out, Sequence[Sequence[str]], int], None]      # tabloyu yazan; PDF'te yerini tutan
# Denemenin sağlamadığı koşul → yapılabilecek; akmanınki tasarıma bağlıdır (advice)
ADVICE = {
    "yorulma": "cıvata sayısını artırın ya da daha kalın parçalar ve ince şaftlı cıvatayla Φ'yi küçültün",
    "kalan ön gerilme": "ön gerilmeyi ya da cıvata sayısını artırın",
    "kayma": "ön gerilmeyi, cıvata sayısını ya da sürtünen yüzey sayısını artırın",
    "diş basıncı": "daha uzun diş (gövdeye vidalayın ya da derinliği artırın) ya da daha çok cıvata kullanın",
    "cıvata boyu": "'bolted_joint.bolt.length_mm' değerini büyütün ya da alanı silin, boyu program seçsin",
    "vidalama derinliği": "'bolted_joint.tapped.depth_mm' değerini büyütün ya da daha dayanıklı bir gövde seçin",
    PROBLEMS["no_fatigue"]: "'bolted_joint.fatigue_limit_mpa' ile σA değerini girin",
    PROBLEMS["no_room"]: "'bolted_joint.grip.outer_diameter_mm' değerini büyütün",
}
LINEAR = "Cıvata ve parçalar akma sınırına kadar doğrusal davranır."
GROUP_ASSUMPTION = "Grupta moment, ağırlık merkezinden doğrusal dağılır; birleşme yüzeyi açılmaz ve rijittir."
SHEAR_ASSUMPTION = "Enine kuvvet yalnız parçalar arasındaki sürtünmeyle taşınır, cıvata gövdesi kesmeye çalışmaz."
ASSUMPTIONS = (
    "Burulma gerilmesi sıkmadan sonra azalmaz (güvenli yan).",
    "Başın ve somunun esnekliği ile rondelalar hesaba katılmaz.",
    "Ön gerilme anlık yüklerden sonra da korunur.",
    "Kapsam dışı: sıkma yöntemindeki dağılım, baş altındaki yüzey basıncı, cıvatada eğilme, sıcaklık farkı, uygun (sıkı geçme) "
    "cıvata ve hareket vidası.",
)


def source_of(inp: JointInput, name: str) -> str:
    return GIVEN if name in inp.given else ASSUMED


def _n(value: float) -> str:
    """Hesaplanan değer: tam sayı ve kısa yazılabilen olduğu gibi, ötekiler altı anlamlı basamakla."""
    short = value == round(value) or abs(value) < 1000 and abs(value - round(value, 3)) <= 1e-12 * abs(value)
    return plain(value) if short else _sig(value)


def _long(value: float) -> str:
    """Farkı alınan büyük toplamlar: sonucun basamakları kaybolmasın."""
    return plain(value) if value == round(value) else significant(value, 10)


def _p(value: float, text: Callable[[float], str] = _n) -> str:
    """Formülün ortasında: eksi sayı ayraç içinde. Girilen değerde text=plain."""
    return f"({text(value)})" if value < 0 else text(value)


def short_number(value: float) -> str:
    """Özetteki sayı: üç anlamlı basamak."""
    return "0" if value == 0 else fmt(value, max(0, 2 - math.floor(math.log10(abs(value)))))


def size_text(name: str) -> str:
    """'M12x1.25' → 'M12×1,25'"""
    return name.replace("x", "×").replace(".", ",")


def _t(level: float) -> str:
    """Formülde yük düzeyinin çarpanı: en büyük yükte yazılmaz."""
    return "" if level == 1 else f"{_p(level)}·"


def _which(inp: JointInput, peak: Peak) -> str:
    """' (3. cıvata, t = R)' gibi; tek tür cıvata ve durağan yükte boş."""
    parts = [f"{peak.index + 1}. cıvata"] if inp.group is not None else []
    if inp.load_ratio != 1:
        parts.append("en büyük yükte" if peak.level == 1 else "en küçük yükte, t = R")
    return f" ({', '.join(parts)})" if parts else ""


def _thicknesses(grip: GripInput) -> str:
    return " + ".join(plain(t) for t in (*(layer.thickness for layer in grip.layers), *(
        [grip.gasket.thickness] if grip.gasket else [])))


# ------------------------------------------------------------------ girdiler

LEVELS = {1: "yük durağan", 0: "yük sıfırla en büyük değeri arasında değişir", -1: "yük tam değişken"}


def _print_load_inputs(inp: JointInput, out: Out) -> None:
    if inp.pressure is not None:
        out(f"Eksenel yük basınçtan: p = {plain(inp.pressure[0])} bar, D = {plain(inp.pressure[1])} mm ({GIVEN})")
    elif inp.axial is not None:
        out(f"Toplam eksenel yük F = {plain(inp.axial)} N ({GIVEN})")
    if inp.shear is not None:
        out(f"Toplam enine yük FQ = {plain(inp.shear)} N ({GIVEN}); sürtünmeyle taşınır")
    if inp.group is not None:
        fx, fy, fz = map(plain, inp.group.force)
        x, y, z = map(plain, inp.group.point)
        out(f"Kuvvet: Fx = {fx} N, Fy = {fy} N, Fz = {fz} N ({GIVEN}); x sağa, y yukarı, z parçadan dışarı (bağlantıyı ayıran yön)")
        out(f"Etkidiği nokta: X = {x} mm, Y = {y} mm, Z = {z} mm ({GIVEN}); z = 0 birleşme yüzeyi")
    if not (inp.has_axial or inp.has_shear):
        out("Yük yok; yalnız sıkma hesaplanır")
        return
    out(f"Yük oranı R = {plain(inp.load_ratio)} ({source_of(inp, 'load_ratio')}): "
        f"{LEVELS.get(inp.load_ratio, 'en küçük yük en büyüğün R katıdır')}")


def segment_text(diameter: float | None) -> str:
    return "dişli kısım (d3)" if diameter is None else f"Ø{plain(diameter)}"


def _print_grip_inputs(inp: JointInput, out: Out) -> None:
    grip = inp.grip
    layers = "; ".join(f"{plain(layer.thickness)} mm, E = {plain(layer.modulus)} MPa ({GIVEN if layer.given else ASSUMED})"
                       for layer in grip.layers)
    out(f"Sıkılan parçalar: {layers}")
    if grip.gasket is not None:
        out(f"Conta: {plain(grip.gasket.thickness)} mm, E = {plain(grip.gasket.modulus)} MPa, bir cıvataya düşen alan "
            f"{plain(grip.gasket.area)} mm² ({GIVEN})")
    if grip.stiffness is not None:
        out(f"Parçaların rijitliği CD = {plain(grip.stiffness)} N/mm ({GIVEN})")
    elif grip.area is not None:
        out(f"Eşdeğer silindirin alanı AD = {plain(grip.area)} mm² ({GIVEN})")
    else:
        out(f"Parçaların dış çapı: geniş kabul edilir ({ASSUMED})" if grip.outer_diameter is None else
            f"Parçaların dış çapı DA = {plain(grip.outer_diameter)} mm ({GIVEN})")
    body, modulus = inp.bolt, f"E = {plain(inp.bolt.modulus)} MPa ({source_of(inp, 'bolt.modulus_mpa')})"
    if body.segments is not None:
        out(f"Şaft: {'; '.join(f'{segment_text(d)} × {plain(length)} mm' for d, length in body.segments)} ({GIVEN}); {modulus}")
    else:
        length = "program seçer" if body.length is None else f"l = {plain(body.length)} mm ({GIVEN})"
        out(f"Cıvata boyu: {length}; {modulus}")
    if inp.settling is None:
        out(f"Oturma: hesaba katılmaz ({ASSUMED})")
    elif inp.settling.loss is not None:
        out(f"Oturma δo = {plain(inp.settling.loss)} µm ({GIVEN})")
    else:
        out(f"Yüzey pürüzlülüğü Rz = {plain(inp.settling.roughness)} µm ({GIVEN}); oturma tablodan")


def preload_text(inp: JointInput) -> str:
    kind, value = inp.preload.kind, inp.preload.value
    if kind == AUTO:
        return f"yükten bulunur ({source_of(inp, 'preload')})"
    if kind == LOAD_MULTIPLE:
        return f"eksenel yükün {plain(value)} katı ({GIVEN})"
    if kind == FORCE:
        return f"FM = {plain(value)} N ({GIVEN})"
    if kind == TORQUE:
        return f"sıkma momenti Ms = {plain(value / 1e3)} N·m ({GIVEN})"
    return f"akma sınırının {plain(value)} katı ({GIVEN})"


def _print_inputs(inp: JointInput, out: Out) -> None:
    size = "ölçüyü program seçer" if inp.size is None else f"{size_text(inp.size)} ({GIVEN})"
    grade = "kaliteyi program seçer" if inp.grade is None else f"kalite {inp.grade} ({GIVEN})"
    count = f"{inp.count} cıvata ({GIVEN if inp.group else source_of(inp, 'count')})"
    out(f"Cıvata: {size}, {grade}; {count}")
    _print_load_inputs(inp, out)
    if inp.grip is not None:
        _print_grip_inputs(inp, out)
    elif inp.has_axial:
        out(f"Rijitlik oranı CD/Cz = {plain(inp.stiffness_ratio)} ({GIVEN})")
    if inp.has_axial:
        out(f"Yükün etkidiği düzlemlerin faktörü n = {plain(inp.load_plane_factor)} ({source_of(inp, 'load_plane_factor')})")
    if inp.tapped is None:
        out(f"Karşı diş: somun ({ASSUMED})")
    else:
        material = f", {inp.tapped.material}" if inp.tapped.material else "; malzemesi girilmedi, derinlik denetlenmez"
        out(f"Karşı diş: gövdeye vidalanır, derinlik {plain(inp.tapped.depth)} mm{material} ({GIVEN})")
    diameter = (f"DK = {plain(FRICTION_DIAMETER)}·d ({ASSUMED})" if inp.bearing_friction_diameter is None else
                f"DK = {plain(inp.bearing_friction_diameter)} mm ({GIVEN})")
    out(f"Sürtünme: dişte μ = {plain(inp.thread_friction)}, baş altında μ = {plain(inp.head_friction)} "
        f"({source_of(inp, 'friction')}); {diameter}")
    if inp.has_shear:
        out(f"Parçalar arasında μT = {plain(inp.joint_friction)} ({source_of(inp, 'joint.friction')}), sürtünen yüzey sayısı "
            f"i = {inp.surfaces} ({source_of(inp, 'joint.surfaces')})")
    out(f"Ön gerilme: {preload_text(inp)}")
    if inp.has_axial or inp.min_clamp:
        out(f"Bir cıvatada kalması istenen sıkma kuvveti Fmin = {plain(inp.min_clamp)} N ({source_of(inp, 'min_clamp_n')})")
    wanted = [("akma", inp.yield_safety, "yield")]
    if inp.has_axial and inp.load_ratio != 1:
        wanted.append(("yorulma", inp.fatigue_safety, "fatigue"))
    if inp.has_shear:
        wanted.append(("kayma", inp.slip_safety, "slip"))
    out("İstenen emniyetler: " + ", ".join(f"{name} {plain(value)} ({source_of(inp, f'safety.{key}')})" for name, value, key in wanted))
    if inp.fatigue_limit is not None and inp.has_axial and inp.load_ratio != 1:
        out(f"Yorulma dayanımı σA = {plain(inp.fatigue_limit)} MPa ({GIVEN})")
    if inp.thread_pressure is not None:
        out(f"Dişte izin verilen yüzey basıncı {plain(inp.thread_pressure)} MPa ({GIVEN})")


# ------------------------------------------------------------------ seçim

def candidate_columns(inp: JointInput) -> tuple[str, ...]:
    """Olmayan yükün sütunu yazılmaz."""
    return ("Kalite", "Ölçü", "FM [N]", "Ms [N·m]", "SA", *(("SD",) if inp.has_axial and inp.load_ratio != 1 else ()),
            *(("Fkal [N]",) if inp.has_axial else ()), *(("SK",) if inp.has_shear else ()), "Durum")


def _candidate_values(inp: JointInput, r: JointResult) -> list[str]:
    values = [fmt(r.mounting, 0), fmt(r.tightening_torque / 1e3), fmt(r.yield_safety)]
    if inp.has_axial and inp.load_ratio != 1:
        values.append("–" if r.fatigue_safety is None else fmt(r.fatigue_safety))
    if inp.has_axial:
        values.append(fmt(r.clamp.value, 0))
    if inp.has_shear:
        values.append("–" if r.slip_safety is None else fmt(r.slip_safety.value))
    return values


def advice(inp: JointInput, reason: str) -> str:
    """Seçim yapılamayınca, denemelerin sağlamadığı bir koşul için yapılabilecek."""
    if reason != "akma":
        return ADVICE[reason]
    ways = ["cıvata sayısını artırın", *(["ölçüyü büyütün"] if inp.size is not None else []),
            *(["kaliteyi yükseltin"] if inp.grade not in (None, TRIED_GRADES[-1]) else []),
            *(["istenen ön gerilmeyi azaltın"] if inp.preload.kind != AUTO else []),
            *(["parçalar arasındaki sürtünmeyi ya da sürtünen yüzey sayısını artırın"] if inp.has_shear else [])]
    return " ya da ".join(ways)


def _verdict(c: Candidate) -> str:
    return STATUS_OK if c.ok else f"{'hesaplanamaz' if c.result is None else 'uygun değil'}: {c.reason}"


def candidate_rows(design: JointDesign) -> list[list[str]]:
    """candidate_columns sırasıyla denemeler; hesaplanamayanda nedeni yazar."""
    empty = ["–"] * (len(candidate_columns(design.inp)) - 3)
    return [[c.grade, size_text(c.size), *(empty if c.result is None else _candidate_values(design.inp, c.result)), _verdict(c)]
            for c in design.candidates]


def _wanted_text(inp: JointInput) -> str:
    """Aranan koşullar; olmayan yükün koşulu yazılmaz."""
    wanted = [f"SA ≥ {plain(inp.yield_safety)}"]
    if inp.has_axial:
        if inp.load_ratio != 1:
            wanted.append(f"SD ≥ {plain(inp.fatigue_safety)}")
        wanted.append("Fkal > 0" if not inp.min_clamp else f"Fkal ≥ {plain(inp.min_clamp)} N")
    if inp.has_shear:
        wanted.append(f"SK ≥ {plain(inp.slip_safety)}")
    if inp.thread_pressure is not None:
        wanted.append(f"p ≤ {plain(inp.thread_pressure)} MPa")
    if inp.tapped is not None and inp.tapped.material is not None:
        wanted.append("yeterli vidalama derinliği")
    return ", ".join(wanted)


def advice_lines(design: JointDesign) -> list[str]:
    """Seçim yoksa, denemelerin sağlamadığı her koşul için yapılabilecek."""
    reasons = dict.fromkeys(reason for c in design.candidates for reason in c.reason.split(", "))
    return [f"{reason}: {advice(design.inp, reason)}" for reason in reasons]


def _print_selection(design: JointDesign, out: Out, table: TableWriter) -> None:
    inp = design.inp
    if inp.size is None:
        out(f"Kaba dişli ölçüler ({COARSE_SIZES[0]}…{COARSE_SIZES[-1]}) küçükten büyüğe denenir, ilk uygun ölçüde durulur.")
    if inp.grade is None:
        out(f"Kaliteler sırayla denenir: {', '.join(TRIED_GRADES)}. Seçilen, uygun çıkan ilk kalitedir.")
    out(f"Aranan: {_wanted_text(inp)}.")
    table(out, [candidate_columns(inp), *candidate_rows(design)], 2)
    if design.result is None:
        out(f"{NO_SELECTION} Ne yapılabilir:")
        for line in advice_lines(design):
            out(f"  • {line}")
    else:
        r = design.result
        out(f"Seçilen: {size_text(r.thread.name)}, kalite {r.grade}. Bundan sonraki bölümler bu seçimle.")


# ------------------------------------------------------------------ cıvata başına yük

def _print_group(inp: JointInput, loads: Sequence[BoltLoad], g: GroupResult, out: Out, table: TableWriter) -> None:
    count, (fx, fy, fz), (px, py, pz) = inp.count, inp.group.force, inp.group.point
    (rx, ry), (mx, my, mz), (sxx, syy, sxy) = g.arm, g.moment, g.sums
    out("Koordinatlar cıvataların ağırlık merkezinden ölçülür: x' = x − xs, y' = y − ys")
    for name, axis in (("xs", 0), ("ys", 1)):
        total = math.fsum(place[axis] for place in inp.group.positions)
        out(f"{name} = Σ{name[0]}/z = {_n(total)}/{count} = {_n(g.center[axis])} mm")
    out(f"rx = X − xs = {plain(px)} − {_p(g.center[0])} = {_n(rx)} mm, ry = Y − ys = {plain(py)} − {_p(g.center[1])} = {_n(ry)} mm")
    if inp.has_axial:
        out(f"Mx = ry·Fz − Z·Fy = {_n(ry)}·{_p(fz, plain)} − {_p(pz, plain)}·{_p(fy, plain)} = {_long(mx)} N·mm")
        out(f"My = Z·Fx − rx·Fz = {plain(pz)}·{_p(fx, plain)} − {_p(rx)}·{_p(fz, plain)} = {_long(my)} N·mm")
    if inp.has_shear:
        out(f"Mz = rx·Fy − ry·Fx = {_n(rx)}·{_p(fy, plain)} − {_p(ry)}·{_p(fx, plain)} = {_long(mz)} N·mm")
    out(f"Σx'² = {_long(sxx)} mm², Σy'² = {_long(syy)} mm², Σx'y' = {_long(sxy)} mm²")
    if inp.has_axial:
        _print_slope(g, out)
        out("Fiş = Fz/z + a·x' + b·y' (artı: bağlantıyı ayırır, eksi: bastırır)")
    if inp.has_shear:
        out(f"J = Σx'² + Σy'² = {_n(sxx)} + {_n(syy)} = {_n(sxx + syy)} mm²")
        out("Qx = Fx/z − Mz·y'/J, Qy = Fy/z + Mz·x'/J, Q = √(Qx² + Qy²)")
    columns = ("Cıvata", "x' [mm]", "y' [mm]", *(("Fiş [N]",) if inp.has_axial else ()),
               *(("Qx [N]", "Qy [N]", "Q [N]") if inp.has_shear else ()))
    table(out, [columns, *([str(i), fmt(b.x), fmt(b.y), *([fmt(b.axial, 1)] if inp.has_axial else []),
                            *([fmt(v, 1) for v in (b.shear_x, b.shear_y, b.shear)] if inp.has_shear else [])]
                           for i, b in enumerate(loads, start=1))], 0)


def _print_slope(g: GroupResult, out: Out) -> None:
    (mx, my, _), (sxx, syy, sxy), (a, b) = g.moment, g.sums, g.slope
    if g.direction is not None:
        ux, uy = g.direction
        out(f"Cıvatalar bir doğru üzerinde; doğrunun yönü u = ({_n(ux)}; {_n(uy)}). Moment yalnız doğru boyunca dağılır:")
        for name, part, value in (("a", ux, a), ("b", uy, b)):
            out(f"{name} = (Mx·uy − My·ux)·u{'x' if name == 'a' else 'y'}/(Σx'² + Σy'²) = ({_n(mx)}·{_p(uy)} − {_p(my)}·{_p(ux)})·"
                f"{_p(part)}/({_n(sxx)} + {_n(syy)}) = {_n(value)} N/mm")
        return
    out("a ve b, Σx'²·a + Σx'y'·b = −My ve Σx'y'·a + Σy'²·b = Mx denklemlerinden:")
    below = f"({_long(sxx)}·{_long(syy)} − {_p(sxy, _long)}²)"
    _formula(out, "a", "−(My·Σy'² + Mx·Σx'y')/[Σx'²·Σy'² − (Σx'y')²]",
             f"−({_long(my)}·{_long(syy)} + {_p(mx, _long)}·{_p(sxy, _long)})/{below} = {_n(a)} N/mm")
    _formula(out, "b", "(Mx·Σx'² + My·Σx'y')/[Σx'²·Σy'² − (Σx'y')²]",
             f"({_long(mx)}·{_long(sxx)} + {_p(my, _long)}·{_p(sxy, _long)})/{below} = {_n(b)} N/mm")


def _print_loads(inp: JointInput, loads: Sequence[BoltLoad], group: GroupResult | None, out: Out, table: TableWriter) -> None:
    if group is not None:
        _print_group(inp, loads, group, out, table)
        _print_hardest(inp, loads, group, out)
    else:
        if inp.pressure is not None:
            pressure, diameter = inp.pressure
            out(f"F = p·π/4·D² = {plain(pressure)}·0,1·π/4·{plain(diameter)}² = {_sig(inp.axial)} N (1 bar = 0,1 MPa)")
        if inp.axial is not None:
            total = _sig(inp.axial) if inp.pressure is not None else plain(inp.axial)
            out(f"Fiş = F/z = {total}/{inp.count} = {_n(loads[0].axial)} N (bir cıvatada, en büyük yükte)")
        if inp.shear is not None:
            out(f"Q = FQ/z = {plain(inp.shear)}/{inp.count} = {_n(loads[0].shear)} N (bir cıvatada, en büyük yükte)")
    if inp.load_ratio != 1:
        out(f"En küçük yükte bütün kuvvetler R = {plain(inp.load_ratio)} ile çarpılır (t = R).")


def hardest(inp: JointInput, loads: Sequence[BoltLoad]) -> int:
    """En çok zorlanan cıvata: en büyük eksenel kuvvetli, eksenel yük yoksa en büyük enine kuvvetli."""
    if inp.has_axial:
        return max(range(len(loads)), key=lambda i: max(t * loads[i].axial for t in load_levels(inp)))
    return max(range(len(loads)), key=lambda i: loads[i].shear)


def _print_hardest(inp: JointInput, loads: Sequence[BoltLoad], g: GroupResult, out: Out) -> None:
    index = hardest(inp, loads)
    b, count, (fx, fy, fz) = loads[index], inp.count, inp.group.force
    out(f"En çok zorlanan {index + 1}. cıvata:")
    if inp.has_axial:
        out(f"  Fiş = {plain(fz)}/{count} + {_p(g.slope[0])}·{_p(b.x)} + {_p(g.slope[1])}·{_p(b.y)} = {_n(b.axial)} N")
    if inp.has_shear:
        mz, polar = g.moment[2], g.sums[0] + g.sums[1]
        out(f"  Qx = {plain(fx)}/{count} − {_p(mz)}·{_p(b.y)}/{_n(polar)} = {_n(b.shear_x)} N")
        out(f"  Qy = {plain(fy)}/{count} + {_p(mz)}·{_p(b.x)}/{_n(polar)} = {_n(b.shear_y)} N")
        out(f"  Q = √({_p(b.shear_x)}² + {_p(b.shear_y)}²) = {_n(b.shear)} N")


# ------------------------------------------------------------------ cıvata ve diş

def _print_thread(inp: JointInput, r: JointResult, out: Out) -> None:
    t = r.thread
    d, pitch = plain(t.d), plain(t.pitch)
    nut = f"; somun yüksekliği m = {plain(t.nut)} mm ({FROM_TABLE}, ISO 4032)" if inp.tapped is None else ""
    out(f"{size_text(t.name)}: d = {d} mm, P = {pitch} mm ({FROM_TABLE}, DIN 13){nut}")
    for name, factor, exact, value in (("d2", "0,649519", t.d - 0.649519 * t.pitch, t.d2),
                                       ("d3", "1,226869", t.d - 1.226869 * t.pitch, t.d3)):
        out(f"{name} = d − {factor}·P = {d} − {factor}·{pitch} = {fmt(exact, 5)} → {plain(value)} mm")
    out(f"H1 = 0,541266·P = 0,541266·{pitch} = {fmt(0.541266 * t.pitch, 5)} → {plain(t.h1)} mm (taşıyan diş yüksekliği)")
    out(f"ds = (d2 + d3)/2 = ({plain(t.d2)} + {plain(t.d3)})/2 = {plain(t.ds)} mm")
    out(f"As = π/4·ds² = π/4·{plain(t.ds)}² = {_sig(t.area)} mm² (gerilme kesiti)")
    if r.reduced_shank:
        out(f"Amin = π/4·dT² = π/4·{plain(r.area_diameter)}² = {_sig(r.area)} mm² (en ince kesit şaftta)")
    else:
        out(f"Amin = As = {_sig(r.area)} mm², dT = ds (en ince kesit dişte)")
    first, second = r.grade.split(".")
    out(f"σAk = {first}·{second}·10 = {plain(r.yield_strength)} MPa (kalite {r.grade})")
    if inp.grip is not None:
        _print_length(inp, r, out)


def _print_length(inp: JointInput, r: JointResult, out: Out) -> None:
    s, t = r.stiffness, r.thread
    out(f"lk = {_thicknesses(inp.grip)} = {_n(s.grip_length)} mm (sıkma boyu)" if inp.grip.parts > 1 else
        f"lk = {_n(s.grip_length)} mm (sıkma boyu)")
    if s.bolt_length is None:
        return
    tapped, lk, length = inp.tapped is not None, _n(s.grip_length), _n(s.bolt_length)
    if inp.bolt.length is None:
        needed = s.needed_length + (0 if tapped else 2 * t.pitch)
        steps = (f"lk + derinlik = {lk} + {plain(inp.tapped.depth)}" if tapped else
                 f"lk + m + 2P = {lk} + {plain(t.nut)} + 2·{plain(t.pitch)}")
        chosen = (f"standart boy l = {length} mm" if s.bolt_length in LENGTHS else
                  f"en uzun standart boyu ({LENGTHS[-1]} mm) aşıyor, l = {length} mm alınır")
        out(f"l ≥ {steps} = {_n(needed)} mm → {chosen}")
    else:
        out(f"l = {length} mm ({GIVEN})")
    extra = next(extra for limit, extra in THREAD_LENGTHS if s.bolt_length <= limit * (1 + TOL))
    out(f"b = 2d + {extra} = 2·{plain(t.d)} + {extra} = {_n(s.thread_length)} mm (diş boyu)")
    if s.full_thread:
        out(f"lş = l − b = {length} − {_n(s.thread_length)} = {_n(s.bolt_length - s.thread_length)} mm > lk: tam dişli cıvata kabul "
            "edilir, lş = 0")
    elif s.shank == 0:
        out("lş = 0 (dişsiz şaft yok: b ≥ l)")
    else:
        out(f"lş = l − b = {length} − {_n(s.thread_length)} = {_n(s.shank)} mm (dişsiz şaft)")
    if tapped and s.bolt_length > s.grip_length:
        out(f"Gövdede en az l − lk = {length} − {lk} = {_n(s.bolt_length - s.grip_length)} mm derinlikte diş gerekir.")


# ------------------------------------------------------------------ rijitlikler

def _print_bolt_stiffness(inp: JointInput, r: JointResult, out: Out) -> None:
    s, modulus = r.stiffness, plain(inp.bolt.modulus)
    if inp.bolt.segments is not None:
        diameters = segment_diameters(inp.bolt, r.thread)
        parts = " + ".join(f"{plain(length)}/{plain(d)}²" for d, (_, length) in zip(diameters, inp.bolt.segments))
        _formula(out, "Cz", "E·π/4/Σ(l/d²) (şaft parçaları seri yaydır)", f"{modulus}·π/4/({parts}) = {_sig(s.bolt)} N/mm")
        return
    core = f"{_n(s.grip_length - s.shank)}/{plain(r.thread.d3)}²"
    if s.shank:
        _formula(out, "Cz", "E·π/4/[lş/d² + (lk − lş)/d3²]",
                 f"{modulus}·π/4/({_n(s.shank)}/{plain(r.thread.d)}² + {core}) = {_sig(s.bolt)} N/mm")
    else:
        out(f"Cz = E·π/4/(lk/d3²) = {modulus}·π/4/({core}) = {_sig(s.bolt)} N/mm")


def _print_area(inp: JointInput, r: JointResult, out: Out) -> None:
    """Eşdeğer silindirin alanı AD."""
    grip, s, t = inp.grip, r.stiffness, r.thread
    if grip.area is not None:
        out(f"AD = {plain(grip.area)} mm² ({GIVEN})")
        return
    head, hole = bearing_diameter(grip, t), hole_diameter(grip, t)
    dw, dh, lk = plain(head), plain(hole), _n(s.grip_length)
    out(f"dw = {dw} mm ({GIVEN if grip.bearing_diameter is not None else f'{FROM_TABLE}, ISO 4014'}), "
        f"dh = {dh} mm ({GIVEN if grip.hole is not None else f'{FROM_TABLE}, ISO 273 orta'})")
    if s.outer_diameter < head:
        out(f"DA = {plain(s.outer_diameter)} mm < dw: başın altında yalnız parçanın halkası kalır")
        out(f"AD = π/4·(DA² − dh²) = π/4·({plain(s.outer_diameter)}² − {dh}²) = "
            f"{_sig(s.area)} mm²")
        return
    outer = min(s.outer_diameter, head + s.grip_length)
    if s.outer_diameter > outer or grip.outer_diameter is None:
        why = "parça geniş" if grip.outer_diameter is None else f"DA = {plain(grip.outer_diameter)} mm bundan büyük"
        out(f"DA = dw + lk = {dw} + {lk} = {_n(outer)} mm ({why})")
    da = _n(outer)
    _formula(out, "AD", "π/4·(dw² − dh²) + π/8·dw·(DA − dw)·{[(lk·dw/DA²)^(1/3) + 1]² − 1}",
             f"π/4·({dw}² − {dh}²) + π/8·{dw}·({da} − {dw})·[(({lk}·{dw}/{da}²)^(1/3) + 1)² − 1] = {_sig(s.area)} mm²")


def _print_stiffness(inp: JointInput, r: JointResult, out: Out) -> None:
    s, grip = r.stiffness, inp.grip
    if grip is not None:
        _print_bolt_stiffness(inp, r, out)
        if grip.stiffness is not None:
            out(f"CD = {plain(grip.stiffness)} N/mm ({GIVEN})")
        else:
            _print_area(inp, r, out)
            parts = [f"{plain(layer.thickness)}/({plain(layer.modulus)}·{_n(s.area)})" for layer in grip.layers]
            formula = "1/Σ[li/(Ei·AD)]"
            if grip.gasket is not None:
                parts.append(f"{plain(grip.gasket.thickness)}/({plain(grip.gasket.modulus)}·{plain(grip.gasket.area)})")
                formula = "1/{Σ[li/(Ei·AD)] + lconta/(Econta·Aconta)}"
            _formula(out, "CD", formula, f"1/[{' + '.join(parts)}] = {_sig(s.parts)} N/mm")
    if inp.has_axial:
        if grip is None:
            out(f"Φ = 1/(1 + CD/Cz) = 1/(1 + {plain(inp.stiffness_ratio)}) = {_sig(s.phi)}")
        else:
            out(f"Φ = Cz/(Cz + CD) = {_n(s.bolt)}/({_n(s.bolt)} + {_n(s.parts)}) = {_sig(s.phi)}")
        out(f"Φe = n·Φ = {plain(inp.load_plane_factor)}·{_sig(s.phi)} = {_sig(r.phi_e)} (eksenel yükün cıvataya giden payı)")


# ------------------------------------------------------------------ ön gerilme

def _print_settling(inp: JointInput, r: JointResult, out: Out) -> None:
    if inp.settling.roughness is not None:
        thread, head, between = (plain(v) for v in settling_parts(inp.settling.roughness, inp.has_shear))
        heads, faces = settling_counts(inp)
        out(f"δo = diş + k·(baş{' ya da somun' if heads == 2 else ''} altı) + j·(ara yüzey) = {thread} + {heads}·{head} + "
            f"{faces}·{between} = {_n(r.settling)} µm ({FROM_TABLE}: Rz = {plain(inp.settling.roughness)} µm, "
            f"{'enine kuvvet de var' if inp.has_shear else 'enine kuvvet yok'})")
    s = r.stiffness
    out(f"Fo = δo/(1/Cz + 1/CD) = {_n(r.settling)}/1000/(1/{_n(s.bolt)} + 1/{_n(s.parts)}) = {_n(r.settling_loss)} N (oturma kaybı)")


def _print_auto(inp: JointInput, r: JointResult, out: Out) -> None:
    """Yükten bulunan ön gerilme: iki koşul ve büyüğü."""
    condition = r.needed[-1]
    load, level = r.loads[condition.index], condition.level
    if inp.has_axial:
        factor = preload_factor(inp)
        out(f"FM1 = {plain(factor)}·Fiş,maks = {plain(factor)}·{_p(r.axial_max.value)} = {_n(r.needed[0].value)} N (değişken yükte "
            f"gevşemeye karşı önerilen en az değer{', contalı bağlantı' if factor != 2.5 else ''})")
    t = "" if level == 1 else "t·"
    slip_formula, slip = f"SK·{'|t|·' if t else ''}Q/(μT·i)", 0.0
    slip_steps = (f"{plain(inp.slip_safety)}·{_t(abs(level))}{_n(load.shear)}/({plain(inp.joint_friction)}·{inp.surfaces})")
    if inp.has_shear:
        slip = inp.slip_safety * abs(level) * load.shear / (inp.joint_friction * inp.surfaces)
    formula, steps = [], []
    if inp.has_axial:
        formula.append(f"(1 − Φe)·{t}Fiş")
        steps.append(f"(1 − {_n(r.phi_e)})·{_t(level)}{_p(load.axial)}")
    if inp.has_shear and inp.min_clamp:
        formula.append(f"max(Fmin; {slip_formula})")
        steps.append(f"max({plain(inp.min_clamp)}; {slip_steps})")
    elif inp.has_shear:
        formula.append(slip_formula)
        steps.append(slip_steps)
    elif inp.min_clamp:
        formula.append("Fmin")
        steps.append(plain(inp.min_clamp))
    name = "FM2" if inp.has_axial else "FM1"
    why = "kaymaması ve istenen sıkma kuvveti" if inp.has_shear and inp.min_clamp else (
        "kaymaması" if inp.has_shear else "istenen sıkma kuvveti" if inp.min_clamp else "parçaların ayrılmaması")
    where = _which(inp, condition)[2:-1]
    _formula(out, name, " + ".join(formula), f"{' + '.join(steps)} = {_n(condition.value)} N ({why} için{where and f'; {where}'})")
    if inp.has_axial:
        out(f"FM = {'Fo + ' if r.settling_loss else ''}max(FM1; FM2) = {f'{_n(r.settling_loss)} + ' if r.settling_loss else ''}"
            f"max({_n(r.needed[0].value)}; {_n(condition.value)}) = {_n(r.mounting)} N")
    else:
        out(f"FM = FM1 = {_n(r.mounting)} N" if not r.settling_loss else f"FM = Fo + FM1 = {_n(r.settling_loss)} + {_n(condition.value)} = "
            f"{_n(r.mounting)} N")


def _print_preload(inp: JointInput, r: JointResult, out: Out) -> None:
    kind, value = inp.preload.kind, plain(inp.preload.value)
    out("Kuvvetler bir cıvatadadır; FM sıkmadan hemen sonraki (montajdaki) ön gerilmedir.")
    if inp.settling is not None:
        _print_settling(inp, r, out)
    if kind == AUTO:
        _print_auto(inp, r, out)
    elif kind == FORCE:
        out(f"FM = {value} N ({GIVEN})")
    elif kind == TORQUE:
        in_thread, under_head = r.torque_factor
        out(f"FM = Ms/[d2/2·tan(β + ρ') + μbaş·DK/2] = {value}/({_sig(in_thread)} + {_sig(under_head)}) = {_n(r.mounting)} N "
            "(açılar ve momentler sonraki bölümde)")
    elif kind == LOAD_MULTIPLE:
        out(f"FM = {value}·Fiş,maks = {value}·{_n(r.axial_max.value)} = {_n(r.mounting)} N")
    else:
        out(f"FM = {value}·σAk·Amin = {value}·{plain(r.yield_strength)}·{_sig(r.area)} = {_n(r.mounting)} N")
    if r.settling_loss:
        out(f"Fön = FM − Fo = {_n(r.mounting)} − {_n(r.settling_loss)} = {_n(r.preload)} N (oturmadan sonra kalan)")
    else:
        out(f"Fön = FM = {_n(r.preload)} N (oturma kaybı yok)")


# ------------------------------------------------------------------ momentler

def _print_torque(inp: JointInput, r: JointResult, out: Out) -> None:
    t, fm = r.thread, _n(r.mounting)
    d2, beta, rho, dk = plain(t.d2), _deg(r.lead_angle), _deg(r.friction_angle), plain(round(r.friction_diameter, 6))
    out(f"β = atan[P/(π·d2)] = atan[{plain(t.pitch)}/(π·{d2})] = {beta}, dişin eğimi")
    out(f"ρ' = atan(μdiş/cos(30°)) = atan({plain(inp.thread_friction)}/cos(30°)) = {rho}, dişteki sürtünme açısı")
    out(f"DK = 1,4·d = 1,4·{plain(t.d)} = {dk} mm (baş altı sürtünme çapı)" if inp.bearing_friction_diameter is None else
        f"DK = {dk} mm ({GIVEN}, baş altı sürtünme çapı)")
    out(f"Mdiş = FM·d2/2·tan(β + ρ') = {fm}·{d2}/2·tan({beta} + {rho}) = {_sig(r.thread_torque)} N·mm")
    head = r.tightening_torque - r.thread_torque
    out(f"Mbaş = FM·μbaş·DK/2 = {fm}·{plain(inp.head_friction)}·{dk}/2 = {_sig(head)} N·mm")
    out(f"Ms = Mdiş + Mbaş = {_sig(r.thread_torque)} + {_sig(head)} = {_sig(r.tightening_torque)} N·mm = "
        f"{_sig(r.tightening_torque / 1e3)} N·m (sıkma momenti)")
    _formula(out, "Mç", "FM·[d2/2·tan(ρ' − β) + μbaş·DK/2]",
             f"{fm}·[{d2}/2·tan({rho} − {beta}) + {plain(inp.head_friction)}·{dk}/2] = {_sig(r.loosening_torque)} N·mm = "
             f"{_sig(r.loosening_torque / 1e3)} N·m (çözme momenti)")


# ------------------------------------------------------------------ işletmede kuvvetler

def _print_working(inp: JointInput, r: JointResult, out: Out, table: TableWriter) -> None:
    fm, fv, phi = _n(r.mounting), _n(r.preload), _n(r.phi_e)
    if inp.has_axial:
        peak = r.maximum
        load, t = _p(r.loads[peak.index].axial), "" if peak.level == 1 else "t·"
        axial = f"{_t(peak.level)}{load}"
        _formula(out, "Fmaks", f"max(0; FM + Φe·{t}Fiş; {t}Fiş)", f"max(0; {fm} + {phi}·{axial}; {axial}) = {_n(peak.value)} N"
                 f"{_which(inp, peak)}")
        out(f"  Cıvatadaki en büyük kuvvet{', oturmadan önceki ön gerilmeyle' if r.settling_loss else ''}; son terim parçalar "
            "ayrılınca geçerlidir.")
        peak = r.clamp
        load, t = _p(r.loads[peak.index].axial), "" if peak.level == 1 else "t·"
        _formula(out, "Fkal", f"Fön − (1 − Φe)·{t}Fiş", f"{fv} − (1 − {phi})·{_t(peak.level)}{load} = {_n(peak.value)} N"
                 f"{_which(inp, peak)}")
        out("  Parçaları bir arada tutan en küçük kuvvet (kalan ön gerilme)." if peak.value > 0 else
            "  Eksi ya da sıfır: bu yükte parçalar ayrılır.")
        if r.slip_safety is not None:
            _print_slip(inp, r, out)
    else:
        out(f"Eksenel yük yok; cıvatanın kuvveti değişmez: Fmaks = FM = {fm} N, Fkal = Fön = {fv} N")
        _print_slip(inp, r, out)
    if r.group is not None:
        out("Cıvata cıvata (Fiş ve Q en büyük yükte, Fkal ve SK en elverişsiz yükte):" if inp.load_ratio != 1 else "Cıvata cıvata:")
        table(out, bolt_rows(inp, r), 0)


def bolt_rows(inp: JointInput, r: JointResult) -> list[Sequence[str]]:
    """Grubun cıvataları tek tek; ilk satır başlıklar."""
    columns = ("Cıvata", "x' [mm]", "y' [mm]", *(("Fiş [N]",) if inp.has_axial else ()), *(("Q [N]",) if inp.has_shear else ()),
               "Fkal [N]", *(("SK",) if inp.has_shear else ()))
    worst = hardest(inp, r.loads)
    rows = [[str(i + 1), fmt(b.x), fmt(b.y), *([fmt(b.axial, 1)] if inp.has_axial else []),
             *([fmt(b.shear, 1)] if inp.has_shear else []), fmt(clamp, 1),
             *(["–" if slip is None else fmt(slip, 3)] if inp.has_shear else []),
             "← en çok zorlanan" if i == worst else ""]
            for i, (b, clamp, slip) in enumerate(zip(r.loads, r.clamps, r.slips))]
    return [(*columns, ""), *rows]


def _print_slip(inp: JointInput, r: JointResult, out: Out) -> None:
    peak = r.slip_safety
    if peak is None:
        return
    load = r.loads[peak.index]
    clamp = r.preload - (1 - r.phi_e) * peak.level * load.axial
    level, shear = abs(peak.level), _n(load.shear)
    top = f"{plain(inp.joint_friction)}·{inp.surfaces}·{f'max(0; {_n(clamp)})' if clamp < 0 else _n(clamp)}"
    _formula(out, "SK", f"μT·i·{'max(0; Fkal)' if inp.has_axial or clamp < 0 else 'Fkal'}/{'Q' if level == 1 else '(|t|·Q)'}",
             f"{top}/{shear if level == 1 else f'({plain(level)}·{shear})'} = {_n(peak.value)} (kaymaya karşı en küçük emniyet"
             f"{', ' + where if (where := _which(inp, peak)[2:-1]) else ''})")


# ------------------------------------------------------------------ gerilmeler

def _print_stresses(inp: JointInput, r: JointResult, out: Out) -> None:
    fm, area, dt = _n(r.mounting), _sig(r.area), plain(r.area_diameter)
    tau, sigma_m, sigma = _sig(r.shear_stress), _sig(r.mounting_stress), _sig(r.stress)
    out(f"σM = FM/Amin = {fm}/{area} = {sigma_m} MPa (montajda çekme)")
    out(f"τ = Mdiş/(π/16·dT³) = {_sig(r.thread_torque)}/(π/16·{dt}³) = {tau} MPa (dişteki moment)")
    out(f"σv,M = √(σM² + 3·τ²) = √({sigma_m}² + 3·{tau}²) = {_sig(r.mounting_equivalent)} MPa (montajda eşdeğer)")
    if inp.has_axial:
        out(f"σ = max(FM; Fmaks)/Amin = max({fm}; {_n(r.maximum.value)})/{area} = {sigma} MPa (işletmede çekme)")
        out(f"σv = √(σ² + 3·τ²) = √({sigma}² + 3·{tau}²) = {_sig(r.equivalent)} MPa (işletmede eşdeğer)")
    symbol = "σv" if inp.has_axial else "σv,M"
    out(f"SA = σAk/{symbol} = {plain(r.yield_strength)}/{_sig(r.equivalent)} = {_sig(r.yield_safety)} (akmaya karşı emniyet)")
    if inp.has_axial and inp.load_ratio != 1:
        _print_amplitude(inp, r, out)
    t, tapped = r.thread, inp.tapped is not None
    engaged = "derinlik" if tapped else "m"
    top, value = ("max(FM; Fmaks)", f"max({fm}; {_n(r.maximum.value)})") if inp.has_axial else ("FM", fm)
    _formula(out, "p", f"{top}/[({engaged}/P)·π·d2·H1]",
             f"{value}/[({plain(r.engaged)}/{plain(t.pitch)})·π·{plain(t.d2)}·{plain(t.h1)}] = {_sig(r.thread_pressure)} MPa "
             "(dişteki yüzey basıncı)")


def _print_amplitude(inp: JointInput, r: JointResult, out: Out) -> None:
    if r.amplitude is None:
        out("Cıvatanın kuvveti yükle değişmiyor (Φe = 0); yorulma denetlenmez.")
        return
    if r.settling_loss:
        out("Genlik oturmadan sonraki ön gerilmeyle (Fön) bulunur:")
    load, fv, phi, forces = r.loads[r.amplitude.index].axial, _n(r.preload), _n(r.phi_e), []
    for name, level, where in (("B1", 1.0, "en büyük yükte"), ("B2", inp.load_ratio, "en küçük yükte")):
        axial = f"{_t(level)}{_p(load)}"
        t = "" if level == 1 else "R·"
        forces.append(significant(bolt_force(r.preload, level * load, r.phi_e), 8))
        out(f"{name} = max(0; Fön + Φe·{t}Fiş; {t}Fiş) = max(0; {fv} + {phi}·{axial}; {axial}) = {forces[-1]} N ({where})")
    if bolt_force(r.preload, load, r.phi_e) < bolt_force(r.preload, inp.load_ratio * load, r.phi_e):
        forces.reverse()
    where = f" (genlik, {r.amplitude.index + 1}. cıvata)" if r.group is not None else " (genlik)"
    out(f"σg = |B1 − B2|/(2·Amin) = ({forces[0]} − {forces[1]})/(2·{_sig(r.area)}) = {_sig(r.amplitude.value)} MPa{where}")
    limit = GIVEN if inp.fatigue_limit is not None else f"{FROM_TABLE}: {size_text(r.thread.name)}, kalite {r.grade}"
    out(f"σA = {plain(r.fatigue_limit)} MPa ({limit})")
    out(f"SD = σA/σg = {plain(r.fatigue_limit)}/{_sig(r.amplitude.value)} = {_sig(r.fatigue_safety)} (yorulmaya karşı emniyet)")


# ------------------------------------------------------------------ kontroller ve özet

def check_lines(inp: JointInput, r: JointResult) -> list[str]:
    """Kararı veren koşullar."""
    lines = [_check("akma", "SA", r.yield_safety, inp.yield_safety, "", "istenen ", at_least=True)]
    if r.fatigue_safety is not None:
        lines.append(_check("yorulma", "SD", r.fatigue_safety, inp.fatigue_safety, "", "istenen ", at_least=True))
    if inp.has_axial or inp.min_clamp or r.settling_loss:
        if inp.min_clamp and r.clamp.value > 0:
            lines.append(_check("kalan ön gerilme", "Fkal", r.clamp.value, inp.min_clamp, "N", "Fmin = ", at_least=True))
        else:
            ok = r.clamp.value > TOL * abs(r.preload)
            lines.append(f"kalan ön gerilme: Fkal = {fmt(r.clamp.value, 3)} {'> 0' if ok else '≤ 0'} N → "
                         f"{'uygun' if ok else 'SAĞLANMIYOR'}")
    if r.slip_safety is not None:
        lines.append(_check("kayma", "SK", r.slip_safety.value, inp.slip_safety, "", "istenen ", at_least=True))
    lines.append(_check("diş basıncı", "p", r.thread_pressure, inp.thread_pressure, "MPa"))
    if r.engagement_factor is not None:
        factor = plain(r.engagement_factor)
        lines.append(_check("vidalama derinliği", "derinlik", inp.tapped.depth, r.engagement_factor * r.thread.d, "mm",
                            f"{factor}·d = ", at_least=True))
    elif inp.tapped is not None and inp.tapped.material is not None:
        lines.append(f"vidalama derinliği: {inp.tapped.material} ve kalite {r.grade} için P = {plain(r.thread.pitch)} mm hatvede "
                     "tabloda yok, denetlenmez")
    if inp.bolt.length is not None:
        needed = "lk + derinlik = " if inp.tapped is not None else "lk + m = "
        lines.append(_check("cıvata boyu", "l", inp.bolt.length, r.stiffness.needed_length, "mm", needed, at_least=True))
    return lines


def bolt_text(r: JointResult) -> str:
    """'8 × M10, kalite 8.8, l = 60 mm'"""
    length = r.stiffness.bolt_length
    return f"{r.count} × {size_text(r.thread.name)}, kalite {r.grade}" + ("" if length is None else f", l = {_n(length)} mm")


def tightening_text(r: JointResult) -> str:
    """'Ms = 38,4 N·m, FM = 18,4 kN'"""
    return f"Ms = {short_number(r.tightening_torque / 1e3)} N·m, FM = {short_number(r.mounting / 1e3)} kN"


def summary_text(r: JointResult) -> str:
    return f"{bolt_text(r)}; {tightening_text(r)}"


def summary_rows(inp: JointInput, r: JointResult) -> list[list[str]]:
    """PDF ve arayüzdeki özet tablosu: (büyüklük, değer); kuvvetler bir cıvatada."""
    rows = [["Sıkma momenti Ms", f"{_sig(r.tightening_torque / 1e3)} N·m"], ["Çözme momenti Mç", f"{_sig(r.loosening_torque / 1e3)} N·m"],
            ["Montajda ön gerilme FM", f"{_sig(r.mounting / 1e3)} kN"]]
    if r.settling_loss:
        rows.append(["Oturmadan sonra kalan ön gerilme Fön", f"{_sig(r.preload / 1e3)} kN"])
    if inp.has_axial:
        rows += [["Cıvatadaki en büyük kuvvet Fmaks", f"{_sig(r.maximum.value / 1e3)} kN"],
                 ["Kalan ön gerilme Fkal", f"{_sig(r.clamp.value / 1e3)} kN"]]
    return rows


def _print_summary(inp: JointInput, r: JointResult, out: Out) -> None:
    out(summary_text(r))
    values = [f"SA = {fmt(r.yield_safety)}"]
    if r.fatigue_safety is not None:
        values.append(f"SD = {fmt(r.fatigue_safety)}")
    if r.slip_safety is not None:
        values.append(f"SK = {fmt(r.slip_safety.value)}")
    if inp.has_axial:
        values.append(f"Fkal = {short_number(r.clamp.value / 1e3)} kN")
    values.append(f"Mç = {short_number(r.loosening_torque / 1e3)} N·m")
    out("; ".join(values))
    print_notices(r.notices, out)


# ------------------------------------------------------------------ rapor

def assumption_lines(inp: JointInput) -> tuple[str, ...]:
    return (LINEAR, *((GROUP_ASSUMPTION,) if inp.group is not None else ()), *((SHEAR_ASSUMPTION,) if inp.has_shear else ()),
            *ASSUMPTIONS)


def calculation_sections(design: JointDesign, table: TableWriter = _table) -> list[Section]:
    """Seçimden kontrollere kadar bölümler; olmayan yükün bölümü yazılmaz. table: tabloları yazan işlev."""
    inp, r = design.inp, design.result
    loaded = inp.has_axial or inp.has_shear
    sections: list[Section] = [("Seçim", lambda out: _print_selection(design, out, table))] if design.candidates else []
    if loaded:
        sections.append(("Cıvata başına yük", lambda out: _print_loads(inp, *joint_loads(inp), out, table)))
    if r is None:
        return sections
    sections.append(("Cıvata ve diş", lambda out: _print_thread(inp, r, out)))
    if inp.grip is not None or inp.has_axial:
        sections.append(("Rijitlikler", lambda out: _print_stiffness(inp, r, out)))
    sections += [("Ön gerilme", lambda out: _print_preload(inp, r, out)),
                 ("Sıkma ve çözme momenti", lambda out: _print_torque(inp, r, out))]
    if loaded:
        sections.append(("İşletmede kuvvetler", lambda out: _print_working(inp, r, out, table)))
    return [*sections, ("Gerilmeler", lambda out: _print_stresses(inp, r, out)),
            ("Kontroller", lambda out: [out(line) for line in check_lines(inp, r)])]


def print_bolt_report(design: JointDesign, out: Out = print) -> None:
    inp, r = design.inp, design.result
    out("=" * 64)
    out("CIVATA BAĞLANTISI HESABI")
    out("=" * 64)
    _print_inputs(inp, out)
    summary = [("Özet", lambda out: _print_summary(inp, r, out))] if r is not None else []
    print_sections([*calculation_sections(design), *summary], out)
    if r is not None:
        out("")
        out("Varsayımlar:")
        for line in assumption_lines(inp):
            out(f"  • {line}")
        if r.failures:
            out("")
            out("Sağlanmayan koşullar:")
            for text in r.failures:
                out(f"  • {text}")
    out("")
    out(f"SONUÇ: {design.status}")
