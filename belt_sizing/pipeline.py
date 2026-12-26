"""Çizim ve PDF akışı (komut satırı ve arayüz bunu kullanır)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from shaft_sizing.pipeline import check_reportlab, plotting

from .models import BeltDesign, FlatInput, VInput

if TYPE_CHECKING:
    from .cad_model import BeltModelResult

FILES = ("duzen", "kasnaklar", "yiv", "dis", "gerilme", "secim", "hiz")      # üç kayış türünün bütün çizimleri


def _plots(design: BeltDesign) -> list[tuple[str, str, Callable[[Path], Path]]]:
    """Bu tasarımın çizimleri: (başlık, dosya adının sonu, çizen işlev)."""
    from . import chart_plotting as charts
    from . import plotting as drawings
    inp, r = design.inp, design.result

    def drawing(plot: Callable) -> Callable[[Path], Path]:
        return lambda path: plot(inp, r, path)
    selection = ("Seçim diyagramı", "secim", lambda path: charts.plot_selection(design, path))
    if r is None:
        return [selection]
    common = [("Kayış düzeni", "duzen", drawing(drawings.plot_layout)), ("Kasnak kesitleri", "kasnaklar", drawing(drawings.plot_sections))]
    if isinstance(inp, FlatInput):
        return [*common, ("Kayış boyunca gerilme", "gerilme", drawing(charts.plot_stress)), ("Güç ve hız", "hiz", drawing(charts.plot_speed))]
    detail = ("Yiv ayrıntısı", "yiv", drawing(drawings.plot_groove)) if isinstance(inp, VInput) else \
        ("Diş boşluğu", "dis", drawing(drawings.plot_tooth_space))
    return [*common, detail, selection]


def create_plots(design: BeltDesign, out_dir: str | Path, stem: str) -> list[tuple[str, Path]]:
    """PNG'leri yazar; (başlık, dosya) listesi döndürür. Seçim yoksa yalnız seçim diyagramı çizilir."""
    out = Path(out_dir)
    with plotting():
        plots = _plots(design)
        for name in set(FILES) - {name for _, name, _ in plots}:
            (out / f"{stem}_{name}.png").unlink(missing_ok=True)       # önceki çalıştırmanın çizimleri yeni sonuç sanılmasın
        return [(title, plot(out / f"{stem}_{name}.png")) for title, name, plot in plots]


def write_pdf(design: BeltDesign, images: list[tuple[str, Path]], path: str | Path,
              model: BeltModelResult | None = None) -> Path:
    check_reportlab()
    from .pdf_report import create_belt_pdf
    return create_belt_pdf(design, tuple(images), path, model)
