"""Tasarım dosyasında yüzlerce basamaklı tam sayı: dört programda da alanın yolunu yazan ileti, Python hatası yok."""
import copy
from pathlib import Path

import pytest
import yaml

import belt_sizing.__main__ as belt_main
import bolt_sizing.__main__ as bolt_main
import gear_sizing.__main__ as gear_main
import shaft_sizing.__main__ as shaft_main
from belt_sizing import parse_belt_input
from bolt_sizing import parse_bolt_input
from gear_sizing.input_loader import parse_gear_input
from shaft_sizing.input_loader import InputError, parse_input

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BIG = 10 ** 400
PROGRAMS = {"tasarim_cad": parse_input, "disli/delikli": parse_gear_input, "kayis/govdeli": parse_belt_input,
            "civata/contali": parse_bolt_input}


def read(name):
    return yaml.safe_load((EXAMPLES / f"{name}.yaml").read_text(encoding="utf-8"))


def numbers(item, path=()):
    """Sayı yazılı bütün yerler."""
    if isinstance(item, (dict, list)):
        for key, value in item.items() if isinstance(item, dict) else enumerate(item):
            yield from numbers(value, (*path, key))
    elif isinstance(item, (int, float)) and not isinstance(item, bool):
        yield path


@pytest.mark.parametrize("name", PROGRAMS)
def test_every_number_of_a_design(name):
    data, count = read(name), 0
    for path in numbers(data):
        changed = copy.deepcopy(data)
        block = changed
        for key in path[:-1]:
            block = block[key]
        block[path[-1]] = BIG
        with pytest.raises(InputError, match="' çok büyük bir sayı") as info:
            PROGRAMS[name](changed)
        assert [key for key in path if isinstance(key, str)][-1] in str(info.value) and "000" not in str(info.value), path
        count += 1
    assert count >= 6


@pytest.mark.parametrize("main, name, block, field", [
    (shaft_main.main, "ornek", None, "power_kw"), (gear_main.main, "disli/duz", "gear_pair", "power_kw"),
    (belt_main.main, "kayis/v", "belt_drive", "power_kw"), (bolt_main.main, "civata/uzar", "bolted_joint", "axial_n")])
def test_command_line(main, name, block, field, tmp_path, capsys):
    data = read(name)
    (data[block] if block else data)[field] = BIG
    path = tmp_path / "girdi.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    assert main([str(path)]) == 1
    captured = capsys.readouterr()
    where = f"{block}.{field}" if block else field
    assert captured.out == "" and captured.err == f"HATA: '{where}' çok büyük bir sayı. Değeri ve birimini denetleyin.\n"
