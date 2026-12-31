"""Cıvata başına yük: eş yüklü cıvatalar ya da ağırlık merkezinden doğrusal dağılan grup."""

from __future__ import annotations

import math

from shaft_sizing.input_loader import DesignError
from shaft_sizing.report import fmt
from shaft_sizing.verdict import TOL

from .models import BoltLoad, GroupInput, GroupResult, JointInput


def joint_loads(inp: JointInput) -> tuple[tuple[BoltLoad, ...], GroupResult | None]:
    """En büyük yükte cıvata cıvata kuvvetler; grup yoksa bütün cıvatalar için tek öğe."""
    if inp.group is not None:
        return group_loads(inp.group)
    shear = (inp.shear or 0.0) / inp.count
    return (BoltLoad((inp.axial or 0.0) / inp.count, shear, 0.0, shear),), None


def group_loads(group: GroupInput) -> tuple[tuple[BoltLoad, ...], GroupResult]:
    count, (fx, fy, fz), (px, py, pz) = len(group.positions), group.force, group.point
    center = (math.fsum(x for x, _ in group.positions) / count, math.fsum(y for _, y in group.positions) / count)
    places = [(x - center[0], y - center[1]) for x, y in group.positions]
    rx, ry = px - center[0], py - center[1]
    moment = (ry * fz - pz * fy, pz * fx - rx * fz, rx * fy - ry * fx)
    sums = (math.fsum(x * x for x, _ in places), math.fsum(y * y for _, y in places), math.fsum(x * y for x, y in places))
    slope, direction = _slope(places, sums, moment, abs(ry * fz) + abs(pz * fy) + abs(pz * fx) + abs(rx * fz))
    polar = sums[0] + sums[1]
    loads = []
    for x, y in places:
        shear_x, shear_y = fx / count - moment[2] * y / polar, fy / count + moment[2] * x / polar
        loads.append(BoltLoad(fz / count + slope[0] * x + slope[1] * y, shear_x, shear_y, math.hypot(shear_x, shear_y), x, y))
    return tuple(loads), GroupResult(center, (rx, ry), moment, sums, slope, direction)


def _slope(places: list[tuple[float, float]], sums: tuple[float, float, float], moment: tuple[float, float, float],
           scale: float) -> tuple[tuple[float, float], tuple[float, float] | None]:
    """((a, b), cıvatalar bir doğru üzerindeyse doğrunun yönü). scale: momentlerin terimlerinin büyüklüğü."""
    (sxx, syy, sxy), (mx, my, _) = sums, moment
    determinant = sxx * syy - sxy * sxy
    if determinant > TOL * (sxx + syy) ** 2:
        return ((-my * syy - mx * sxy) / determinant, (mx * sxx + my * sxy) / determinant), None
    far = max(places, key=lambda p: math.hypot(*p))              # doğru ağırlık merkezinden geçer
    length = math.hypot(*far)
    ux, uy = far[0] / length, far[1] / length
    about = mx * ux + my * uy                                    # doğru etrafındaki moment
    if abs(about) > TOL * scale:
        raise DesignError(f"Bu dizilim momenti taşıyamaz: bütün cıvatalar bir doğru üzerinde, kuvvet ise bu doğru etrafında "
                          f"{fmt(abs(about) / 1e3)} N·m moment doğuruyor. 'bolted_joint.group.positions_mm' ile doğrunun "
                          "dışına da cıvata koyun ya da kuvvetin etkidiği noktayı değiştirin.")
    slope = (mx * uy - my * ux) / (sxx + syy)
    return (slope * ux, slope * uy), (ux, uy)
