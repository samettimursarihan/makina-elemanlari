"""Raporun tamamı, okunup onaylanmış metinle satır satır aynı mı?

Rapor bilerek değiştiğinde dosyalar yenilenir (önce farkı oku):
python -m belt_sizing examples/kayis/duz.yaml > tests/kayis_raporlari/duz.txt   (F5… için tests/kayis_ornekleri.py)
"""
from pathlib import Path

import pytest

from belt_sizing.report import print_belt_report
from tests.kayis_ornekleri import case, design

REPORTS = Path(__file__).with_name("kayis_raporlari")
NAMES = ("govdeli", "v_secili", "duz", "disli_kayis", "F5", "V7", "T3", "K4")


def test_every_file_is_checked():
    assert sorted(p.stem for p in REPORTS.iterdir()) == sorted(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_report_text(name):
    lines = []
    print_belt_report(design(case(name)), lines.append)
    expected = (REPORTS / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    for number, (line, wanted) in enumerate(zip(lines, expected), start=1):
        assert line == wanted, f"{name}, {number}. satır"
    assert len(lines) == len(expected)
