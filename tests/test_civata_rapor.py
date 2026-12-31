"""Cıvata raporu ve komut satırı. Satırların aritmetiği dişli raporundaki denetleyiciyle yeniden hesaplanır."""
import random
import re
from importlib import import_module
from pathlib import Path

import pytest
import yaml

from bolt_sizing import __main__ as cli
from bolt_sizing import design_joint, parse_bolt_input
from bolt_sizing.report import advice, candidate_columns, candidate_rows, print_bolt_report, summary_text
from bolt_sizing.tables import THREADS
from shaft_sizing.input_loader import DesignError
from tests import test_disli_rapor as checker
from tests.test_civata_beklenen import CASES, EXAMPLES, EXPECTED, EXPECTED_EXAMPLES, design
from tests.test_disli_rapor import check_lines, section, titles

REPORTS = Path(__file__).with_name("civata_raporlari")
APPROVED = ("kapak", "sac", "konsol", "uzar", "contali", "B2", "B7", "S1")
UNITS = checker.UNITS | {"mm²": 1, "kN": 1e3}


@pytest.fixture(autouse=True)
def bolt_units(monkeypatch):
    """Dişli raporunda geçmeyen birimler."""
    monkeypatch.setattr(checker, "UNITS", UNITS)
    monkeypatch.setattr(checker, "UNIT", re.compile(
        r"\s(" + "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True)) + r")$"))
    monkeypatch.setattr(checker, "CONSTANTS", checker.CONSTANTS | {"0,649519", "1,226869", "0,541266"})


def lines_of(found):
    lines = []
    print_bolt_report(found, lines.append)
    return lines


def report(text):
    return lines_of(design_joint(parse_bolt_input({"bolted_joint": yaml.safe_load(f"{{{text}}}")})))


# ------------------------------------------------------------------ onaylanmış metinler

def test_every_file_is_checked():
    assert sorted(p.stem for p in REPORTS.iterdir()) == sorted(APPROVED)


@pytest.mark.parametrize("name", APPROVED)
def test_report_text(name):
    """Rapor bilerek değiştiğinde dosyalar yenilenir (önce farkı oku)."""
    lines, expected = lines_of(design(name)), (REPORTS / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    for number, (line, wanted) in enumerate(zip(lines, expected), start=1):
        assert line == wanted, f"{name}, {number}. satır"
    assert len(lines) == len(expected)


# ------------------------------------------------------------------ satır denetimi

@pytest.mark.parametrize("line, valid", [
    ("Fo = 11/1000/(1/326471,35 + 1/2108223,02) = 3109,64 N", True), ("Fo = 11/1000/(1/326471,35 + 1/2108223,02) = 3109,94 N", False),
    ("x = ((45·14,63/59,63²)^(1/3) + 1)² − 1 = 1,481", False), ("Mx = -26·9000 − 150·(-7000) = 816000 N·mm", True)])
def test_checker(line, valid):
    checked, wrong = check_lines([line])
    assert checked and (wrong == []) == valid


# Her raporda hesabı yazılı olması gereken büyüklükler; ötekiler yüke ve verilenlere göre
ALWAYS = {"d2", "d3", "H1", "ds", "As", "σAk", "β", "ρ'", "Mdiş", "Mbaş", "Ms", "Mç", "σM", "τ", "σv,M", "SA", "p"}


def expected_names(inp, r):
    names = set(ALWAYS)
    if inp.has_axial:
        names |= {"Φ", "Φe", "Fmaks", "Fkal", "σ", "σv"}
    if r.amplitude is not None:
        names |= {"B1", "B2", "σg", "SD"}
    if inp.grip is not None:
        names |= {"Cz"} | ({"CD"} if inp.grip.stiffness is None else set())
        names |= {"AD"} if inp.grip.stiffness is None and inp.grip.area is None else set()
    if r.settling_loss:
        names |= {"Fo", "Fön"}
    if r.slip_safety is not None:
        names |= {"SK"}
    if inp.group is not None:
        names |= {"xs", "ys", "rx"} | ({"Mx", "My", "a", "b"} if inp.has_axial else set()) | ({"Mz", "J"} if inp.has_shear else set())
    if inp.preload.kind == "auto":
        names |= {"FM1", "FM"} | ({"FM2"} if inp.has_axial else set())
    return names


def assert_arithmetic(found, lines):
    checked, wrong = check_lines(lines)
    assert wrong == []
    written = {name.strip().split(" ")[-1] if name.startswith("DA") else name.strip() for name in checked}
    if found.result is not None:
        trivial = {"FM"} if found.inp.preload.kind == "auto" and not found.inp.has_axial and not found.result.settling_loss else set()
        assert expected_names(found.inp, found.result) - written <= trivial


@pytest.mark.parametrize("name", EXPECTED)
def test_report_arithmetic(name):
    assert_arithmetic(design(name), lines_of(design(name)))


def random_joint(rng):
    size = rng.choice(["M3", "M5", "M8", "M10", "M12x1.25", "M16", "M20", "M30x2", "M42", None])
    scale = {"M3": 0.1, "M5": 0.3}.get(size, 1) * 10 ** rng.uniform(2.5, 4.5)
    joint = {"grade": rng.choice(["5.6", 8.8, 10.9, 12.9]), "fatigue_limit_mpa": 47, "load_ratio": rng.choice([1, 0, -1, 0.37, -0.4]),
             "friction": rng.choice([0.15, [0.08, 0.121], 0.3]), "joint": {"friction": 0.17, "surfaces": rng.randint(1, 3)}}
    if size:
        joint["size"] = size
    kind = rng.choice(["axial", "shear", "both", "group", "line"])
    if kind in ("axial", "both"):
        joint |= {"axial_n": round(scale, 1), "count": rng.randint(1, 7)}
    if kind in ("shear", "both"):
        joint |= {"shear_n": round(scale / 5, 1), "count": rng.randint(1, 7)}
    if kind == "group":
        places = {(round(rng.uniform(-90, 90), 1), round(rng.uniform(-90, 90), 1)) for _ in range(rng.randint(3, 6))}
        joint["group"] = {"positions_mm": [list(p) for p in places], "force_n": [round(rng.uniform(-1, 1) * scale, 1) for _ in "xyz"],
                          "point_mm": [round(rng.uniform(-150, 150), 1) for _ in "xyz"]}
    if kind == "line":
        joint["group"] = {"positions_mm": [[i * 30, i * 40] for i in range(rng.randint(2, 5))],
                          "force_n": [0, 0, round(scale, 1)], "point_mm": [round(rng.uniform(0, 2), 2) * v for v in (30, 40)] + [0]}
    if rng.random() < 0.7:
        grip = {"layers": [rng.choice([8, 12.5, [20, 71000]]) for _ in range(rng.randint(1, 4))]}
        if rng.random() < 0.3:
            grip["gasket"] = {"thickness_mm": 1.5, "modulus_mpa": 1500, "area_mm2": 900}
        way = rng.choice(["wide", "outer", "area", "stiffness"])
        grip |= {"outer": {"outer_diameter_mm": rng.choice([55.5, 90, 200])}, "area": {"area_mm2": 777.7}}.get(way, {})
        if way == "stiffness" and "gasket" not in grip:
            grip["stiffness_n_mm"] = 1234567
        joint["grip"] = grip
        joint |= rng.choice([{}, {"settling": {"um": 6.5}}, {"settling": {"roughness_um": rng.choice([4, 25, 63])}}])
        if size and rng.random() < 0.4:
            joint["bolt"] = rng.choice([{"length_mm": 77}, {"segments_mm": [[int(re.findall(r"\d+", size)[0]) * 0.7, 33],
                                                                        [9.3 if THREADS[size].hole > 9.3 else "d3", 12]]}])
    else:
        joint["stiffness_ratio"] = rng.choice([4, 0.7, 12.3])
    if rng.random() < 0.4:
        joint["tapped"] = {"depth_mm": rng.choice([9.5, 24, 60]), "material": rng.choice(["GG25", "Çelik 800"])}
    joint |= rng.choice([{}, {}, {"min_clamp_n": round(scale / 3)}, {"load_plane_factor": 0.35}])
    choices = [{}, {}, {"force_n": round(scale * 2)}, {"torque_nm": 33.3}, {"yield_ratio": 0.63}]
    if preload := rng.choice([*choices, *([{"load_multiple": 2.2}] if kind in ("axial", "both") else [])]):
        joint["preload"] = preload
    return joint


def test_report_arithmetic_of_random_designs():
    rng, written = random.Random(7), 0
    for _ in range(500):
        joint = random_joint(rng)
        try:
            found = design_joint(parse_bolt_input({"bolted_joint": joint}))
        except DesignError:
            continue
        checked, wrong = check_lines(lines_of(found))
        assert wrong == [], joint
        written += 1
    assert written > 400


# ------------------------------------------------------------------ içerik

FULL = ["Cıvata başına yük", "Cıvata ve diş", "Rijitlikler", "Ön gerilme", "Sıkma ve çözme momenti", "İşletmede kuvvetler",
        "Gerilmeler", "Kontroller", "Özet"]


@pytest.mark.parametrize("name, sections", [
    ("kapak", ["Seçim", *FULL]), ("uzar", FULL), ("sac", ["Seçim", *(t for t in FULL if t != "Rijitlikler")]),
    ("S1", ["Seçim", "Cıvata başına yük"]), ("G1", FULL),
    ("B12", [t for t in FULL if t not in ("Cıvata başına yük", "Rijitlikler", "İşletmede kuvvetler")])])
def test_sections(name, sections):
    lines = lines_of(design(name))
    assert titles(lines) == [f"{i}. {title}" for i, title in enumerate(sections, start=1)]
    assert lines[-1] == f"SONUÇ: {design(name).status}"
    assert ("Sağlanmayan koşullar:" in lines) == bool(design(name).result and design(name).result.failures)
    assert ("Varsayımlar:" in lines) == (design(name).result is not None)


def test_loads_that_do_not_exist_are_not_written():
    shear, axial, none = ("\n".join(lines_of(design(name))) for name in ("sac", "kapak", "B12"))
    for word in ("Fiş", "Φ", "SD", "yorulma", "σg", "kalan ön gerilme", "Grupta"):
        assert word not in shear, word
    for word in ("Enine", "enine yük", "SK", "kayma", "μT", "Grupta"):
        assert word not in axial, word
    for word in ("Fiş", "SK", "SD", "yorulma", "Φ", "Yük oranı", "Fmin", "Enine", "Fkal"):
        assert word not in none, word
    assert "Yük yok; yalnız sıkma hesaplanır" in none
    still = "\n".join(lines_of(design("konsol")))                    # yük durağan
    assert "yorulma" not in still and "SD" not in still and "SK" in still


def test_summary():
    assert summary_text(design("kapak").result) == "8 × M10, kalite 8.8, l = 60 mm; Ms = 38,4 N·m, FM = 18,4 kN"
    assert summary_text(design("sac").result) == "4 × M12, kalite 8.8; Ms = 84,0 N·m, FM = 33,8 kN"
    assert summary_text(design("B7").result).startswith("1 × M12×1,25, kalite 12.9, l = 35 mm; ")
    assert summary_text(design("B12").result).endswith("Ms = 0,394 N·m, FM = 1,50 kN")


def test_inputs_show_where_the_values_come_from():
    text = "\n".join(lines_of(design("kapak")))
    for words in ("ölçüyü program seçer, kalite 8.8 (girildi); 8 cıvata (girildi)", "p = 10 bar, D = 250 mm (girildi)",
                  "R = 0 (girildi)", "n = 1 (varsayılan)", "Karşı diş: somun (varsayılan)", "Rz = 16 µm (girildi)",
                  "akma 1,1 (varsayılan)", "dw = 14,63 mm (tablodan, ISO 4014)"):
        assert words in text, words
    own = "\n".join(lines_of(design("B8")))
    assert "dw = 16 mm (girildi), dh = 10,5 mm (girildi)" in own and "l = 48 mm (girildi)" in own
    assert "somun yüksekliği m = 8,4 mm (tablodan, ISO 4032)" in own
    assert "somun yüksekliği" not in "\n".join(lines_of(design("contali")))


def test_thread_part_of_the_shank():
    lines = report("size: M12, grade: 8.8, preload: {torque_nm: 90}, grip: {layers: [40]}, bolt: {segments_mm: [[12, 30], [d3, 10]]}")
    assert "Şaft: Ø12 × 30 mm; dişli kısım (d3) × 10 mm (girildi); E = 210000 MPa (varsayılan)" in lines
    assert any("/(30/12² + 10/9,853²) = " in line for line in lines)
    assert any(line.startswith("Amin = As = ") and line.endswith("(en ince kesit dişte)") for line in lines)
    noted = "\n".join(lines_of(design("B11")))
    assert ("Not: Şaftın en ince parçası (9,853 mm) dişin d3'ü kadar. Bu parça dişli kısımsa çap yerine d3 yazın; gerilmede As "
            "kullanılır.") in noted


def test_group_table():
    lines = section(lines_of(design("G1")), "6. İşletmede kuvvetler")
    rows = [line.split() for line in lines if re.match(r"\s+\d ", line)]
    r = design("G1").result
    assert [row[0] for row in rows] == list("12345") and [row[:7] for row in rows][4] == [
        "5", "-68,00", "64,00", "5445,4", "1563,1", "9257,2", "2,132"]
    assert [line.endswith("← en çok zorlanan") for line in lines if re.match(r"\s+\d ", line)] == [False] * 4 + [True]
    assert min(r.clamps) == r.clamp.value and min(r.slips) == r.slip_safety.value
    assert any("En çok zorlanan 5. cıvata:" in line for line in lines_of(design("G1")))


def test_tapped_hole_depth():
    assert "Gövdede en az l − lk = 35 − 16,5 = 18,5 mm derinlikte diş gerekir." in lines_of(design("B7"))


def test_selection_table():
    found = design("S3")
    assert candidate_columns(found.inp) == ("Kalite", "Ölçü", "FM [N]", "Ms [N·m]", "SA", "SD", "Fkal [N]", "SK", "Durum")
    assert candidate_columns(design("sac").inp) == ("Kalite", "Ölçü", "FM [N]", "Ms [N·m]", "SA", "SK", "Durum")
    assert candidate_rows(found)[0][-1] == "uygun değil: akma, yorulma" and candidate_rows(found)[2][-1] == "UYGUN"
    assert candidate_rows(design("S1"))[0][-1] == "hesaplanamaz: yorulma dayanımı tabloda yok"
    assert all(len(row) == len(candidate_columns(found.inp)) for row in candidate_rows(found))


@pytest.mark.parametrize("name, reasons", [("S1", ["yorulma dayanımı tabloda yok", "akma", "yorulma", "delik parçaya sığmıyor"]),
                                           ("S2", ["akma"])])
def test_no_selection_says_what_can_be_done(name, reasons):
    lines, inp = section(lines_of(design(name)), "1. Seçim"), design(name).inp
    at = lines.index("Denenen ölçü ve kalitelerin hiçbiri uygun değil. Ne yapılabilir:")
    assert [line for line in lines[at + 1:] if line] == [f"  • {reason}: {advice(inp, reason)}" for reason in reasons]


def test_advice_for_every_condition():
    """Seçimi engelleyebilecek her neden için öneri var; ölçüsü verilmeyen tasarıma 'ölçüyü büyütün' denmez."""
    assert "ölçüyü büyütün" in advice(design("S2").inp, "akma") and "ölçüyü" not in advice(design("S1").inp, "akma")
    text = Path(cli.__file__).with_name("design.py").read_text(encoding="utf-8")
    names = set(re.findall(r'_(?:above|below)\("([^"]+)"', text)) | {"yorulma dayanımı tabloda yok", "delik parçaya sığmıyor"}
    assert len(names) == 9
    for name in names:
        assert advice(design("S1").inp, name)


def test_settling_larger_than_the_preload_is_written_without_a_load():
    lines = report("size: M10, grade: 8.8, grip: {layers: [20]}, settling: {um: 30}, preload: {force_n: 2000}")
    assert lines[-1] == "SONUÇ: YETERSİZ" and any(line.startswith("kalan ön gerilme: Fkal = -") for line in lines)


# ------------------------------------------------------------------ komut satırı

def test_command(capsys):
    assert cli.main([str(EXAMPLES / "kapak.yaml")]) == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines() == lines_of(design("kapak")) and captured.err == ""


@pytest.mark.parametrize("data, code, message", [
    ({"bolted_joint": yaml.safe_load(f"{{{CASES['B2'][0]}}}")}, 0, ""),
    ({"bolted_joint": {"axial_n": 5}}, 1, "HATA: Cıvatalara eksenel kuvvet geliyor"),
    ({"bolted_joint": {"group": {"positions_mm": [[0, 0], [1, 0]], "force_n": [0, 0, 5], "point_mm": [0, 9, 0]},
                       "stiffness_ratio": 3}}, 1, "HATA: Bu dizilim momenti taşıyamaz"),
    ({"bolted_joint": {"axial_n": 1e300, "stiffness_ratio": 3}}, 1, "HATA: Girilen değerler hesap yapılamayacak kadar büyük")])
def test_exit_code(data, code, message, tmp_path, capsys):
    path = tmp_path / "tasarim.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    assert cli.main([str(path)]) == code
    captured = capsys.readouterr()
    assert captured.err.startswith(message) and bool(captured.out) == (code == 0) and "Traceback" not in captured.err


def test_missing_and_broken_files(tmp_path, capsys):
    assert cli.main([str(tmp_path / "yok.yaml")]) == 1 and "HATA: Tasarım dosyası bulunamadı" in capsys.readouterr().err
    (tmp_path / "bos.yaml").write_text("", encoding="utf-8")
    assert cli.main([str(tmp_path / "bos.yaml")]) == 1 and capsys.readouterr().err == "HATA: Tasarım dosyası boş.\n"


@pytest.mark.parametrize("program", ("gear_sizing", "belt_sizing", "bolt_sizing"))
def test_locked_design_file_is_reported(tmp_path, capsys, monkeypatch, program):
    path = tmp_path / "kilitli.yaml"
    path.write_text("bolted_joint: {}", encoding="utf-8")
    real = Path.open
    def locked(self, *args, **kwargs):
        if self == path:
            raise PermissionError(13, "Permission denied", str(path))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "open", locked)
    assert import_module(f"{program}.__main__").main([str(path)]) == 1
    assert "HATA: Tasarım dosyası açılamadı" in capsys.readouterr().err


@pytest.mark.parametrize("option", ["--pdf", "--step", "--output-dir=x"])
def test_only_the_terminal_report_is_offered(option, capsys):
    with pytest.raises(SystemExit) as info:
        cli.main([str(EXAMPLES / "kapak.yaml"), option])
    assert info.value.code == 2


def test_examples_are_all_approved():
    assert set(EXPECTED_EXAMPLES) < set(APPROVED)
