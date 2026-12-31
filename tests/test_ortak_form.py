"""Dişli, kayış ve cıvata formlarının ortak dönüşüm ve aktarma parçaları tek yerdedir; eski içe aktarma yolları çalışır."""
import pytest

import belt_sizing.form_data as belt_form
import belt_sizing.transfer as belt_transfer
import bolt_sizing.form_data as bolt_form
import gear_sizing.form_data as gear_form
import gear_sizing.transfer as gear_transfer
from shaft_sizing import form_common
from shaft_sizing import form_data as fd


@pytest.mark.parametrize("name", ["_block", "_bool", "_both", "_choice", "_merged", "_name", "_pair_of", "_which"])
def test_form_helpers_are_shared(name):
    assert getattr(gear_form, name) is getattr(belt_form, name) is getattr(form_common, name)


def test_bolt_form_uses_the_same_helpers():
    for name in ("_block", "_both", "_merged", "_name", "_which", "read_form", "report_data", "dump_design"):
        assert getattr(bolt_form, name) is getattr(form_common, name)
    for name in ("_table", "_required", "_number", "is_blank"):
        assert getattr(bolt_form, name) is getattr(fd, name)


@pytest.mark.parametrize("name", ["SLOTS", "DRIVES", "_significant", "_change", "power_slot"])
def test_transfer_helpers_can_still_be_imported_from_the_gears(name):
    assert getattr(gear_transfer, name) is getattr(form_common, name)


def test_transfer_texts_are_shared():
    assert gear_transfer.preview is belt_transfer.preview and gear_transfer.written is belt_transfer.written
    assert gear_form.SHAFT_DESIGN == fd.SHAFT_DESIGN == "Bu bir mil tasarımı; Mil sayfasında açın."


def test_pages_are_told_apart_by_the_root_of_the_file():
    fd.refuse_other_page({"elements": []}), fd.refuse_other_page(None, "gear_pair"), fd.refuse_other_page({}, "belt_drive")
    fd.refuse_other_page({"belt_drive": 1, "bearings": 2}, "belt_drive")
    for data, own, word in (({"bearings": 1}, "belt_drive", "Mil"), ({"gear_pair": 1, "bearings": 2}, None, "Dişli çifti"),
                            ({"gear_pair": 1}, "belt_drive", "Dişli çifti"), ({"belt_drive": 1}, "gear_pair", "Kayış-kasnak"),
                            ({"bolted_joint": 1}, "gear_pair", "Cıvata bağlantısı"), ({"bolted_joint": 1}, None, "Cıvata bağlantısı"),
                            ({"gear_pair": 1}, "bolted_joint", "Dişli çifti"), ({"elements": 1}, "bolted_joint", "Mil")):
        with pytest.raises(ValueError, match=f"{word} sayfasında açın"):
            fd.refuse_other_page(data, own)
