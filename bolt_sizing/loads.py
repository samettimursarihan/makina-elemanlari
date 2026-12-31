"""Cıvata başına yük: eş yüklü cıvatalar ya da ağırlık merkezinden doğrusal dağılan grup."""

from __future__ import annotations

import math
from fractions import Fraction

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


def _exact(value: float) -> Fraction:
    return Fraction(repr(value))


def _floats(*values: Fraction) -> tuple[float, ...]:
    return tuple(map(float, values))


def group_loads(group: GroupInput) -> tuple[tuple[BoltLoad, ...], GroupResult]:
    # Farklar ve momentler girilen ondalık değerlerle tam hesaplanır: 0,3/3 − 0,1 gibi bir farktan artık kalmaz.
    exact = [(_exact(x), _exact(y)) for x, y in group.positions]
    count, (fx, fy, fz), (px, py, pz) = len(exact), map(_exact, group.force), map(_exact, group.point)
    xs, ys = sum(x for x, _ in exact) / count, sum(y for _, y in exact) / count
    exact, rx, ry = [(x - xs, y - ys) for x, y in exact], px - xs, py - ys
    moment = _floats(ry * fz - pz * fy, pz * fx - rx * fz, rx * fy - ry * fx)
    sums = _floats(sum(x * x for x, _ in exact), sum(y * y for _, y in exact), sum(x * y for x, y in exact))
    places, center, arms = [_floats(*place) for place in exact], _floats(xs, ys), _floats(rx, ry)
    scale = float((abs(px) + abs(xs) + abs(py) + abs(ys)) * abs(fz) + abs(pz) * (abs(fx) + abs(fy)))
    slope, direction = _slope(places, sums, moment, scale)
    fx, fy, fz = group.force
    polar = sums[0] + sums[1]
    loads = []
    for x, y in places:
        shear_x, shear_y = fx / count - moment[2] * y / polar, fy / count + moment[2] * x / polar
        loads.append(BoltLoad(fz / count + slope[0] * x + slope[1] * y, shear_x, shear_y, math.hypot(shear_x, shear_y), x, y))
    return tuple(loads), GroupResult(center, arms, moment, sums, slope, direction)


def _slope(places: list[tuple[float, float]], sums: tuple[float, float, float], moment: tuple[float, float, float],
           scale: float) -> tuple[tuple[float, float], tuple[float, float] | None]:
    """((a, b), cıvatalar bir doğru üzerindeyse doğrunun yönü). scale: momentin yanında önemsiz kaldığı büyüklük."""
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
