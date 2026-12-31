"""Komut satırı: python -m bolt_sizing tasarım_dosyası"""

from __future__ import annotations

import argparse
import sys

from .design import design_joint
from .input_loader import load_bolt_input
from .report import print_bolt_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bolt_sizing", description="Cıvata bağlantısı hesabı")
    parser.add_argument("input", help="cıvata bağlantısı tasarım dosyası")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        print_bolt_report(design_joint(load_bolt_input(args.input)))
    except ValueError as exc:            # InputError ve DesignError da ValueError'dur
        print(f"HATA: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
