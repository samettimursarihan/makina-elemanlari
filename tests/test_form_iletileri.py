"""Formdaki hata iletileri: dosyadaki alan adları yerine formun sözleri; komut satırında ve dosya açmada alan adı durur."""
import re
from functools import cache

import pytest
import yaml

from belt_sizing import form_data as kfd
from belt_sizing.design import design_belt
from belt_sizing.input_loader import parse_belt_input
from gear_sizing import form_data as gfd
from gear_sizing.design import design_pair
from gear_sizing.input_loader import parse_gear_input
from shaft_sizing import __main__ as shaft_cli
from shaft_sizing import form_data as fd
from shaft_sizing.input_loader import InputError, parse_input
from tests.kayis_ornekleri import EXAMPLES

ROOT = EXAMPLES.parent
# sayfa → (form modülü, dosyadan okunmuş sözlüğü hesaplayan, örneklerin klasörü)
PAGES = {"mil": (fd, parse_input, ROOT), "disli": (gfd, lambda data: design_pair(parse_gear_input(data)), ROOT / "disli"),
         "kayis": (kfd, lambda data: design_belt(parse_belt_input(data)), EXAMPLES)}
DESIGNS = [(page, path.stem) for page, (_, _, folder) in PAGES.items() for path in sorted(folder.glob("*.yaml"))]
SYMBOLS = {"p_mil", "p_em", "a_d"}
FILE_WORDS = re.compile(r"\b(?:auto|true|false|YAML)\b|\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b|'[a-z]\w*(?:\.\w+|\[\d+\])+'|"
                        r"'(?:elements|keys|splines|fatigue|stiffness|cad|bearings|material|gear|coupling)'")
NOT_NUMBERS = {"surface", "quality", "driver", "machine", "hand", "hand_2", "pinion_material", "wheel_material", "material",
               "notch", "name"}


def opened(page, name):
    module, _, folder = PAGES[page]
    return module.form_from_data(yaml.safe_load((folder / f"{name}.yaml").read_text(encoding="utf-8")))


@cache
def _form(page, name):
    return opened(page, name)


def message(page, form):
    """(hesabın iletisi, formda görüneni); hesap durmadıysa None."""
    module, run, _ = PAGES[page]
    try:
        run(module.form_to_data(form))
    except ValueError as exc:
        return str(exc), module.form_words(str(exc), form) if module is fd else module.form_words(str(exc))
    return None


def changed(form, field, value, row=None, column=None):
    if row is None:
        return form | {field: value}
    return form | {field: [cells | {column: value} if i == row else cells for i, cells in enumerate(form[field])]}


def number_places(form):
    """Formdaki her sayı alanı ve tablo hücresi: (alan, satır, sütun)."""
    for field, value in form.items():
        if isinstance(value, list):
            yield from ((field, i, column) for i, row in enumerate(value) for column in row if column not in NOT_NUMBERS)
        elif (value is None or isinstance(value, float)) and field not in NOT_NUMBERS:
            yield field, None, None


@pytest.mark.parametrize("page, name", DESIGNS)
def test_no_wrong_number_shows_the_file_format(page, name):
    """Her sayı alanına ve tablo hücresine tek tek 0, −5 ve 1e9 yazılır."""
    form, seen = _form(page, name), 0
    for field, row, column in number_places(form):
        for text in ("0", "-5", "1e9"):
            if (found := message(page, changed(form, field, text, row, column))) is None:
                continue
            seen += 1
            left = [word for word in FILE_WORDS.findall(found[1]) if word not in SYMBOLS]
            assert not left, (field, row, column, text, found[1])
            assert "  " not in found[1] and " ," not in found[1] and "()" not in found[1], found[1]
            assert not re.search(r"\d\.\d", found[1]), found[1]                    # ondalık virgül
    assert seen > 12


# ------------------------------------------------------------------ iletilerin tam metni

def loads(*rows):
    return [{"name": None, "x_mm": None, "fy_n": None, "fz_n": None, "fa_n": None} | row for row in rows]


def after_blank_row(field, index, **cells):
    """Tablonun başında boş bırakılmış satır varken index. satırın (0'dan) değişmişi."""
    def change(form):
        filled = rows(field, index, **cells)(form)[field]
        return {field: [dict.fromkeys(filled[0]), *filled]}
    return change


def rows(field, index, **cells):
    return lambda form: {field: [row | cells if i == index else row for i, row in enumerate(form[field])]}


MESSAGES = [
    # sayfa, örnek, değişiklik, iletinin başı
    ("mil", "tasarim_cad", {"power_kw": "0"}, "Güç sıfırdan büyük olmalı (girilen: 0)."),
    ("mil", "siki_gecme", {"power_kw": "-0,5"}, "Güç sıfırdan büyük olmalı (girilen: -0,5)."),
    ("mil", "tasarim_cad", {"safety_factor": "0,5"}, "Emniyet katsayısı en az 1 olmalı (girilen: 0,5)."),
    ("mil", "ara_mil", {"pitch_diameter_mm_2": "0"}, "Taksimat çapı (2. eleman) sıfırdan büyük olmalı (girilen: 0)."),
    ("mil", "ara_mil", {"coupling_key_hub_width_mm": "0"}, "Göbek genişliği (2. feder) sıfırdan büyük olmalı (girilen: 0)."),
    ("mil", "siki_gecme", {"gear_press_friction": "2"},
     "Sürtünme katsayısı μ (1. sıkı geçme) 0 ile 1 arasında olmalı (girilen: 2)."),
    ("mil", "siki_gecme", {"gear_press_hub_outer_mm": "1000"}, "Göbek dış çapı (1. sıkı geçme, 1000 mm) dişlinin taksimat "),
    ("mil", "kamali_mil", {"gear_spline_p_allow_mpa": "0"}, "İzin verilen yan yüzey basıncı p_em (1. kamalı mil) sıfırdan büyük"),
    ("mil", "tasarim", rows("steps", 1, diameter_mm="0"), "Kademe çapı (2. satır) sıfırdan büyük olmalı (girilen: 0)."),
    ("mil", "tasarim_cad", rows("fillets", 2, r_mm="0"), "Yuvarlatma yarıçapı (3. satır) sıfırdan büyük olmalı (girilen: 0)."),
    # yer, dosyadaki listede değil formda sayılır: başta boş satır; bağlantısı ötekinden farklı olan 2. eleman
    ("mil", "tasarim", after_blank_row("steps", 1, diameter_mm="0"), "Kademe çapı (3. satır) sıfırdan büyük olmalı (girilen: 0)."),
    ("mil", "tasarim_cad", after_blank_row("fillets", 0, r_mm="0"), "Yuvarlatma yarıçapı (2. satır) sıfırdan büyük olmalı"),
    ("mil", "tasarim_cad", {"extra_loads": loads({}, {"x_mm": "10"})}, "Ek kuvvetin (2. satır) üç bileşeni de 0."),
    ("mil", "siki_gecme", {"coupling_key_hub_width_mm": "0"}, "Göbek genişliği (2. feder) sıfırdan büyük olmalı (girilen: 0)."),
    ("mil", "tasarim_rijitlik", {"coupling_mass_kg": "-5", "locating": "B"},
     "2. elemanın kütlesi negatif olamaz (girilen: -5)."),
    ("mil", "tasarim_cad", {"extra_loads": loads({"name": "K", "x_mm": "1000", "fy_n": "5"})},
     "Ek kuvvet 'K' (1. satır, x = 1000 mm) mil kademelerinin dışında"),
    ("mil", "tasarim_cad", {"extra_loads": loads({"x_mm": "10", "fy_n": "5"}, {"x_mm": "10"})},
     "Ek kuvvetin (2. satır) üç bileşeni de 0. Düşey, yatay ya da eksenel değerlerinden en az birini girin."),
    ("mil", "ara_mil", {"gear_x_mm": "95", "coupling_x_mm": "95"}, "1. dişli ve 2. dişli aynı konumda olamaz (x = 95 mm)."),
    ("mil", "ara_mil", {"gear_x_mm": "0"}, "1. dişli, A yatağıyla aynı konumda (x = 0 mm)."),
    ("mil", "ara_mil", {"coupling_x_mm": "0"}, "2. dişli, A yatağıyla aynı konumda (x = 0 mm)."),
    ("mil", "tasarim_rijitlik", {"critical_low": "1,5"},
     "Kritik bölge 1'i içermeli: alt sınır < 1 < üst sınır (girilen: 1,5–1,25)."),
    ("mil", "tasarim", {"fatigue_on": False}, "Rulman/feder seçimi için kademeler gerekli. “Kademeli mil ve yorulma hesabı”nı açın."),
    ("mil", "tasarim_cad", {"fatigue_on": False, "bearings_on": False, "gear_joint": "Yok", "coupling_joint": "Yok"},
     "Yuvarlatma ve pah için kademeler gerekli. “Kademeli mil ve yorulma hesabı”nı açın."),
    ("mil", "tasarim_rijitlik", {"fatigue_on": False, "bearings_on": False, "gear_joint": "Yok", "coupling_joint": "Yok",
                                 "geometry_on": False},
     "Rijitlik hesabı için kademeler gerekli. “Kademeli mil ve yorulma hesabı”nı açın."),
    ("mil", "siki_gecme", {"fatigue_on": False, "bearings_on": False, "coupling_joint": "Yok"},
     "Sıkı geçme için kademeler gerekli. “Kademeli mil ve yorulma hesabı”nı açın."),
    ("mil", "kamali_mil", {"fatigue_on": False, "bearings_on": False, "coupling_joint": "Yok"},
     "Kamalı mil için kademeler gerekli. “Kademeli mil ve yorulma hesabı”nı açın."),
    ("mil", "tasarim", rows("sections", 1, beta_k="1,5", alpha_k="2", eta_k="0,8"),
     "'Feder yuvası' kesitinde ya βk ya da αk ile ηk verilmeli, ikisi birden değil."),
    ("mil", "tasarim_cad", {"element1": "Kaplin", "gear_joint": "Yok", "stiffness_on": False},
     "Mile hiç kuvvet etkimiyor: iki eleman da kaplin ve ek kuvvet yok. Bir dişli, kasnak ya da ek kuvvet girin."),
    ("disli", "duz", {"tip_radius": "0,5"}, "Takımın uç yarıçapı (0,5) bu takıma sığmıyor. αn = 20° ve hf = 1,25 için ρf en çok 0,"),
    ("disli", "duz", {"kv": "0,5"}, "Yük faktörü KV en az 1 olmalı (girilen: 0,5)."),
    ("disli", "duz", {"z_l": "0"}, "Faktör ZL sıfırdan büyük olmalı (girilen: 0)."),
    ("disli", "duz", {"pinion_y_nt": "0", "wheel_y_nt": "1"}, "Faktör YNT (pinyon) sıfırdan büyük olmalı (girilen: 0)."),
    ("disli", "duz", {"pinion_y_nt": "1", "wheel_y_nt": "0"}, "Faktör YNT (çark) sıfırdan büyük olmalı (girilen: 0)."),
    ("disli", "delikli", {"wheel_bore_mm": "-5"}, "Göbek deliği (çark) en az 0 olmalı (girilen: -5)."),
    ("kayis", "govdeli", {"small_bore_mm": "-5"}, "Göbek deliği (küçük kasnak) en az 0 olmalı (girilen: -5)."),
    ("kayis", "govdeli", {"large_bore_mm": "-5"}, "Göbek deliği (büyük kasnak) en az 0 olmalı (girilen: -5)."),
    ("kayis", "govdeli", {"max_belts": "0"}, "En çok kayış sayısı 1…20 arasında bir tam sayı olmalı (girilen: 0)."),
    ("kayis", "govdeli", {"belts": "0"}, "Kayış sayısı 1…20 arasında bir tam sayı olmalı (girilen: 0)."),
    ("kayis", "disli_kayis", {"teeth": "z1 ve z2", "z1": "5", "z2": "40"},
     "Diş sayısı (küçük kasnak) 10…300 arasında bir tam sayı olmalı (girilen: 5)."),
]


@pytest.mark.parametrize("page, name, change, wanted", MESSAGES, ids=[f"{k}-{m[-1][:30]}" for k, m in enumerate(MESSAGES)])
def test_message_in_the_form(page, name, change, wanted):
    form = _form(page, name)
    raw, shown = message(page, form | (change(form) if callable(change) else change))
    assert shown.startswith(wanted), shown
    left = [word for word in FILE_WORDS.findall(shown) if word not in SYMBOLS]
    assert not left


def test_missing_fillet():
    """Yarıçapı eksik kademe: hangi sekmeye bakılacağı yazılır."""
    form = _form("mil", "siki_gecme")
    _, shown = message("mil", form | {"fillets": []})
    assert "kesitinde βk otomatik ama x = " in shown and shown.endswith("yuvarlatma yarıçapı yok. Yarıçapı “Yuvarlatma ve rapor” sekmesine ekleyin.")


def test_names_given_by_the_user_stay():
    """Kullanıcının verdiği ad, alan adına benzese de değişmez."""
    text = fd.form_words("'keys[1]' kesitinde βk en az 1 olmalı (girilen: 0,5).")
    assert text == "'keys[1]' kesitinde βk en az 1 olmalı (girilen: 0,5)."


# ------------------------------------------------------------------ alan adının gerektiği yerler

def test_command_line_and_opened_files_keep_the_field_names(tmp_path, capsys):
    data = yaml.safe_load((ROOT / "tasarim_cad.yaml").read_text(encoding="utf-8")) | {"power_kw": 0}
    path = tmp_path / "girdi.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    assert shaft_cli.main([str(path)]) == 1
    assert "Güç ('power_kw') sıfırdan büyük olmalı (girilen: 0)." in capsys.readouterr().err
    data["power_kw"] = 5
    for page, changes, wanted in (("mil", {"extra_loads": 5}, "'extra_loads' bir liste olmalı."),
                                  ("disli", {"gear_pair": {"kalite": 7}}, "'gear_pair.speed_rpm'"),
                                  ("kayis", {"belt_drive": {"type": "v", "speed_rpm": "hızlı"}}, "'belt_drive.")):
        with pytest.raises(InputError, match=re.escape(wanted)):
            PAGES[page][0].form_from_data(data | changes if page == "mil" else changes)


def test_numbers_of_the_shaft_messages_have_a_comma():
    data = yaml.safe_load((ROOT / "ara_mil.yaml").read_text(encoding="utf-8"))
    data["elements"][0]["helix_angle_deg"] = 60.5
    with pytest.raises(InputError, match=re.escape("(girilen: 60,5°)")):
        parse_input(data)
    source = (ROOT.parent / "shaft_sizing" / "input_loader.py").read_text(encoding="utf-8")
    assert ":g}" not in source
