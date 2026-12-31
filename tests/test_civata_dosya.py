"""Cıvata dosyası öbür programlarda ve arayüz sayfalarında, öbür programların dosyaları cıvata hesabında tanınır."""
from pathlib import Path

import pytest
import yaml

import bolt_sizing.input_loader as bolt_loader
from belt_sizing.__main__ import main as belt_main
from bolt_sizing import parse_bolt_input
from gear_sizing.__main__ import main as gear_main
from shaft_sizing import input_checks, verdict
from shaft_sizing.__main__ import main as shaft_main
from shaft_sizing.form_data import refuse_other_page
from shaft_sizing.input_loader import DESIGN_KINDS, InputError, refuse_other_design
from tests.arayuz_ornekleri import (
    BELT,
    GEAR,
    SHAFT,
    quick,  # noqa: F401
    start,
    upload,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
MESSAGE = "Bu bir cıvata bağlantısı tasarımı; python -m bolt_sizing ile açın."
PAGE_MESSAGE = "Bu bir cıvata bağlantısı tasarımı; Cıvata bağlantısı sayfasında açın."


@pytest.mark.parametrize("main", [shaft_main, gear_main, belt_main])
@pytest.mark.parametrize("path", sorted((EXAMPLES / "civata").glob("*.yaml")), ids=lambda path: path.stem)
def test_other_programs_name_the_bolt_program(main, path, capsys):
    assert main([str(path)]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", f"HATA: {MESSAGE}\n")


@pytest.mark.parametrize("field, message", [
    ("gear_pair", "Bu bir dişli tasarımı; python -m gear_sizing ile açın."),
    ("belt_drive", "Bu bir kayış-kasnak tasarımı; python -m belt_sizing ile açın."),
    ("bearings", "Bu bir mil tasarımı; python -m shaft_sizing ile açın."),
    ("elements", "Bu bir mil tasarımı; python -m shaft_sizing ile açın.")])
def test_bolts_name_the_other_programs(field, message):
    with pytest.raises(InputError) as info:
        parse_bolt_input({field: None, "report": {"project": "x"}})
    assert str(info.value) == message


def test_every_kind_is_known_to_every_program():
    for field in DESIGN_KINDS:
        with pytest.raises(InputError):
            refuse_other_design({field: None}, *DESIGN_KINDS)
    assert set(DESIGN_KINDS) == {"gear_pair", "belt_drive", "bolted_joint", "bearings", "elements"}


def test_own_field_wins_over_the_others():
    """Kendi alanı varsa dosya bu programındır; fazla alan bilinmeyen alandır."""
    with pytest.raises(InputError, match="gear_pair"):
        parse_bolt_input({"bolted_joint": {"shear_n": 5}, "gear_pair": {}})


@pytest.mark.parametrize("own", [None, "gear_pair", "belt_drive"])
def test_pages_send_the_file_to_the_bolt_page(own):
    with pytest.raises(InputError) as info:
        refuse_other_page({"bolted_joint": {}}, own)
    assert str(info.value) == PAGE_MESSAGE


@pytest.mark.parametrize("page", [SHAFT, GEAR, BELT])
def test_bolt_file_on_a_page(quick, page):  # noqa: F811
    at = start(page)
    upload(at, (EXAMPLES / "civata" / "kapak.yaml").read_bytes())
    assert at.error[0].value == f"Tasarım dosyası açılamadı. {PAGE_MESSAGE}" and not at.metric and not at.exception


def test_bolt_loader_uses_the_shared_checks():
    for name in ("_in_range", "_above_zero", "_at_least", "_integer", "_both", "_exactly_one", "_name", "_parse_report", "read_design"):
        assert getattr(bolt_loader, name) is getattr(input_checks, name)
    assert bolt_loader.TOL is verdict.TOL


def test_examples_have_the_bolt_root():
    for path in (EXAMPLES / "civata").glob("*.yaml"):
        assert set(yaml.safe_load(path.read_text(encoding="utf-8"))) == {"bolted_joint"}
