"""Cıvata testlerinin ortak tasarımları: örnek dosyalar, 2. aşamanın hesap dalları ve çizimi zorlayan tasarımlar."""
import math
from functools import cache

import yaml

from bolt_sizing import design_joint, load_bolt_input, parse_bolt_input
from tests.test_civata_beklenen import CASES, EXAMPLES, EXPECTED_EXAMPLES

EXAMPLE_NAMES = tuple(EXPECTED_EXAMPLES)


def circle(count, radius):
    return [[round(radius * math.cos(2 * math.pi * k / count), 2), round(radius * math.sin(2 * math.pi * k / count), 2)]
            for k in range(count)]


EXTRA = {
    "M48, lk 15": "size: M48, grade: 8.8, axial_n: 100000, grip: {layers: [15]}",
    "M3, lk 40": "size: M3, grade: 8.8, axial_n: 300, grip: {layers: [40]}",
    "10 parça": "size: M12, grade: 8.8, axial_n: 8000, load_ratio: 0, grip: {layers: [3, 4, 5, 2, 6, 3, 8, 2, 4, 3], "
                "outer_diameter_mm: 40}",
    "10 ince parça": "size: M30, grade: 8.8, axial_n: 8000, load_ratio: 0, grip: {layers: [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]}",
    "10 parça ve conta, gövde": "size: M8, grade: 8.8, axial_n: 900, grip: {layers: [1, 1, 1, 1, 1, 1, 1, 1, 1, 30], gasket: "
                                "{thickness_mm: 0.5, modulus_mpa: 1000, area_mm2: 300}}, tapped: {depth_mm: 1, material: GG25}",
    "dar parça": "size: M12, grade: 8.8, axial_n: 900, grip: {layers: [20, 25.123], outer_diameter_mm: 14}",
    "geniş parça": "size: M10, grade: 8.8, axial_n: 900, grip: {layers: [20], outer_diameter_mm: 120}",
    "kısa cıvata": "size: M10, grade: 8.8, axial_n: 900, grip: {layers: [20, 20]}, bolt: {length_mm: 30}",
    "boyu tutmayan şaft": "size: M12, grade: 8.8, axial_n: 900, grip: {layers: [40]}, bolt: {segments_mm: [[9, 10], [d3, 12]]}",
    "uzun şaft, gövde": "size: M12, grade: 8.8, axial_n: 900, grip: {layers: [40]}, tapped: {depth_mm: 18}, "
                        "bolt: {segments_mm: [[9, 30], [12, 5], [d3, 25]]}",
    "lk/d 15": "size: M20, grade: 8.8, axial_n: 900, grip: {layers: [100, 200]}",
    "n = 0": "size: M12, grade: 8.8, axial_n: 9000, load_ratio: 0, load_plane_factor: 0, grip: {layers: [30]}",
    "n = 0,3": "size: M12, grade: 8.8, axial_n: 9000, load_ratio: -0.5, load_plane_factor: 0.3, grip: {layers: [30]}",
    "sert parça": "size: M12, grade: 8.8, axial_n: 9000, load_ratio: 0, stiffness_ratio: 200",
    "yumuşak parça": "size: M12, grade: 8.8, axial_n: 9000, load_ratio: 0, stiffness_ratio: 0.01",
    "ön gerilme kalmıyor": "size: M12, grade: 8.8, axial_n: 900, grip: {layers: [30]}, settling: {um: 40}, preload: {force_n: 5000}",
    "küçük ön gerilme": "size: M12, grade: 8.8, axial_n: 20000, load_ratio: -0.6, grip: {layers: [30]}, settling: {um: 5}, "
                        "preload: {force_n: 5000}",
    "bastıran grup": "size: M12, grade: 8.8, group: {positions_mm: [[0, 0], [80, 0], [40, 60]], force_n: [500, 0, -9000], "
                     "point_mm: [40, 20, 0]}, load_ratio: -1, stiffness_ratio: 3, preload: {force_n: 9000}",
    "60 cıvata": f"size: M12, grade: 8.8, preload: {{torque_nm: 80}}, stiffness_ratio: 5, group: {{positions_mm: {circle(60, 300)}, "
                 "force_n: [2000, -30000, 5000], point_mm: [350, 0, 200]}",
    "20 cıvata": f"size: M12, grade: 8.8, preload: {{torque_nm: 80}}, stiffness_ratio: 5, group: {{positions_mm: "
                 f"{[[60 * (k % 5), 60 * (k // 5)] for k in range(20)]}, force_n: [2000, -30000, 5000], point_mm: [350, 0, 200]}}",
    "200 cıvata": f"size: M12, grade: 8.8, preload: {{torque_nm: 80}}, stiffness_ratio: 5, group: {{positions_mm: "
                  f"{[[60 * (k % 20), 60 * (k // 20)] for k in range(200)]}, force_n: [2000, -30000, 5000], point_mm: [350, 0, 200]}}",
    "uzak nokta": "size: M12, grade: 8.8, preload: {torque_nm: 80}, stiffness_ratio: 5, group: {positions_mm: [[0, 0], [100, 0], "
                  "[0, 100], [100, 100]], force_n: [300, -1000, 200], point_mm: [2000, 300, 0]}",
    "uzak nokta, aşağıda": "size: M12, grade: 8.8, preload: {torque_nm: 80}, stiffness_ratio: 5, group: {positions_mm: [[0, 0], "
                           "[100, 0]], force_n: [0, -1000, 0], point_mm: [50, -4000, 0]}",
    "iki yakın çift": "size: M6, grade: 8.8, preload: {torque_nm: 8}, stiffness_ratio: 5, group: {positions_mm: [[0, 0], [12, 0], "
                      "[400, 0], [412, 12]], force_n: [-900, 100, 2000], point_mm: [0, 0, 30]}",
    "küçük grup, küçük kuvvet": "size: M3, grade: 8.8, preload: {torque_nm: 1}, stiffness_ratio: 5, group: {positions_mm: [[0, 0], "
                                "[0.5, 0], [0, 0.5]], force_n: [0.01, 0.02, 0.03], point_mm: [0, 0, 0]}",
    "bütün sınırlar": "size: M12, grade: 8.8, axial_n: 9000, shear_n: 3000, load_ratio: 0, min_clamp_n: 1000, grip: {layers: [30]}, "
                      "tapped: {depth_mm: 9, material: GG25}, bolt: {length_mm: 40}, thread_pressure_mpa: 150",
    "yük yok": "size: M12, grade: 8.8, preload: {torque_nm: 60}, grip: {layers: [20, 20]}",
}
NAMES = (*EXAMPLE_NAMES, *CASES, *EXTRA)


@cache
def joint_input(name):
    if name in EXAMPLE_NAMES:
        return load_bolt_input(EXAMPLES / f"{name}.yaml")
    return parse_bolt_input({"bolted_joint": yaml.safe_load("{" + (EXTRA[name] if name in EXTRA else CASES[name][0]) + "}")})


@cache
def joint_design(name):
    return design_joint(joint_input(name))
