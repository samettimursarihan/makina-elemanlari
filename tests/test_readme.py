"""README ve docs: örnek tablolarındaki sayılar programın raporuyla aynı mı, bağlantılar ve görüntüler yerinde mi?"""
import re
from functools import cache
from pathlib import Path
from urllib.parse import unquote

import pytest

from belt_sizing.design import design_belt
from belt_sizing.input_loader import load_belt_input
from belt_sizing.report import print_belt_report
from gear_sizing.design import design_pair
from gear_sizing.input_loader import load_gear_input
from gear_sizing.report import print_gear_report
from shaft_sizing.input_loader import load_input
from shaft_sizing.pipeline import Analysis
from tests.test_ders_sorulari import readme_lines
from tests.test_rapor_satirlari import report_lines

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
PAGES = (README, *sorted((ROOT / "docs").glob("*.md")))
LINK = re.compile(r"\]\(([^()\s]+)\)")
EXAMPLE = re.compile(r"\]\((examples/[\w/]+\.yaml)\)")
# Harfe bitişik sayı (16MnCr5, H7) alınmaz; Ø bir harf sayılmaz.
NUMBER = re.compile(r"(?<![\w.,])(?:(?<=Ø)|(?<!Ø))\d+(?:\.\d{3})*(?:,\d+)?(?![\w]|[.,]\d)|(?<=Ø)\d+(?:,\d+)?(?![\w]|[.,]\d)")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def numbers(text: str) -> list[tuple[str, float, int]]:
    """Metindeki sayılar: (yazılışı, değeri, ondalık basamağı). Binlik ayırıcı nokta, ondalık ayırıcı virgüldür."""
    return [(t, float(t.replace(".", "").replace(",", ".")), len(t.partition(",")[2])) for t in NUMBER.findall(text)]


@cache
def reported(example: str) -> frozenset[float]:
    """Örneğin terminal raporundaki sayılar."""
    path, lines = ROOT / example, []
    if path.parent.name == "kayis":
        print_belt_report(design_belt(load_belt_input(path)), lines.append)
    elif path.parent.name == "disli":
        print_gear_report(design_pair(load_gear_input(path)), lines.append)
    else:
        lines = report_lines(Analysis(load_input(path)))
    return frozenset(value for _, value, _ in numbers("\n".join(lines)))


def missing(text: str, examples) -> list[str]:
    """Raporlardaki hiçbir sayının aynı basamağa yuvarlanmışı olmayan sayılar."""
    known = set().union(*map(reported, examples))
    return [written for written, value, digits in numbers(re.sub(r"\]\([^()]*\)", "]", text))
            if not any(abs(k - value) <= 0.5 * 10 ** -digits + 1e-9 for k in known)]


def example_rows() -> list[tuple[str, str]]:
    """(örnek dosyası, tablo satırı): satır örneğe bağlantı verir ya da tablonun üstündeki paragraf o örneği anar."""
    rows, above = [], None
    for line in read(README).splitlines():
        if line.startswith("#"):
            above = None
        own = EXAMPLE.search(line)
        if line.startswith("|"):
            example = own[1] if own else above
            if example and not re.fullmatch(r"[|\s:-]+", line):
                rows.append((example, re.sub(r"^\| \d+\. ", "| ", line)))      # adım numarası sayılmaz
        elif own:
            above = own[1]
    return rows


# ------------------------------------------------------------------ sayılar

@pytest.mark.parametrize("text, expected", [
    ("16MnCr5, H7/t6, Ø30, Ø22,5", [30, 22.5]), ("214.103 saat, n = 1.064.598", [214103, 1064598]),
    ("8×7×22 / 6×6×28 mm", [8, 7, 22, 6, 6, 28]), ("%0,92 ve 2.", [0.92, 2]), ("β = 15°, a = 382,9 mm,", [15, 382.9])])
def test_number_reader(text, expected):
    assert [value for _, value, _ in numbers(text)] == expected


def test_stale_number_is_found():
    example = "examples/konveyor_giris.yaml"
    assert missing("d_min = 17,22 mm; 6306 / 6005; 35.972 saat", [example]) == []
    assert missing("d_min = 17,23 mm; 6306 / 6004; 35.973 saat", [example]) == ["17,23", "6004", "35.973"]


def test_numbers_in_the_example_tables_are_current():
    rows = example_rows()
    assert {example for example, _ in rows} == {
        "examples/kayis/konveyor_kayis.yaml", "examples/disli/konveyor_disli.yaml", "examples/konveyor_giris.yaml",
        "examples/konveyor_cikis.yaml", "examples/tasarim_rijitlik.yaml", "examples/ara_mil.yaml",
        "examples/siki_gecme.yaml", "examples/kamali_mil.yaml"}
    assert [(row, stale) for example, row in rows if (stale := missing(row, [example]))] == []


def test_numbers_in_the_text_of_the_conveyor_example():
    """Tablonun üstündeki ve altındaki cümleler: devir, tork ve burulma."""
    section = read(README).split("## Uçtan uca örnek")[1].split("\n## ")[0]
    text = "\n".join(line for line in section.splitlines()[1:] if not line.startswith("|"))
    assert len(numbers(text)) > 10
    assert missing(text, sorted({example for example, _ in example_rows() if "konveyor" in example})) == []


def test_question_totals_are_the_same_everywhere():
    count, values, largest = re.fullmatch(r"(\d+) soruda (\d+) değer; en büyük fark %([\d,]+)", readme_lines()[0]).groups()
    text = " ".join(read(README).split())
    assert f"{count} ders ve sınav sorusundaki {values} değer, kaynaktaki cevaplardan en çok %{largest} farklı çıktı" in text
    assert (f"compared with {values} values from {count} textbook and exam problems "
            f"(largest difference {largest.replace(',', '.')}%)") in text


def test_number_of_examples():
    names = {5: "beş", 6: "altı", 11: "on bir"}
    shaft, gear, belt = (names[len(list((ROOT / "examples" / d).glob("*.yaml")))] for d in ("", "disli", "kayis"))
    assert (f"`examples/` klasöründe {shaft} mil, `examples/disli/` ve `examples/kayis/` klasörlerinde {gear} dişli ve {belt} "
            "kayış tasarımı vardır.") in read(README)


# ------------------------------------------------------------------ bağlantılar ve dosyalar

def without_code(page: Path) -> str:
    return re.sub(r"^```.*?^```$", "", read(page), flags=re.S | re.M)


@cache
def anchors(page: Path) -> frozenset[str]:
    """Başlıkların GitHub'daki bağlantı adları."""
    found: dict[str, int] = {}
    names = []
    for title in re.findall(r"^#+ +(.+?) *$", without_code(page), re.M):
        title = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", title)
        name = re.sub(r"[^\w\- ]", "", title.replace("İ", "i̇").lower()).replace(" ", "-")
        names.append(f"{name}-{found[name]}" if name in found else name)
        found[name] = found.get(name, 0) + 1
    return frozenset(names)


def local_links(page: Path) -> list[tuple[str, Path, str]]:
    """Sayfadaki göreli bağlantılar: (yazılışı, dosya, başlık)."""
    links = []
    for link in LINK.findall(without_code(page)):
        if not re.match(r"[a-z]+:", link):
            name, _, heading = link.partition("#")
            links.append((link, (page.parent / unquote(name)).resolve() if name else page, unquote(heading)))
    return links


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_links(page):
    links = local_links(page)
    assert links
    assert [link for link, path, _ in links if not path.exists()] == []
    assert [link for link, path, heading in links if heading and heading not in anchors(path)] == []


def test_every_file_in_docs_is_used():
    used = {path for page in PAGES for _, path, _ in local_links(page)}
    assert [p.name for p in sorted((ROOT / "docs").iterdir()) if p.suffix != ".md" and p.resolve() not in used] == []
