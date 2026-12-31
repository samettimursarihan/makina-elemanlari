"""Cıvatanın ve sıkılan parçaların rijitliği (eşdeğer silindir) ve oturma kaybı."""

from __future__ import annotations

import math

from shaft_sizing.verdict import TOL

from .models import BoltBody, GripInput, JointInput, Stiffness
from .tables import Thread, settling_parts, standard_length, thread_length


def hole_diameter(grip: GripInput, thread: Thread) -> float:
    """dh"""
    return thread.hole if grip.hole is None else grip.hole


def bearing_diameter(grip: GripInput, thread: Thread) -> float:
    """dw"""
    return thread.head if grip.bearing_diameter is None else grip.bearing_diameter


def equivalent_area(outer: float, head: float, hole: float, length: float) -> float:
    """AD, parçaların eşdeğer silindirinin alanı [mm²]."""
    if outer < head:
        return math.pi / 4 * (outer ** 2 - hole ** 2)
    outer = min(outer, head + length)
    return (math.pi / 4 * (head ** 2 - hole ** 2)
            + math.pi / 8 * head * (outer - head) * ((math.cbrt(length * head / outer ** 2) + 1) ** 2 - 1))


def segment_diameters(body: BoltBody, thread: Thread) -> list[float]:
    """Şaft parçalarının rijitlikte kullanılan çapları; dişli kısımda ölçünün d3'ü."""
    return [thread.d3 if d is None else d for d, _ in body.segments or ()]


def _bolt(inp: JointInput, thread: Thread, grip_length: float) -> dict:
    """Stiffness'ın cıvataya ait alanları."""
    body = inp.bolt
    if body.segments is not None:
        lengths = (length for _, length in body.segments)
        return dict(bolt=1 / sum(length / (body.modulus * math.pi / 4 * d ** 2)
                                 for d, length in zip(segment_diameters(body, thread), lengths)))
    needed = grip_length + (thread.nut if inp.tapped is None else inp.tapped.depth)
    length = body.length
    if length is None:
        length = standard_length(needed + (2 * thread.pitch if inp.tapped is None else 0))
    threaded = thread_length(thread.d, length)
    shank = max(0.0, length - threaded)
    full = shank > grip_length * (1 + TOL)
    if full:
        shank = 0.0
    compliance = (shank / thread.d ** 2 + (grip_length - shank) / thread.d3 ** 2) / (body.modulus * math.pi / 4)
    return dict(bolt_length=length, needed_length=needed, thread_length=threaded, shank=shank, full_thread=full,
                bolt=1 / compliance)


def joint_stiffness(inp: JointInput, thread: Thread) -> Stiffness:
    """Çağırmadan önce deliğin parçaya sığdığı denetlenmiş olmalıdır (hole_fits)."""
    grip = inp.grip
    if grip is None:
        return Stiffness(phi=0.0 if inp.stiffness_ratio is None else 1 / (1 + inp.stiffness_ratio))
    length = grip.length
    bolt = _bolt(inp, thread, length)
    outer = area = None
    if grip.stiffness is not None:
        parts = grip.stiffness
    else:
        area = grip.area
        if area is None:
            head = bearing_diameter(grip, thread)
            outer = head + length if grip.outer_diameter is None else grip.outer_diameter
            area = equivalent_area(outer, head, hole_diameter(grip, thread), length)
        compliance = sum(layer.thickness / (layer.modulus * area) for layer in grip.layers)
        if grip.gasket is not None:
            compliance += grip.gasket.thickness / (grip.gasket.modulus * grip.gasket.area)
        parts = 1 / compliance
    return Stiffness(phi=bolt["bolt"] / (bolt["bolt"] + parts), grip_length=length, outer_diameter=outer, area=area, parts=parts,
                     **bolt)


def hole_fits(grip: GripInput | None, thread: Thread) -> bool:
    """Parçanın dış çapı delikten büyük mü?"""
    return grip is None or grip.outer_diameter is None or grip.outer_diameter > hole_diameter(grip, thread) * (1 + TOL)


def settling_counts(inp: JointInput) -> tuple[int, int]:
    """(k: baş ve somun altındaki yüzey sayısı, j: parçalar arasındaki yüzey sayısı)"""
    return (2, inp.grip.parts - 1) if inp.tapped is None else (1, inp.grip.parts)


def settling(inp: JointInput, stiffness: Stiffness) -> tuple[float, float]:
    """(δo [µm], Fo)"""
    if inp.settling is None:
        return 0.0, 0.0
    loss = inp.settling.loss
    if loss is None:
        thread, head, between = settling_parts(inp.settling.roughness, inp.has_shear)
        heads, faces = settling_counts(inp)
        loss = thread + heads * head + faces * between
    return loss, loss / 1e3 / (1 / stiffness.bolt + 1 / stiffness.parts)
