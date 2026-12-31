"""Çizim ve PDF akışı (komut satırı ve arayüz bunu kullanır)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from shaft_sizing.pipeline import check_reportlab, plotting

from .loads import joint_loads
from .models import JointDesign

FILES = ("grup", "kesit", "ucgen", "emniyet")


def _plots(design: JointDesign) -> list[tuple[str, str, Callable[[Path], Path]]]:
    """Bu tasarımın çizimleri: (başlık, dosya adının sonu, çizen işlev)."""
    from . import chart_plotting as charts
    from . import plotting as drawings
    inp, r = design.inp, design.result

    def drawing(plot: Callable) -> Callable[[Path], Path]:
        return lambda path: plot(inp, r, path)
    plots = []
    if inp.group is not None:
        plots.append(("Cıvata grubu", "grup", lambda path: drawings.plot_group(inp, joint_loads(inp)[0], path)))
    if r is None:
        return plots
    if inp.grip is not None:
        plots.append(("Bağlantı kesiti", "kesit", drawing(drawings.plot_section)))
    if r.axial_max.value > 0:
        plots.append(("Ön gerilme üçgeni", "ucgen", drawing(charts.plot_triangle)))
    return [*plots, ("Emniyetler", "emniyet", drawing(charts.plot_safeties))]


def create_plots(design: JointDesign, out_dir: str | Path, stem: str) -> list[tuple[str, Path]]:
    """PNG'leri yazar; (başlık, dosya) listesi döndürür. Seçim yoksa yalnız grubun çizimi vardır."""
    out = Path(out_dir)
    with plotting():
        plots = _plots(design)
        for name in set(FILES) - {name for _, name, _ in plots}:
            (out / f"{stem}_{name}.png").unlink(missing_ok=True)       # önceki çalıştırmanın çizimleri yeni sonuç sanılmasın
        return [(title, plot(out / f"{stem}_{name}.png")) for title, name, plot in plots]


def write_pdf(design: JointDesign, images: list[tuple[str, Path]], path: str | Path) -> Path:
    check_reportlab()
    from .pdf_report import create_bolt_pdf
    return create_bolt_pdf(design, tuple(images), path)
