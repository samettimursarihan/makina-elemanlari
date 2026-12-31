"""Ders kitabı ve sınav sorularıyla doğrulama.

Beklenen değerler kaynaklardaki sonuçlardır; bağıl tolerans %1. Kuvvet N, moment N·m, uzunluk mm.
Karşılaştırma mutlak değerlerle yapılır. Soruda kaplinin yeri yoksa mil ucunda bir nokta seçilmiş,
kaplin kütlesi 0 alınmıştır. Soruda olmayan ama programın istediği girdiler sonucu etkilemez.

README'deki tabloyu yazdırmak için: python -m tests.test_ders_sorulari
"""
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from belt_sizing.design import design_belt
from belt_sizing.input_loader import parse_belt_input
from belt_sizing.models import FlatResult
from bolt_sizing import design_joint, parse_bolt_input
from bolt_sizing.models import JointResult
from gear_sizing.design import design_pair
from gear_sizing.input_loader import parse_gear_input
from gear_sizing.models import GearPairResult
from shaft_sizing.bearings import (
    BearingLoad,
    actual_life_hours,
    equivalent_load,
    life_million_revs,
    required_dynamic_load,
    select_bearing,
)
from shaft_sizing.calculations import analyze_loads, analyze_shaft, torque_at
from shaft_sizing.fatigue import mean_equivalent_stress, pre_diameter
from shaft_sizing.input_loader import parse_input
from shaft_sizing.models import BearingSpec, PointForce, PointTorque, PressFitInput, ShaftStep, SplineInput
from shaft_sizing.pipeline import Analysis
from shaft_sizing.press_fit import (
    ROOM_TEMPERATURE,
    ShaftMaterial,
    compliance,
    hub_equivalent_stress,
    mounting_temperature,
    select_press_fit,
)
from shaft_sizing.spline import select_spline
from shaft_sizing.stiffness import build_beam, natural_frequencies, solve_deflection, twist_segments

REL = 0.01
README = Path(__file__).resolve().parent.parent / "README.md"

GEDIKTAS = "Gediktaş"
ELEMANLAR = "İTÜ Makina Elemanları I"
TITRESIM = "İTÜ Mekanik Titreşimler"
MUKAVEMET = "Mukavemet 2"
SOURCES = (GEDIKTAS, ELEMANLAR, TITRESIM, MUKAVEMET)
METHODS = SHAFT, GEAR, BELT, BOLT = ("mil", "dişli", "kayış", "cıvata")      # sorunun çözüldüğü hesap

Value = tuple[str, float, float]      # (büyüklük, hesaplanan, beklenen)


@dataclass(frozen=True)
class Question:
    source: str
    number: str
    solve: Callable[[], list[Value]]
    method: str = SHAFT


QUESTIONS: list[Question] = []


def question(source: str, number: str, method: str = SHAFT):
    def register(solve):
        QUESTIONS.append(Question(source, number, solve, method))
        return solve
    return register


# ------------------------------------------------------------------ tam girdiyle (α = 20°)

def analyze(power_kw, speed_rpm, bearings, gear_x, pitch_diameter, coupling_x,
            shaft=None, section_x=None, stiffness=None, life_hours=None) -> Analysis:
    """shaft: düz mil (başlangıç, bitiş, çap) [mm]."""
    data = {
        "power_kw": power_kw, "speed_rpm": speed_rpm,
        "bearings": {"a_mm": bearings[0], "b_mm": bearings[1]},
        "gear": {"x_mm": gear_x, "pitch_diameter_mm": pitch_diameter, "pressure_angle_deg": 20},
        "coupling": {"x_mm": coupling_x},
        "material": {"yield_strength_mpa": 295}, "safety_factor": 2,
    }
    if shaft is not None:
        start, end, diameter = shaft
        data["fatigue"] = {
            "material": {"fatigue_strength_mpa": 240, "bending_yield_mpa": 410, "tensile_strength_mpa": 500,
                         "shear_allowable_mpa": 26},
            "surface": "ince talaş",
            "steps": [{"start_mm": start, "end_mm": end, "diameter_mm": diameter}],
            "sections": [{"name": "Kesit", "x_mm": gear_x if section_x is None else section_x, "notch": "yok",
                          "beta_k": 1}],
        }
    if stiffness is not None:
        # Kaynaklar basit kiriş formülünü kullanır.
        data["stiffness"] = {"coupling_mass_kg": 0, "shear_deformation": False, **stiffness}
    if life_hours is not None:
        data["bearings_design"] = {"life_hours": life_hours}
    return Analysis(parse_input(data)).run()


@question(GEDIKTAS, "4.1")
def gediktas_4_1():
    r = analyze(15, 500, (0, 150), 75, 90, coupling_x=150).res
    return [("tork", r.torque, 286.5), ("Ft", r.tangential_force, 6370), ("Fr", r.radial_force, 2320),
            ("yatak tepkileri", r.reaction_a.resultant, 3390), ("yatak tepkileri", r.reaction_b.resultant, 3390),
            ("moment", r.max_moment, 254.25)]


@question(GEDIKTAS, "4.2")
def gediktas_4_2():
    a = analyze(22.5, 40, (0, 750), 910, 270, coupling_x=-100, shaft=(-100, 910, 100), section_x=750)
    r, at_b = a.res, a.fres.sections[0].governing
    return [("tork", r.torque, 5371.5), ("Ft", r.tangential_force, 39790), ("Fr", r.radial_force, 14480),
            ("moment", at_b.moment, 6775), ("eğilme gerilmesi", at_b.stress.sigma_bending / 1e6, 69.0),
            ("kayma gerilmesi", at_b.stress.sigma_mean / math.sqrt(3) / 1e6, 27.4)]


@question(GEDIKTAS, "6.3.3")
def gediktas_6_3_3():
    r = analyze(10, 500, (0, 100), 150, 100, coupling_x=0).res
    force = math.hypot(r.tangential_force, r.radial_force)
    ra, rb = r.reaction_a.resultant, r.reaction_b.resultant
    ratio = actual_life_hours(30000, ra, 500) / actual_life_hours(30000, rb, 500)      # aynı rulman, aynı devir
    return [("yatak tepkileri", ra / force, 0.5), ("yatak tepkileri", rb / force, 1.5), ("ömür oranı", ratio, 27)]


@question(GEDIKTAS, "9.6")
def gediktas_9_6():
    r = analyze(13.26, 500, (0, 300), 400, 76, coupling_x=0).res
    return [("tork", r.torque, 253.2), ("Ft", r.tangential_force, 6664), ("Fr", r.radial_force, 2425),
            ("yatak tepkileri", r.reaction_a.resultant, 2363), ("yatak tepkileri", r.reaction_b.resultant, 9453)]


@question(ELEMANLAR, "final 14.01.2005, soru 6")
def elemanlar_2005_final_6():
    a = analyze(9, 52, (0, 600), 350, 156.3, coupling_x=700, shaft=(-20, 700, 40), life_hours=10000)
    b = a.sres.bearings[1]
    return [("yatak tepkileri", b.force, 13125), ("gerekli C", b.c_required, 41319)]


@question(ELEMANLAR, "2. yıliçi 19.12.2005, soru 5")
def elemanlar_2005_yilici_5():
    r = analyze(0.1, 600, (0, 200), 100, 100, coupling_x=0, shaft=(0, 200, 8), stiffness={"gear_mass_kg": 65}).stiff
    assert r.critical[0].in_zone and r.status == "YETERSİZ"
    return [("rijitlik", r.hand_stiffness / 1e3, 253.3), ("birinci kritik devir", r.critical[0].speed, 596)]


@question(TITRESIM, "1. vize, soru 9")
def titresim_1_9():
    """Pervane mili: ankastre uç, 1 mm aralıklı iki yatakla kurulur."""
    r = analyze(10, 1000, (-1, 0), 1400, 300, coupling_x=-1, shaft=(-1, 1400, 200),
                stiffness={"gear_mass_kg": 250, "e_gpa": 210.9, "density_kg_m3": 7850}).stiff
    return [("birinci kritik devir", r.critical[0].speed, 2232)]


@question(TITRESIM, "2. vize 09.12.2013, soru 1")
def titresim_2013_1():
    r = analyze(1, 824.6, (0, 1150), 575, 100, coupling_x=0, shaft=(0, 1150, 26.02),
                stiffness={"gear_mass_kg": 20, "e_gpa": 210, "density_kg_m3": 1}).stiff
    assert r.critical[0].in_zone and r.status == "YETERSİZ"
    return [("birinci kritik devir", r.critical[0].speed, 824.6)]


# ------------------------------------------------------------------ genel yük listesi: analyze_loads

def beam_loads(bearing_b, forces, torque=None):
    """A yatağı x = 0'da. forces: (x, düşey, yatay) [mm, N]; torque: (T, x1, x2)."""
    loads = [PointForce(x / 1e3, -vertical, -horizontal, "") for x, vertical, horizontal in forces]
    torques = []
    if torque is not None:
        t, x1, x2 = torque
        torques = [PointTorque(x1 / 1e3, t, ""), PointTorque(x2 / 1e3, -t, "")]
    ra, rb, dist, _, d_min = analyze_loads(loads, torques, 0.0, bearing_b / 1e3, yield_strength=100e6, safety_factor=1)

    def moment(x):
        return math.hypot(np.interp(x / 1e3, dist.x, dist.moment_y), np.interp(x / 1e3, dist.x, dist.moment_z))
    return ra, rb, moment, float(dist.moment_resultant.max()), d_min


@question(GEDIKTAS, "4.3")
def gediktas_4_3():
    ra, rb, moment, *_ = beam_loads(750, [(250, 1200, 7600), (950, -8640, 3200)], (1080, 250, 950))
    return [("yatak tepkileri", ra.ry, 3104), ("yatak tepkileri", ra.rz, 4213),
            ("yatak tepkileri", rb.ry, 10544), ("yatak tepkileri", rb.rz, 6587),
            ("moment", moment(250), 1308), ("moment", moment(750), 1843)]


@question(GEDIKTAS, "4.5")
def gediktas_4_5():
    ra, rb, moment, *_ = beam_loads(2550, [(750, 2560, 0), (1950, 0, 6140)], (767.4, 750, 1950))
    return [("yatak tepkileri", ra.ry, 1807), ("yatak tepkileri", ra.rz, 1445),
            ("yatak tepkileri", rb.ry, 753), ("yatak tepkileri", rb.rz, 4695),
            ("moment", moment(750), 1735), ("moment", moment(1950), 2853)]


@question(GEDIKTAS, "4.6")
def gediktas_4_6():
    ra, rb, _, m_max, d_min = beam_loads(900, [(100, 52560, 26670), (800, 7140, 0)])
    return [("yatak tepkileri", ra.ry, 47510), ("yatak tepkileri", ra.rz, 23710),
            ("yatak tepkileri", rb.ry, 12190), ("yatak tepkileri", rb.rz, 2960),
            ("moment", m_max, 5310), ("çap", d_min * 1e3, 81.5)]


@question(GEDIKTAS, "9.4")
def gediktas_9_4():
    ra, rb, moment, *_ = beam_loads(400, [(90, 2160, 0), (305, 4790, 0)], (215.86, 90, 305))
    return [("yatak tepkileri", ra.resultant, 2812), ("yatak tepkileri", rb.resultant, 4138),
            ("moment", moment(280), 376.8), ("moment", moment(305), 393.1)]


@question(GEDIKTAS, "9.14")
def gediktas_9_14():
    ra, rb, *_ = beam_loads(200, [(70, 2647, 7273), (300, 3000, 0)])
    return [("yatak tepkileri", ra.ry, 221), ("yatak tepkileri", ra.rz, 4727),
            ("yatak tepkileri", rb.ry, 5426), ("yatak tepkileri", rb.rz, 2546)]


# ------------------------------------------------------------------ iki elemanlı girdiyle

RPM = 1000      # tork verilmiş; devir yalnız gücü bulmak için


def gear(x, d, tan_alpha, mesh=0, tan_beta=0.0, hand="left"):
    """tan_alpha: normal kesitte tan(α_n); sorudaki tan(α_n)/cos(β) oranı cos(β) ile çarpılmış olarak."""
    beta = math.atan(tan_beta)
    item = {"type": "gear", "x_mm": x, "pitch_diameter_mm": d, "mesh_angle_deg": mesh,
            "pressure_angle_deg": math.degrees(math.atan(tan_alpha * math.cos(beta)))}
    return item | ({"helix_angle_deg": math.degrees(beta), "hand": hand} if tan_beta else {})


def pulley(x, d, k, pull):
    return {"type": "pulley", "x_mm": x, "diameter_mm": d, "force_factor": k, "pull_angle_deg": pull}


def shaft(torque, bearings, elements, power_input=1, extra_loads=()):
    """(A tepkisi, B tepkisi, moment(x, taraf) → (düşey, yatay, bileşke))"""
    res = analyze_shaft(parse_input({
        "power_kw": torque * 2 * math.pi * RPM / 60 / 1e3, "speed_rpm": RPM, "power_input": power_input,
        "bearings": {"a_mm": bearings[0], "b_mm": bearings[1]}, "elements": elements, "extra_loads": list(extra_loads),
        "material": {"yield_strength_mpa": 295}, "safety_factor": 2,
    }))
    assert res.torque == pytest.approx(torque)
    d = res.distributions

    def moment(x, side=1):
        i = next(i for i, s in enumerate(d.side) if s == side and abs(d.x[i] * 1e3 - x) < 1e-6)
        return d.moment_y[i], d.moment_z[i], d.moment_resultant[i]
    return res.reaction_a, res.reaction_b, moment


def reactions(ra, rb, a, b):
    """Tepkilerin (düşey, yatay) bileşenleri."""
    return [("yatak tepkileri", value, expected)
            for value, expected in zip((ra.ry, ra.rz, rb.ry, rb.rz), (*a, *b))]


@question(GEDIKTAS, "4.3")
def gediktas_4_3_elemanlarla():
    ra, rb, moment = shaft(1080, (0, 750), [pulley(250, 600, 760 / 360, 270), gear(950, 250, 320 / 864, mesh=90)],
                           extra_loads=[{"x_mm": 250, "fy_n": -1200}])
    return [*reactions(ra, rb, (3104, 4213.3), (10544, 6586.7)),
            ("moment", moment(250)[2], 1308.3), ("moment", moment(750)[2], 1842.7)]


@question(GEDIKTAS, "4.4")
def gediktas_4_4():
    ra, rb, moment = shaft(67, (250, 2500), [pulley(0, 300, 1, 180), pulley(2000, 400, 2, 180)])
    return [("yatak tepkileri", ra.resultant, 646), ("yatak tepkileri", rb.resultant, 471),
            ("moment", moment(250)[2], 111.8), ("moment", moment(2000)[2], 235.5)]


@question(GEDIKTAS, "4.5")
def gediktas_4_5_elemanlarla():
    ra, rb, moment = shaft(767.4, (0, 2550), [pulley(750, 1200, 2, 180), pulley(1950, 500, 2, 90)])
    return [*reactions(ra, rb, (1807, 1445), (753, 4695)),
            ("moment", moment(750)[2], 1735.2), ("moment", moment(1950)[2], 2852.9)]


@question(GEDIKTAS, "4.11")
def gediktas_4_11():
    ra, rb, moment = shaft(285, (0, 750), [pulley(100, 300, 200 / 190, 270), gear(600, 300, 65 / 190, tan_beta=40 / 190)],
                           power_input=2)
    return [*reactions(ra, rb, (50, 1353), (600, 1253)), ("moment", moment(100)[1], 135.3),
            ("moment", moment(600)[1], 187.95), ("moment", moment(600, -1)[0], 30), ("moment", moment(600)[0], 90)]


@question(GEDIKTAS, "4.12")
def gediktas_4_12():
    ra, rb, moment = shaft(340.3, (200, 400), [pulley(0, 400, 1980 * 0.4 / (2 * 340.3), 180),
                                               gear(580, 166, 138 / 410, tan_beta=55 / 410)])
    return [*reactions(ra, rb, (2946, 3690), (414, 7790)),
            ("moment", moment(200)[2], 396.0), ("moment", moment(400)[2], 765.3)]


@question(GEDIKTAS, "6.3.19")
def gediktas_6_3_19():
    ra, rb, _ = shaft(420, (140, 320), [pulley(0, 210, 1.5, 90), gear(260, 210, 0.3, mesh=180, tan_beta=0.2)])
    return [("yatak tepkileri", ra.resultant, 12030), ("yatak tepkileri", rb.resultant, 2027),
            ("gerekli C", required_dynamic_load(ra.resultant, life_million_revs(250, 9000)), 61800)]


@question(GEDIKTAS, "6.3.6")
def gediktas_6_3_6():
    p = equivalent_load(BearingLoad(1, 2975, 850), 13, 22800).p
    return [("eşdeğer yük", p, 3196), ("ömür", actual_life_hours(32000, p, 1500), 11094)]


# ------------------------------------------------------------------ basit mesnetli kiriş: build_beam

def centre_mass(diameter, length, e_gpa, density, mass):
    """Kütle ortada. (rijitlik [N/m], ω1 [rad/s]); ölçüler mm."""
    d, length = diameter / 1e3, length / 1e3
    middle = length / 2
    beam = build_beam((ShaftStep(0, length, d),), (0, length), [middle], e_gpa * 1e9, density, [(middle, mass)])
    y, _ = solve_deflection(beam, [(middle, 1.0)])
    return 1 / y[beam.node(middle)], natural_frequencies(beam)[0]


@question(TITRESIM, "1. vize, soru 3")
def titresim_1_3():
    stiffness, omega = centre_mass(15.08, 2000, 207, 13430, 8)
    return [("rijitlik", stiffness, 3155), ("doğal frekans", omega, 17.48)]


@question(TITRESIM, "1. vize, soru 8")
def titresim_1_8():
    stiffness, omega = centre_mass(248.4, 3000, 210.9, 1733, 1024.6)
    return [("rijitlik", stiffness, 7.0e7), ("doğal frekans", omega, 247)]


# ------------------------------------------------------------------ temel fonksiyonlar

@question(ELEMANLAR, "final 12.08.2011, soru 5")
def elemanlar_2011_final_5():
    return [("gerekli C", required_dynamic_load(6900, life_million_revs(750, 10000)), 52875)]


@question(ELEMANLAR, "final 07.08.2009, soru 5")
def elemanlar_2009_final_5():
    return [("ömür", actual_life_hours(40500, 4490, 1000), 12231)]


ROLLERS_70 = tuple(BearingSpec(name, 0.070, outer / 1e3, width / 1e3, c * 1e3, c0 * 1e3, kind="roller")
                   for name, outer, width, c, c0 in (
                       ("NU 1014", 110, 20, 56.1, 36.5), ("NU 214", 125, 24, 79.2, 51), ("NU 2214", 125, 31, 117, 81.5),
                       ("NU 314", 150, 35, 151, 95), ("NU 2314", 150, 51, 212, 146), ("NU 414", 180, 42, 229, 150)))


def roller_6_3_20():
    return select_bearing("A", 0.0, 7230, (ShaftStep(-0.05, 0.05, 0.070),), ROLLERS_70, 3000, 35000)


@question(GEDIKTAS, "6.3.20")
def gediktas_6_3_20():
    return [("gerekli C", roller_6_3_20().c_required, 99840)]


def test_gediktas_6_3_20_selects_the_same_bearing():
    b = roller_6_3_20()
    assert (b.selected.name, b.status) == ("NU 2214", "UYGUN")


@question(GEDIKTAS, "4.9")
def gediktas_4_9():
    return [("çap", pre_diameter(45233.7, 25e6) * 1e3, 209.6)]


@question(MUKAVEMET, "kademeli mil")
def mukavemet_kademeli():
    steps = (ShaftStep(0, 1, 0.200), ShaftStep(1, 2, 0.150))
    return [("dönme açısı", sum(s.angle for s in twist_segments(steps, 0, 2, 2823, 80e9)), 0.935e-3)]


@question(MUKAVEMET, "dört torklu mil")
def mukavemet_dort_tork():
    torques = [PointTorque(float(x), t, "") for x, t in enumerate((6600, -4575, -1125, -900))]
    values = []
    for x, diameter, torque, shear in ((0.5, 75, 6600, 79.7), (1.5, 50, 2025, 82.5), (2.5, 40, 900, 71.6)):
        t = torque_at(x, 0, torques)
        tau = mean_equivalent_stress(t, diameter / 1e3) / math.sqrt(3)
        values += [("tork", t, torque), ("kayma gerilmesi", tau / 1e6, shear)]
    return values


# ------------------------------------------------------------------ sıkı geçme

def press_fit(d, hub_outer, b, friction, k, torque, roughness_loss=0.0):
    """Düz milde sıkı geçme; ölçüler mm, pürüz kaybı µm. Çelik göbek."""
    rz = roughness_loss / 0.8 * 1e-6
    spec = PressFitInput("Geçme", 1, b / 1e3, hub_outer / 1e3, friction, k, hub_yield=335e6, rz_shaft=rz, rz_hub=0.0)
    return select_press_fit(spec, 0.0, torque, 0.0, (ShaftStep(-0.5, 0.5, d / 1e3),), ShaftMaterial(335e6))


def fit_pressure(z, d, hub_outer, e_hub=210, nu_hub=0.3):
    """z [µm] sıkılıktaki yüzey basıncı [MPa]; mil çelik."""
    return z * 1e-6 / (d / 1e3 * compliance(d / hub_outer, e_hub * 1e9, nu_hub, 210e9)) / 1e6


def heating(u, d, expansion):
    """u [µm] sıkılık için göbeğin sıcaklığı [°C]; ortam 20 °C."""
    return mounting_temperature(u * 1e-6, d / 1e3, expansion * 1e-6)


@question(GEDIKTAS, "3.5.1")
def gediktas_3_5_1():
    p = press_fit(40, 80, 50, 0.12, 1.4, 275)      # göbek dış çapı bu kuvveti etkilemez
    return [("presleme kuvveti", p.p_required * math.pi * 0.040 * 0.050 * 0.12, 19250)]


@question(GEDIKTAS, "3.5.2")
def gediktas_3_5_2():
    return [("yüzey basıncı", fit_pressure(18, 100, 160), 11.52)]


@question(GEDIKTAS, "3.5.3")
def gediktas_3_5_3():
    p = fit_pressure(38, 50, 110, e_hub=100, nu_hub=0.25)
    slip_torque = 0.1 * p * 1e6 * math.pi * 0.050 * 0.075 * 0.050 / 2
    return [("yüzey basıncı", p, 36.3), ("kayma momenti", slip_torque, 1069),
            ("ısıtma sıcaklığı", heating(65, 50, 10) - ROOM_TEMPERATURE, 230)]


@question(GEDIKTAS, "3.5.4")
def gediktas_3_5_4():
    p = press_fit(45, 80, 65, 0.1, 1.6, 300)
    return [("gerekli basınç", p.p_required / 1e6, 23.2), ("gerekli sıkılık", p.z_required * 1e6, 14.5),
            ("ısıtma sıcaklığı", heating(50, 45, 12) - ROOM_TEMPERATURE, 176)]


@question(GEDIKTAS, "3.5.10")
def gediktas_3_5_10():
    return [("yüzey basıncı", fit_pressure(369, 400, 600), 53.8)]


@question(ELEMANLAR, "çözümlü soru, kren tekeri")
def elemanlar_kren_tekeri():
    p = press_fit(60, 200, 90, 0.15, 3, 540, roughness_loss=20)
    allowed = 370 / 1.3 / hub_equivalent_stress(1.0, 60 / 200)
    return [("gerekli basınç", p.p_required / 1e6, 21.22), ("gerekli sıkılık", p.z_required * 1e6, 13.3),
            ("gerekli sıkılık", p.u_required * 1e6, 33.3), ("göbeğin kaldırdığı basınç", allowed, 149.73),
            ("ısıtma sıcaklığı", heating(85, 60, 11), 240)]


@question(ELEMANLAR, "çözümlü soru, küçük dişli")
def elemanlar_kucuk_disli():
    torque = analyze(15, 1200, (0, 100), 50, 150, coupling_x=100).res.torque
    p = press_fit(75, 125, 60, 0.13, 2, torque, roughness_loss=10)
    return [("tork", torque, 119.37), ("gerekli basınç", p.p_required / 1e6, 3.464),
            ("gerekli sıkılık", p.z_required * 1e6, 3.87), ("gerekli sıkılık", p.u_required * 1e6, 13.87)]


# ------------------------------------------------------------------ kamalı mil

@question(GEDIKTAS, "3.7.2.10")
def gediktas_3_7_2_10():
    spec = SplineInput("Kamalı mil", 1, hub_width=0.055, p_allow=60e6)       # içten merkezleme: yükü kamaların 3/4'ü taşır
    s = select_spline(spec, 0.0, 292.2, (ShaftStep(-0.5, 0.5, 0.042),))
    assert s.profile.name == "8×36×42"
    return [("yan yüzey basıncı", s.pressure / 1e6, 15)]       # kaynak iki haneye yuvarlamış


# ------------------------------------------------------------------ dişli çifti

def gear_pair(torque, module, teeth, helix=0.0) -> GearPairResult:
    """Genişlik, kalite ve malzeme sorulan değerleri etkilemez."""
    return design_pair(parse_gear_input({"gear_pair": {
        "torque_nm": torque, "speed_rpm": 1000, "module_mm": module, "teeth": list(teeth), "helix_angle_deg": helix,
        "width_mm": 30, "quality": 7, "materials": ["16MnCr5", "16MnCr5"], "application_factor": 1}})).result


@question(GEDIKTAS, "9.4", GEAR)
def gediktas_9_4_disli():
    return [("Ft", gear_pair(215.86, 4, (24, 48)).ft, 4497)]


@question(GEDIKTAS, "9.5", GEAR)
def gediktas_9_5():
    r = gear_pair(20, 3, (18, 36))
    return [("Ft", r.ft, 740.7), ("Fn", r.fn, 788)]


@question(GEDIKTAS, "9.6", GEAR)
def gediktas_9_6_disli():
    r = gear_pair(253.24, 4, (19, 51))
    return [("Ft", r.ft, 6664), ("Fr", r.fr, 2425)]


@question(GEDIKTAS, "9.10", GEAR)
def gediktas_9_10():
    r = gear_pair(97.4, 4, (20, 30), helix=15)
    return [("eksen aralığı", r.center_distance, 103.53), ("Ft", r.ft, 2352), ("Fr", r.fr, 886), ("Fa", r.fa, 630)]


@question(GEDIKTAS, "9.11", GEAR)
def gediktas_9_11():
    r = gear_pair(716.2, 4, (30, 45), helix=20)
    return [("taksimat çapı", r.d[0], 127.70), ("Ft", r.ft, 11220), ("Fr", r.fr, 4345), ("Fa", r.fa, 4084)]


@question(GEDIKTAS, "9.12", GEAR)
def gediktas_9_12():
    r = gear_pair(100, 7.5, (20, 50), helix=20)
    return [(name, value, expected) for name, values, wanted in (
        ("taksimat çapı", r.d, (159.63, 399.07)), ("baş çapı", r.da, (174.63, 414.07)), ("taban çapı", r.df, (140.88, 380.32)))
        for value, expected in zip(values, wanted)]


@question(GEDIKTAS, "9.14", GEAR)
def gediktas_9_14_disli():
    r = gear_pair(640, 4, (44, 60))
    return [("Ft", r.ft, 7273), ("Fr", r.fr, 2647)]


# ------------------------------------------------------------------ düz kayış

BG, BOOK_KW = 0.75, 1.02         # [kW] kitapta 1 BG = 75, 1 kW = 102 daN·m/s
NO_CENTRIFUGAL = 1               # [kg/m³] kitabın santrifüj kuvvetini ihmal ettiği sorularda kayışın yoğunluğu


def wrapped(d1, beta):
    """Küçük kasnağı β [°] saran düzen. Büyük açı gergi kasnağı yerine çapraz sarılışla kurulur."""
    d2, half = 4 * d1, math.cos(math.radians(beta) / 2)
    if beta == 180:
        return {"small_diameter_mm": d1, "large_diameter_mm": d1, "center_distance_mm": 3 * d1}
    crossed = beta > 180
    return {"small_diameter_mm": d1, "large_diameter_mm": d2, "crossed": crossed,
            "center_distance_mm": (d1 + d2) / (-2 * half) if crossed else (d2 - d1) / (2 * half)}


def pulleys(d1, d2, a, crossed=False):
    return {"small_diameter_mm": d1, "large_diameter_mm": d2, "center_distance_mm": a, "crossed": crossed}


def flat_belt(layout, speed_rpm, power_kw=1.0, s=5, b=100, friction=0.3, stress=5.0, bending=50, density=NO_CENTRIFUGAL,
              torque=None) -> FlatResult:
    """Varsayılanı bırakılan değer, sorulan büyüklükleri etkilemez."""
    load = {"power_kw": power_kw} if torque is None else {"torque_nm": torque}
    return design_belt(parse_belt_input({"belt_drive": {
        "type": "flat", **load, "speed_rpm": speed_rpm, "service_factor": 1, **layout, "thickness_mm": s, "width_mm": b,
        "friction": friction,
        "material": {"allowable_stress_mpa": stress, "bending_modulus_mpa": bending, "density_kg_m3": density}}})).result


def wrap(r: FlatResult) -> float:
    return math.degrees(r.wrap[0])


@question(GEDIKTAS, "7.3", BELT)
def gediktas_7_3():
    r = flat_belt(pulleys(160, 960, 1550), 600, 6 * BG, s=4, b=140, friction=0.25, bending=160, stress=10)
    return [("hız", r.speed, 5.03), ("Ft", r.ft, 895), ("sarılma açısı", wrap(r), 150), ("eğilme gerilmesi", r.sigma_bend, 4),
            ("çekme gerilmesi", r.sigma_tight, 3.3), ("toplam gerilme", r.sigma_total, 7.3)]


@question(GEDIKTAS, "7.5", BELT)
def gediktas_7_5():
    r = flat_belt(pulleys(250, 750, 1250), 970, 25 * BOOK_KW, s=8, b=180, friction=0.35, stress=5, bending=70, density=900)
    return [("hız", r.speed, 12.7), ("Ft", r.ft, 2008), ("sarılma açısı", wrap(r), 158)]


@question(GEDIKTAS, "7.6", BELT)
def gediktas_7_6():
    m = math.exp(0.3 * math.pi)                                 # iki kolun toplamı 2500 N verilmiş
    r = flat_belt(wrapped(250, 180), 1000, torque=2500 * (m - 1) / (m + 1) * 0.125, s=5, b=150, friction=0.3, stress=4.5,
                  bending=70, density=950)
    return [("F1", r.tight, 1800), ("F2", r.slack, 700), ("Ft", r.ft, 1100), ("hız", r.speed, 13.1),
            ("mil kuvveti", r.shaft_force, 2500), ("güç", r.power / BG, 19)]


@question(GEDIKTAS, "7.7", BELT)
def gediktas_7_7():
    r = flat_belt(pulleys(200, 300, 750, crossed=True), 750, 5 * BG, s=6, b=60, friction=0.3, stress=4, bending=50)
    return [("hız", r.speed, 7.85), ("Ft", r.ft, 478), ("sarılma açısı", wrap(r), 219), ("F1", r.tight, 700),
            ("F2", r.slack, 222), ("çekme gerilmesi", r.sigma_tight, 1.95), ("toplam gerilme", r.sigma_total, 3.45),
            ("kayış boyu", r.length, 2365), ("eğilme frekansı", r.bend_frequency, 6.64)]


@question(GEDIKTAS, "7.8", BELT)
def gediktas_7_8():
    belt = {"s": 4, "b": 100, "friction": 0.35, "stress": 4, "bending": 80}
    r, tensioned = (flat_belt(layout, 600, **belt) for layout in (pulleys(160, 800, 800), wrapped(160, 220)))
    return [("hız", r.speed, 5.03), ("sarılma açısı", wrap(r), 133), ("iletilebilen güç", r.capacity / BG, 3),
            ("iletilebilen güç", tensioned.capacity / BG, 4)]


@question(GEDIKTAS, "7.14", BELT)
def gediktas_7_14():
    r = flat_belt(wrapped(200, 180), 750, 5 * BG, s=4, b=80, friction=0.3, stress=4.5, bending=70)
    return [("Ft", r.ft, 478), ("hız", r.speed, 7.85), ("F1", r.tight, 784), ("F2", r.slack, 306),
            ("gerekli genişlik", r.required_width, 63.2)]


@question(GEDIKTAS, "7.15", BELT)
def gediktas_7_15():
    r = flat_belt(wrapped(250, 200), 900, 10 * BG, s=5, b=60, friction=0.35, stress=5.5, bending=30, density=1250)
    return [("Ft", r.ft, 637), ("hız", r.speed, 11.8), ("F1", r.tight, 904), ("F2", r.slack, 267),
            ("gerekli genişlik", r.required_width, 38.5)]


@question(GEDIKTAS, "7.17", BELT)
def gediktas_7_17():
    r = flat_belt(pulleys(150, 400, 350), 2000)
    return [("hız", r.speed, 15.7), ("kayış boyu", r.length, 1608)]


@question(GEDIKTAS, "7.18", BELT)
def gediktas_7_18():
    r = flat_belt(pulleys(160, 800, 600), 1000)
    return [("sarılma açısı", wrap(r), 116), ("hız", r.speed, 8.4)]


@question(GEDIKTAS, "7.19", BELT)
def gediktas_7_19():
    r = flat_belt(pulleys(160, 450, 500), 1500)
    return [("sarılma açısı", wrap(r), 146), ("hız", r.speed, 12.56), ("kayış boyu", r.length, 2000)]


@question(GEDIKTAS, "7.20", BELT)
def gediktas_7_20():
    r = flat_belt(pulleys(180, 560, 500), 1000)
    return [("sarılma açısı", wrap(r), 135), ("hız", r.speed, 9.42)]


@question(GEDIKTAS, "7.21", BELT)
def gediktas_7_21():
    belt = {"s": 5, "b": 100, "friction": 0.4, "stress": 5, "bending": 40, "density": 10000 / 9.81}
    capacity = flat_belt(wrapped(200, 195), 1432, **belt).capacity
    r = flat_belt(wrapped(200, 195), 1432, capacity, **belt)    # kayış, iletebildiği güçle yüklü
    return [("hız", r.speed, 15), ("eğilme gerilmesi", r.sigma_bend, 1), ("santrifüj gerilmesi", r.sigma_centrifugal, 0.23),
            ("çekme gerilmesi", r.sigma_tight, 3.77), ("F1", r.tight, 1885), ("F2", r.slack, 483),
            ("iletilebilen güç", r.capacity, 21)]


@question(GEDIKTAS, "7.22", BELT)
def gediktas_7_22():
    r = flat_belt(wrapped(300, 176), 1000, 30, s=2, b=100, friction=0.3, stress=30, bending=2000, density=1100)
    plain = flat_belt(pulleys(300, 500, 1500), 1000)            # gergi kasnağı olmadan
    return [("hız", r.speed, 15.7), ("Ft", r.ft, 1910), ("F1", r.tight, 3175), ("F2", r.slack, 1265),
            ("çekme gerilmesi", r.sigma_tight, 16), ("eğilme gerilmesi", r.sigma_bend, 13.3),
            ("santrifüj gerilmesi", r.sigma_centrifugal, 0.271139), ("toplam gerilme", r.sigma_total, 29.6),
            ("sarılma açısı", wrap(plain), 172)]


# ------------------------------------------------------------------ cıvata bağlantısı

def bolted(size, grade=8.8, **joint) -> JointResult:
    """Kaynakta verilen ölçü ve ön gerilmeyle; verilmeyen sürtünme katsayıları 0,15."""
    return design_joint(parse_bolt_input({"bolted_joint": {"size": size, "grade": grade, **joint}})).result


def ring(outer, inner):
    """Halka alanı, π/4·(D² − d²)."""
    return math.pi / 4 * (outer ** 2 - inner ** 2)


def clamped(layers, segments, **grip):
    """Sıkılan parçalar ve cıvatanın (çap, boy) parçaları."""
    return {"grip": {"layers": layers, **grip}, "bolt": {"segments_mm": segments}}


def cover(pressure, diameter):
    return {"pressure_bar": pressure, "diameter_mm": diameter}


def extra(r: JointResult) -> float:
    """Eksenel yükün cıvataya giden payı, Φe·Fiş."""
    return r.phi_e * r.axial_max.value


@question(ELEMANLAR, "uygulama 4, soru 1", BOLT)
def elemanlar_uygulama_4_1():
    r = bolted("M10", count=3, shear_n=4000, safety={"slip": 2})
    return [("ön gerilme", r.mounting, 17777.8), ("sıkma momenti", r.tightening_torque, 36799)]


@question(ELEMANLAR, "uygulama 4, soru 2", BOLT)
def elemanlar_uygulama_4_2():
    r = bolted("M12", count=6, pressure=cover(64.9, 180), stiffness_ratio=5, friction=0.1, preload={"torque_nm": 40})
    return [("ön gerilme", r.mounting, 22945), ("işletme kuvveti", r.axial_max.value, 27535)]


@question(GEDIKTAS, "3.6.17", BOLT)
def gediktas_3_6_17():
    r = bolted("M10", preload={"force_n": 28100}, bearing_friction_diameter_mm=13.5)
    return [("sıkma momenti", r.tightening_torque, 57110), ("çekme gerilmesi", r.mounting_stress, 484)]


@question(GEDIKTAS, "3.6.19", BOLT)
def gediktas_3_6_19():
    thin, full = (bolted("M12", preload={"force_n": 1000}, **clamped([90], [[d, 60], [9.726, 30]])) for d in (8, 12))
    return [("cıvata rijitliği", thin.stiffness.bolt, 1.32e5), ("cıvata rijitliği", full.stiffness.bolt, 2.25e5)]


@question(GEDIKTAS, "3.6.20", BOLT)
def gediktas_3_6_20():
    r = bolted("M16", preload={"force_n": 1000}, **clamped([100], [[16, 75], [13.402, 25]], area_mm2=ring(32, 18)))
    return [("cıvata rijitliği", r.stiffness.bolt, 3.81e5), ("parça rijitliği", r.stiffness.parts, 11.55e5)]


@question(GEDIKTAS, "3.6.24", BOLT)
def gediktas_3_6_24():
    r = bolted("M16", count=16, pressure=cover(40, 630), preload={"force_n": 81290},
               **clamped([[5, 100000]], [[math.sqrt(4 * 137.3 / math.pi), 500]], area_mm2=ring(750, 630) / 16))
    return [("en büyük cıvata kuvveti", r.maximum.value, 81320), ("en büyük gerilme", r.stress, 593)]


@question(GEDIKTAS, "3.6.26", BOLT)
def gediktas_3_6_26():
    return [("sıkma momenti", bolted("M10", preload={"force_n": 4675}, friction=0.1).tightening_torque, 6816)]


@question(GEDIKTAS, "3.6.27", BOLT)
def gediktas_3_6_27():
    r = bolted("M10", count=8, pressure=cover(20, 150), preload={"force_n": 6412},
               **clamped([[4, 70000]], [[10, 42]], area_mm2=ring(164, 150) / 8))
    return [("en büyük cıvata kuvveti", r.maximum.value, 6630), ("parça rijitliği", r.stiffness.parts, 75.5e5),
            ("sıkma momenti", r.tightening_torque, 13241)]


@question(GEDIKTAS, "3.6.28", BOLT)
def gediktas_3_6_28():
    r = bolted("M8", 12.9, axial_n=5000, load_ratio=0, friction=0.1, bearing_friction_diameter_mm=12, preload={"force_n": 20000},
               **clamped([[30, 85000]], [[6, 30]], area_mm2=ring(17.75, 9)))
    return [("parça rijitliği", r.stiffness.parts, 5.21e5), ("ek cıvata kuvveti", extra(r), 1377),
            ("en büyük gerilme", r.stress, 755.5), ("gerilme genliği", r.amplitude.value, 24.4),
            ("sıkma momenti", r.tightening_torque, 24248)]


@question(GEDIKTAS, "3.6.29", BOLT)
def gediktas_3_6_29():
    r = bolted("M16", count=5, pressure=cover(87.75, 115), load_ratio=0, preload={"load_multiple": 1.5},
               **clamped([[120, 80000]], [[13.4, 120]], area_mm2=ring(40, 16.5)))
    return [("işletme kuvveti", r.axial_max.value, 18230), ("ek cıvata kuvveti", extra(r), 4780),
            ("en büyük gerilme", r.stress, 227.8), ("gerilme genliği", r.amplitude.value, 17)]


@question(GEDIKTAS, "3.6.32", BOLT)
def gediktas_3_6_32():
    r = bolted("M20", axial_n=15000, friction=0.12, preload={"force_n": 22500}, **clamped([80], [[20, 80]], area_mm2=ring(50, 21)))
    return [("en büyük cıvata kuvveti", r.maximum.value, 24940), ("sıkma momenti", r.tightening_torque, 75218)]


@question(GEDIKTAS, "3.6.33", BOLT)
def gediktas_3_6_33():
    r = bolted("M10", 10.9, axial_n=10000, load_ratio=0, preload={"force_n": 18000}, fatigue_limit_mpa=50,
               **clamped([50], [[22 / 3, 35], [11, 15]], area_mm2=285))
    return [("cıvata rijitliği", r.stiffness.bolt, 212706), ("ek cıvata kuvveti", extra(r), 1509),
            ("montajdaki eşdeğer gerilme", r.mounting_equivalent, 592.6), ("gerilme genliği", r.amplitude.value, 17.88),
            ("yorulma emniyeti", r.fatigue_safety, 2.8)]


@question(GEDIKTAS, "3.6.34", BOLT)
def gediktas_3_6_34():
    axial = 35 * ring(160, 120)
    r = bolted("M10", 10.9, count=12, axial_n=axial, preload={"force_n": 26043}, **clamped([65], [[10, 65]], stiffness_n_mm=11.2e5))
    return [("kalan ön gerilme", r.clamp.value, 0.2 * axial / 12)]


@question(GEDIKTAS, "3.6.36", BOLT)
def gediktas_3_6_36():
    outside, inside = (
        bolted("M10", count=8, pressure=cover(30, 200), load_ratio=0, load_plane_factor=n, preload={"force_n": 20000},
               friction=[0.1 * math.cos(math.radians(30)), 0.1],
               **clamped([80], [[10, 70], [8.16, 10]], area_mm2=ring(20, 11))) for n in (1, 0.25))
    return [("sıkma momenti", outside.tightening_torque, 27810), ("çözme momenti", outside.loosening_torque, 18242),
            ("kalan ön gerilme", outside.clamp.value, 11191), ("gerilme genliği", outside.amplitude.value, 28.4),
            ("montajdaki eşdeğer gerilme", outside.mounting_equivalent, 443.2),
            ("kalan ön gerilme", inside.clamp.value, 8963), ("gerilme genliği", inside.amplitude.value, 7.1)]


# ------------------------------------------------------------------ testler ve README tablosu

@pytest.mark.parametrize("q", QUESTIONS, ids=lambda q: q.solve.__name__)
def test_question(q):
    for name, computed, expected in q.solve():
        assert abs(computed) == pytest.approx(expected, rel=REL), f"{name}, beklenen {expected}"


def readme_lines() -> list[str]:
    """README "Doğrulama" bölümündeki özet ve tablo satırları."""
    def order(q: Question):
        numbers = [int(n) for n in re.findall(r"\d+", q.number)] if q.source == GEDIKTAS else []
        return METHODS.index(q.method), SOURCES.index(q.source), numbers

    def percent(values: list[Value]) -> str:
        return f"{max(abs(abs(c) / e - 1) for _, c, e in values) * 100:.2f}".replace(".", ",")

    solved: dict[tuple[str, str, str], list[list[Value]]] = {}
    for q in sorted(QUESTIONS, key=order):
        solved.setdefault((q.method, q.source, q.number), []).append(q.solve())
    count = sum(len(ways[0]) for ways in solved.values())      # aynı hesapta iki yolla çözülen soru bir kez sayılır
    questions = {(source, number) for _, source, number in solved}      # iki hesapta kullanılan soru da bir sorudur
    everything = [v for ways in solved.values() for values in ways for v in values]
    lines = [f"{len(questions)} soruda {count} değer; en büyük fark %{percent(everything)}"]
    for (method, source, number), ways in solved.items():
        values = [v for way in ways for v in way]
        names = ", ".join(dict.fromkeys(name for name, *_ in values))
        lines.append(f"| {method} | {source} | {number} | {names} | {percent(values)} |")
    return lines


def test_readme_is_current():
    """README'deki farklar elle yazılmaz; hesaplanan değerlerle aynı olmalı."""
    text = README.read_text(encoding="utf-8")
    assert [line for line in readme_lines() if line not in text] == []


if __name__ == "__main__":
    print("\n".join(readme_lines()))
