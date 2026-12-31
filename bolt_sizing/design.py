"""Karar: verilen cıvatanın denetimi ya da ölçü ve kalite seçimi; uyarı ve notlar."""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from dataclasses import fields

from shaft_sizing.input_loader import DesignError
from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain
from shaft_sizing.verdict import (
    NOTE,
    STATUS_FAIL,
    STATUS_OK,
    TOL,
    WARNING,
    Notice,
    _above,
    _below,
    _joined,
    compare,
    finite_arithmetic,
)

from .loads import joint_loads
from .models import (
    AUTO,
    FORCE,
    LOAD_MULTIPLE,
    TORQUE,
    YIELD_RATIO,
    BoltLoad,
    Candidate,
    GroupResult,
    JointDesign,
    JointInput,
    JointResult,
    Peak,
    Stiffness,
)
from .stiffness import hole_diameter, hole_fits, joint_stiffness, settling
from .tables import (
    COARSE_SIZES,
    LENGTHS,
    THREADS,
    TRIED_GRADES,
    Thread,
    engagement_factor,
    fatigue_limit,
    yield_strength,
)

HALF_FLANK = math.radians(30)            # metrik dişin yarım tepe açısı
FRICTION_DIAMETER = 1.4                  # DK/d
PRELOAD_FACTOR, GASKET_PRELOAD_FACTOR = 2.5, 3.5
SEGMENT_TOLERANCE = 0.01                 # [mm] boyların toplamında ve d3'e benzeyen şaft çapında

# Hesaplanamayan denemenin nedeni, deneme tablosundaki yazılışıyla
PROBLEMS = {
    "no_fatigue": "yorulma dayanımı tabloda yok",
    "no_room": "delik parçaya sığmıyor",
}


class NotComputable(DesignError):
    """Bu ölçü ve kaliteyle hesap yapılamıyor."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ hesap

def preload_factor(inp: JointInput) -> float:
    """k: önerilen en küçük ön gerilme / eksenel kuvvet."""
    return GASKET_PRELOAD_FACTOR if inp.grip is not None and inp.grip.gasket is not None else PRELOAD_FACTOR


def load_levels(inp: JointInput) -> tuple[float, ...]:
    """t: yükün en büyük ve en küçük değeri, en büyüğün katı olarak."""
    return (1.0,) if inp.load_ratio == 1 else (1.0, inp.load_ratio)


def _peaks(loads: tuple[BoltLoad, ...], levels: tuple[float, ...], value) -> Iterator[Peak[float]]:
    return (Peak(value(load, t), i, t) for i, load in enumerate(loads) for t in levels)


def _highest(peaks: Iterable[Peak[float]]) -> Peak[float]:
    return max(peaks, key=lambda peak: peak.value)


def _lowest(peaks: Iterable[Peak[float]]) -> Peak[float]:
    return min(peaks, key=lambda peak: peak.value)


def bolt_force(preload: float, axial: float, phi_e: float) -> float:
    """B: işletmede cıvatanın kuvveti; axial = t·Fiş. Parçalar ayrılınca yükün tamamı cıvatadadır."""
    return max(0.0, preload + phi_e * axial, axial)


def torque_factors(thread: Thread, thread_friction: float, head_friction: float, friction_diameter: float
                   ) -> tuple[float, float, float, float, float]:
    """(β, ρ', Mdiş/FM, Mbaş/FM, Mç/FM); açılar radyan, momentler mm."""
    lead = math.atan(thread.pitch / (math.pi * thread.d2))
    angle = math.atan(thread_friction / math.cos(HALF_FLANK))
    head = head_friction * friction_diameter / 2
    return lead, angle, thread.d2 / 2 * math.tan(lead + angle), head, thread.d2 / 2 * math.tan(angle - lead) + head


def _needed_preloads(inp: JointInput, loads: tuple[BoltLoad, ...], axial_max: float, phi_e: float) -> tuple[Peak[float], ...]:
    """auto'da gereken ön gerilmeler, oturma payı eklenmeden: (k·Fiş,maks, eksenel yük varsa; sıkma ve kayma koşulu)."""
    def clamp_and_slip(load: BoltLoad, t: float) -> float:
        slip = inp.slip_safety * abs(t) * load.shear / (inp.joint_friction * inp.surfaces)
        return (1 - phi_e) * t * load.axial + max(inp.min_clamp, slip)
    needed = _highest(_peaks(loads, load_levels(inp), clamp_and_slip))
    if not inp.has_axial:
        return (needed,)
    return Peak(preload_factor(inp) * axial_max, 0, 1.0), needed


def _mounting(inp: JointInput, needed: tuple[Peak[float], ...], loads: tuple[BoltLoad, ...], axial_max: float, loss: float,
              factor: float, strength: float) -> float:
    """FM. factor: Ms/FM; strength: σAk·Amin."""
    kind, value = inp.preload.kind, inp.preload.value
    if kind == FORCE:
        return value
    if kind == TORQUE:
        return value / factor
    if kind == YIELD_RATIO:
        return value * strength
    found = value * axial_max if kind == LOAD_MULTIPLE else max(peak.value for peak in needed)
    scale = max(abs(load.axial) + load.shear for load in loads)
    if found <= TOL * scale:
        raise DesignError(f"Ön gerilme yükten bulunamıyor: cıvataları ayıran ya da kaydıran bir yük yok. 'bolted_joint.preload' "
                          f"için {FORCE}, {TORQUE} ya da {YIELD_RATIO} yazın.")
    return found if kind == LOAD_MULTIPLE else found + loss


def _reduced_section(inp: JointInput, thread: Thread) -> tuple[float, float, bool]:
    """(Amin, dT, en küçük kesit şaftta mı). d3 yazılan parça sayılmaz: dişin gerilme kesiti As'dır."""
    thinnest = min((d for d, _ in inp.bolt.segments or () if d is not None), default=math.inf)
    area = math.pi / 4 * thinnest ** 2
    return (area, thinnest, True) if area < thread.area else (thread.area, thread.ds, False)


def equivalent_stress(tension: float, shear: float) -> float:
    return math.sqrt(tension ** 2 + 3 * shear ** 2)


def _slip_safety(inp: JointInput, load: BoltLoad, t: float, preload: float, phi_e: float) -> float:
    clamp = max(0.0, preload - (1 - phi_e) * t * load.axial)
    return inp.joint_friction * inp.surfaces * clamp / (abs(t) * load.shear)


def evaluate(inp: JointInput, size: str, grade: str, loads: tuple[BoltLoad, ...], group: GroupResult | None) -> JointResult:
    """Bir ölçü ve kalitenin bütün hesabı."""
    thread, sigma_y, levels = THREADS[size], yield_strength(grade), load_levels(inp)
    if not hole_fits(inp.grip, thread):
        raise NotComputable("no_room", (
            f"Delik parçaya sığmıyor: DA = {plain(inp.grip.outer_diameter)} mm, {size} için delik dh = "
            f"{plain(hole_diameter(inp.grip, thread))} mm. 'bolted_joint.grip.outer_diameter_mm' değerini büyütün ya da daha küçük "
            "bir cıvata seçin."))
    stiffness = joint_stiffness(inp, thread)
    phi_e = inp.load_plane_factor * stiffness.phi
    micron, loss = settling(inp, stiffness)
    axial_max = _highest(_peaks(loads, levels, lambda load, t: t * load.axial))
    shear_max = _highest(_peaks(loads, levels, lambda load, t: abs(t) * load.shear))

    friction_diameter = inp.bearing_friction_diameter or FRICTION_DIAMETER * thread.d
    lead, angle, in_thread, under_head, loosening = torque_factors(thread, inp.thread_friction, inp.head_friction,
                                                                   friction_diameter)
    area, area_diameter, reduced = _reduced_section(inp, thread)
    needed = _needed_preloads(inp, loads, axial_max.value, phi_e) if inp.preload.kind == AUTO else ()
    mounting = _mounting(inp, needed, loads, axial_max.value, loss, in_thread + under_head, sigma_y * area)
    preload = mounting - loss

    maximum = _highest(_peaks(loads, levels, lambda load, t: bolt_force(mounting, t * load.axial, phi_e)))
    remaining = [_lowest(_peaks((load,), levels, lambda load, t: preload - (1 - phi_e) * t * load.axial)) for load in loads]
    clamp = _lowest(Peak(peak.value, i, peak.level) for i, peak in enumerate(remaining))
    smallest = TOL * max(load.shear for load in loads)
    slips = [_lowest(_peaks((load,), tuple(t for t in levels if t), lambda load, t: _slip_safety(inp, load, t, preload, phi_e)))
             if load.shear > smallest else None for load in loads]
    slip = _lowest(Peak(peak.value, i, peak.level) for i, peak in enumerate(slips) if peak) if any(slips) else None

    highest = max(mounting, maximum.value)
    mounting_stress, stress = mounting / area, highest / area
    shear_stress = mounting * in_thread / (math.pi / 16 * area_diameter ** 3)
    equivalent = equivalent_stress(stress, shear_stress)
    amplitude, sigma_a, fatigue_safety = _fatigue(inp, thread, grade, loads, preload, phi_e, area)
    engaged = thread.nut if inp.tapped is None else inp.tapped.depth
    pressure = highest / (engaged / thread.pitch * math.pi * thread.d2 * thread.h1)
    has_material = inp.tapped is not None and inp.tapped.material is not None
    engagement = engagement_factor(inp.tapped.material, grade, thread) if has_material else None

    failures = _joined(
        _below("akma", "SA", sigma_y / equivalent, inp.yield_safety),
        _below("yorulma", "SD", fatigue_safety, inp.fatigue_safety) if fatigue_safety is not None else None,
        _clamp_failure(clamp.value, inp.min_clamp, preload),
        _below("kayma", "SK", slip.value, inp.slip_safety) if slip is not None else None,
        _above("diş basıncı", "p", pressure, inp.thread_pressure, "MPa") if inp.thread_pressure is not None else None,
        _below("vidalama derinliği", "derinlik", inp.tapped.depth, engagement * thread.d, "mm") if engagement is not None else None,
        _below("cıvata boyu", "l", inp.bolt.length, stiffness.needed_length, "mm") if inp.bolt.length is not None else None)
    return JointResult(
        thread=thread, grade=grade, yield_strength=sigma_y, count=inp.count, loads=loads, group=group, axial_max=axial_max,
        shear_max=shear_max, stiffness=stiffness, phi_e=phi_e, settling=micron, settling_loss=loss, lead_angle=lead,
        friction_angle=angle, friction_diameter=friction_diameter, torque_factor=(in_thread, under_head),
        thread_torque=mounting * in_thread, tightening_torque=mounting * (in_thread + under_head),
        loosening_torque=mounting * loosening, needed=needed, mounting=mounting, preload=preload, maximum=maximum, clamp=clamp,
        clamps=tuple(peak.value for peak in remaining), slips=tuple(peak and peak.value for peak in slips), area=area,
        area_diameter=area_diameter, reduced_shank=reduced, mounting_stress=mounting_stress, shear_stress=shear_stress,
        mounting_equivalent=equivalent_stress(mounting_stress, shear_stress), stress=stress, equivalent=equivalent,
        yield_safety=sigma_y / equivalent, amplitude=amplitude, fatigue_limit=sigma_a, fatigue_safety=fatigue_safety,
        engaged=engaged, thread_pressure=pressure, engagement_factor=engagement, slip_safety=slip, failures=failures,
        notices=tuple(_notices(inp, thread, grade, stiffness, loads, preload, axial_max.value, phi_e, (lead, angle),
                               has_material and engagement is None)),
        status=STATUS_FAIL if failures else STATUS_OK)


def _fatigue(inp: JointInput, thread: Thread, grade: str, loads: tuple[BoltLoad, ...], preload: float, phi_e: float,
             area: float) -> tuple[Peak[float] | None, float | None, float | None]:
    """(σg, σA, SD); cıvatanın kuvveti değişmiyorsa üçü de None."""
    def swing(load: BoltLoad, _: float) -> float:
        first, last = (bolt_force(preload, t * load.axial, phi_e) for t in (1.0, inp.load_ratio))
        return abs(first - last) / 2 / area
    amplitude = _highest(_peaks(loads, (1.0,), swing))
    if amplitude.value <= TOL * abs(preload) / area:
        return None, None, None
    limit = fatigue_limit(grade, thread.d) if inp.fatigue_limit is None else inp.fatigue_limit
    if limit is None:
        raise NotComputable("no_fatigue", (
            f"Yük değişken, {thread.name} ölçüsünün {grade} kalitede yorulma dayanımı ise tabloda yok (tablo: 6.9, 8.8, 10.9 ve "
            "12.9 kalitede M4…M30). 'bolted_joint.fatigue_limit_mpa' ile σA değerini girin."))
    return amplitude, limit, limit / amplitude.value


def _clamp_failure(clamp: float, wanted: float, preload: float) -> str | None:
    if clamp <= TOL * abs(preload):
        return f"kalan ön gerilme: Fkal = {fmt(clamp)} N ≤ 0, parçalar ayrılıyor"
    return _below("kalan ön gerilme", "Fkal", clamp, wanted, "N")


# ------------------------------------------------------------------ uyarı ve notlar

def _notices(inp: JointInput, thread: Thread, grade: str, stiffness: Stiffness, loads: tuple[BoltLoad, ...], preload: float,
             axial_max: float, phi_e: float, angles: tuple[float, float], no_engagement: bool) -> Iterator[Notice]:
    factor = preload_factor(inp)
    if axial_max > 0 and preload < factor * axial_max * (1 - TOL):
        shown = compare(preload / axial_max, factor)
        yield Notice(WARNING, "low_preload", f"Ön gerilme düşük: Fön/Fiş = {shown[0]} < {shown[1]}. Yük değişince bağlantı "
                                             "gevşeyebilir; ön gerilmeyi artırın.")
    lead, angle = angles
    if lead >= angle * (1 - TOL):
        shown = compare(math.degrees(lead), math.degrees(angle))
        yield Notice(WARNING, "not_self_locking", f"Diş otoblokajlı değil: β = {shown[0]}° ≥ ρ' = {shown[1]}°. Cıvata "
                                                  "kendiliğinden çözülebilir; emniyete alın.")
    lowest = min(preload + phi_e * t * load.axial for load in loads for t in load_levels(inp))
    if lowest < -TOL * abs(preload):
        yield Notice(WARNING, "unloaded_bolt", "Bastıran yük bir cıvatanın ön gerilmesini sıfırlıyor: Fön + Φe·t·Fiş = "
                                               f"{fmt(lowest)} N < 0. Ön gerilmeyi artırın.")
    if no_engagement:
        yield Notice(WARNING, "engagement_table", f"{grade} kalite ve P = {plain(thread.pitch)} mm hatve için vidalama derinliği "
                                                  f"tabloda yok ({inp.tapped.material}); derinlik denetlenmedi.")
    if inp.settling is None:
        yield Notice(NOTE, "no_settling", "Oturma girilmedi ('settling'); ön gerilmenin oturma kaybı hesaba katılmadı.")
    if inp.bolt.segments is not None:
        total, length = math.fsum(boy for _, boy in inp.bolt.segments), stiffness.grip_length
        if abs(total - length) > SEGMENT_TOLERANCE * (1 + TOL) + TOL * length:
            shown = compare(total, length)
            yield Notice(NOTE, "segment_sum", f"Şaft parçalarının boyları toplamı {shown[0]} mm, sıkma boyu lk = {shown[1]} mm.")
    _, diameter, reduced = _reduced_section(inp, thread)
    if reduced and abs(diameter - thread.d3) <= SEGMENT_TOLERANCE * (1 + TOL):
        yield Notice(NOTE, "thread_segment", f"Şaftın en ince parçası ({plain(diameter)} mm) dişin d3'ü kadar. Bu parça dişli "
                                             "kısımsa çap yerine d3 yazın; gerilmede As kullanılır.")
    if stiffness.full_thread:
        yield Notice(NOTE, "full_thread", f"l = {plain(round(stiffness.bolt_length, 3))} mm boyda dişsiz kısım lk'dan uzun olurdu; "
                                          "tam dişli cıvata kabul edildi.")
    if stiffness.bolt_length is not None and stiffness.bolt_length not in LENGTHS:
        yield Notice(NOTE, "nonstandard_length", f"l = {plain(round(stiffness.bolt_length, 3))} mm, standart cıvata boyları "
                                                 f"({LENGTHS[0]}…{LENGTHS[-1]} mm) arasında yok.")


# ------------------------------------------------------------------ seçim

def _finite(result: JointResult) -> JointResult:
    """Sonuçta sonsuz ya da belirsiz sayı varsa OverflowError."""
    values = [getattr(result, f.name) for f in fields(result)] + [getattr(result.stiffness, f.name)
                                                                  for f in fields(result.stiffness)]
    for value in values:
        value = value.value if isinstance(value, Peak) else value
        if any(isinstance(v, float) and not math.isfinite(v) for v in (value if isinstance(value, tuple) else (value,))):
            raise OverflowError
    return result


def _attempt(inp: JointInput, size: str, grade: str, loads: tuple[BoltLoad, ...], group: GroupResult | None) -> Candidate:
    """Seçimdeki bir deneme; hesaplanamıyorsa nedeniyle."""
    try:
        result = _finite(evaluate(inp, size, grade, loads, group))
    except NotComputable as problem:
        if problem.code == "no_room" and inp.size is not None:
            raise
        return Candidate(size, grade, problem=problem.code, reason=PROBLEMS[problem.code])
    reasons = dict.fromkeys(failure.partition(":")[0] for failure in result.failures)
    return Candidate(size, grade, result, ok=not reasons, reason=", ".join(reasons))


def _candidates(inp: JointInput, loads: tuple[BoltLoad, ...], group: GroupResult | None) -> Iterator[Candidate]:
    """Her kalitede küçükten büyüğe ilk uygun ölçüye kadar; delik parçaya sığmayınca da durulur, büyüğü hiç sığmaz."""
    for grade in TRIED_GRADES if inp.grade is None else (inp.grade,):
        for size in COARSE_SIZES if inp.size is None else (inp.size,):
            candidate = _attempt(inp, size, grade, loads, group)
            yield candidate
            if candidate.ok or candidate.problem == "no_room":
                break


def design_joint(inp: JointInput) -> JointDesign:
    """Ölçü ve kalite verildiyse denetler, auto olanı seçer; uygun cıvata yoksa result None'dır."""
    with finite_arithmetic():
        loads, group = joint_loads(inp)
        if not all(math.isfinite(v) for load in loads for v in (load.axial, load.shear)):
            raise OverflowError          # hiçbir deneme hesaplanamasa da sonsuz yük rapora ulaşmasın
        if inp.size is not None and inp.grade is not None:
            result = _finite(evaluate(inp, inp.size, inp.grade, loads, group))
            return JointDesign(inp, (), result, result.status)
        candidates = tuple(_candidates(inp, loads, group))
        result = next((candidate.result for candidate in candidates if candidate.ok), None)
    return JointDesign(inp, candidates, result, STATUS_FAIL if result is None else result.status)
