"""Kasnak gövdesi için mil paketine taşınan parçaları dişli ve kayış paketleri aynı yerden kullanır.

Dişli çizimlerinin, modelinin ve raporlarının değişmediğini dişli testleri denetler.
"""
import pytest

import belt_sizing.body as belt_body
import belt_sizing.input_loader as belt_loader
import belt_sizing.profile as belt_profile
import gear_sizing.body as gear_body
import gear_sizing.cad_model as gear_cad
import gear_sizing.input_loader as gear_loader
import gear_sizing.pdf_report as gear_pdf
import gear_sizing.plotting as gear_plotting
from shaft_sizing import cad_model, drawing, hub_bore, input_checks, pdf_base


@pytest.mark.parametrize("name", ["PairWords", "_both", "_parse_bores"])
def test_bore_input_is_shared(name):
    assert getattr(gear_loader, name) is getattr(belt_loader, name) is getattr(input_checks, name)


def test_bore_and_keyway_are_shared():
    for name in ("keyway_depth", "bore_reach", "keyway_area"):
        assert getattr(gear_body, name) is getattr(belt_body, name) is getattr(hub_bore, name)
    assert gear_body.keyway_size is belt_profile.keyway_size is hub_bore.keyway_size


def test_drawing_model_and_pdf_helpers_are_shared():
    assert (gear_plotting._save, gear_plotting._bare, gear_plotting._title, gear_plotting._dimension) == (
        drawing.save_figure, drawing.bare_axes, drawing.figure_title, drawing.dimension_arrow)
    assert gear_cad.write_step is cad_model.write_step and gear_cad.check_model_volume is cad_model.check_model_volume
    assert gear_pdf._whole_table is pdf_base.whole_table


@pytest.mark.parametrize("given, words", [("gear", gear_loader.GEARS), ("belt", belt_loader.PULLEYS)])
def test_messages_name_the_own_parts(given, words):
    with pytest.raises(input_checks.InputError) as error:
        input_checks._parse_bores({"bore_mm": [20, 0], "keyway": True}, "x", words)
    assert words.owners[1].split()[0] in str(error.value)
