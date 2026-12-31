"""Komut satırı: python -m bolt_sizing tasarım_dosyası [--output-dir klasör] [--pdf]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from shaft_sizing.text_report import unwritable

from .design import design_joint
from .input_loader import load_bolt_input
from .report import print_bolt_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bolt_sizing", description="Cıvata bağlantısı hesabı")
    parser.add_argument("input", help="cıvata bağlantısı tasarım dosyası")
    parser.add_argument("--output-dir", help="çıktı klasörü; verilirse çizimler de üretilir (--pdf'te varsayılan: cikti)")
    parser.add_argument("--pdf", action="store_true", help="çizimleri ve PDF hesap raporunu üretir")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        _run(args)
    except ValueError as exc:            # InputError ve DesignError da ValueError'dur
        return _error(exc)
    except OSError as exc:
        return _error(unwritable(exc))
    return 0


def _error(message: object) -> int:
    print(f"HATA: {message}", file=sys.stderr)
    return 1


def _run(args: argparse.Namespace) -> None:
    inp = load_bolt_input(args.input)
    if not (args.output_dir or args.pdf):
        print_bolt_report(design_joint(inp))
        return

    from shaft_sizing.pipeline import pdf_path

    from .pipeline import check_reportlab, create_plots, write_pdf
    if args.pdf:
        check_reportlab()                # eksikse hesaba başlamadan bildir
    stem, out_dir = Path(args.input).stem, Path(args.output_dir or "cikti")
    design = design_joint(inp)
    print_bolt_report(design)
    if images := create_plots(design, out_dir, stem):
        print("\nPNG dosyaları:")
        for _, path in images:
            print(f"  {path.resolve()}")
    if args.pdf:
        print(f"PDF raporu: {write_pdf(design, images, pdf_path('bolt_sizing', out_dir, stem)).resolve()}")


if __name__ == "__main__":
    sys.exit(main())
