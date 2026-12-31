"""Sayfaların ortak parçaları: oturumda saklananlar, form alanları, hesabın saklanması, dosya düğmeleri, sonucun mile aktarılması.

Bu modül bir kez yüklenir; sayfa dosyaları (mil.py, disli.py, kayis.py, civata.py) ise her çalıştırmada yeniden yürütülür.
Çizim, PDF ve STEP işlevlerini bu yüzden sayfalar verir.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from numpy.linalg import LinAlgError

from belt_sizing import form_data as kfd
from bolt_sizing import form_data as bfd
from gear_sizing import form_data as gfd
from shaft_sizing import form_data as fd
from shaft_sizing import step_worker
from shaft_sizing.fatigue import STATUS_FAIL
from shaft_sizing.form_common import DRIVES, SLOTS
from shaft_sizing.input_loader import InputError

STATE = st.session_state
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
SHAFT_PAGE, GEAR_PAGE, BELT_PAGE, BOLT_PAGE = "ui/mil.py", "ui/disli.py", "ui/kayis.py", "ui/civata.py"
TMP_PREFIX = "mil_arayuz_"
LEFTOVER_AGE_S = 2 * 24 * 3600
WARNING = "UYARI"                      # dişli, kayış ve cıvata sonuçlarında uyarının türü; öteki "NOT"
PDF_WITHOUT_MODEL = "Bu PDF'te STEP modelinin hacim ve kütlesi yok. Eklemek için “PDF + STEP üret”i kullanın."
KEYWAY = "Feder yuvası (DIN 6885)"
NO_CADQUERY = "STEP üretilemiyor: cadquery kurulu değil. Kurulum: pip install -r requirements-cad.txt"


# --------------------------------------------------------------------------- oturum

def remove_leftovers() -> None:
    """Komut penceresi kapatılınca silinemeyen, 2 günden eski arayüz klasörlerini temizler."""
    for folder in Path(tempfile.gettempdir()).glob(f"{TMP_PREFIX}*"):
        try:
            if time.time() - folder.stat().st_mtime > LEFTOVER_AGE_S:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


class PageState:
    """Bir sayfanın oturumda saklananları: page["form"] → STATE[ön ek + "form"].

    form: alanların ilk değerleri, current: ekrandaki son değerler. Sayfa değişince Streamlit alanları siler; dönüşte
    form, current'tan yeniden kurulur. rev her alanın anahtarındadır, artınca alanlar yeni değerleriyle çizilir.
    """

    def __init__(self, name: str, prefix: str, examples: Path, default: str,
                 read: Callable[[bytes], tuple[dict[str, Any], dict[str, Any]]],
                 settle: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] = lambda old, new: new):
        """name: geçici klasörün ve adsız tasarımın adı. read: dosya → (form, oturuma yazılacak ek değerler).
        settle(eski form, yeni form): yazılanlar değişince yeni form nasıl kurulur."""
        self.name, self.prefix, self.examples, self.default = name, prefix, examples, default
        self.read, self.settle = read, settle

    def key(self, name: str) -> str:
        return f"{self.prefix}{name}"

    def __getitem__(self, name: str) -> Any:
        return STATE[self.key(name)]

    def __setitem__(self, name: str, value: Any) -> None:
        STATE[self.key(name)] = value

    def get(self, name: str, default: Any = None) -> Any:
        return STATE.get(self.key(name), default)

    @property
    def folder(self) -> Path:
        """Sayfanın dosyaları; oturum klasörü bütün sayfalarda ortaktır."""
        return Path(STATE.tmp.name) / self.name

    # ------------------------------------------------------------------ form

    def set_form(self, form: dict[str, Any]) -> None:
        """Formu bütünüyle değiştirir; eski formdan değer kalmaz."""
        self["form"] = self["current"] = form
        self["rev"] = self.get("rev", 0) + 1

    def load(self, raw: bytes, stem: str) -> None:
        """Tasarım dosyasını açar. Açılamazsa InputError verir, eski form durur."""
        form, extra = self.read(raw)
        self.set_form(form)
        for name, value in extra.items():
            self[name] = value
        self["stem"] = re.sub(r"[^\w\-]+", "_", stem).strip("_")[:60] or self.name
        self["load_error"] = self["transfer"] = None

    def load_example(self, name: str) -> None:
        self.load((self.examples / f"{name}.yaml").read_bytes(), name)

    def start(self) -> bool:
        """Sayfa bu oturumda ilk kez gerekiyorsa varsayılan örneği açar ve True döndürür."""
        if self.get("rev") is not None:
            return False
        if "tmp" not in STATE:
            remove_leftovers()
            # Klasör, oturum kapanıp bu nesne silinince kendiliğinden temizlenir.
            STATE.tmp = tempfile.TemporaryDirectory(prefix=TMP_PREFIX, ignore_cleanup_errors=True)
        self["result"], self["files"], self["outdated"] = None, {}, False
        self["upload_rev"] = 0
        self["example"] = self["chosen"] = self.default
        self.load_example(self.default)
        return True

    def enter(self) -> None:
        """Sayfanın her çalıştırmasının başında: başka sayfadan dönülmüşse form son yazılanlarla yeniden kurulur."""
        if not self.start() and STATE.get("page") != self.name:
            self.set_form(self.settle(self["form"], self["current"]))
            self["upload_rev"] += 1
            self["load_error"] = None
            self["example"] = self["chosen"]
        STATE.page = self.name

    # ------------------------------------------------------------------ düğme ve alanların tepkileri

    def on_example(self) -> None:
        if self["example"] is None:
            return
        self.load_example(self["example"])
        self["upload_rev"] += 1             # yükleme kutusundaki eski dosya adını da temizle

    def on_upload(self) -> None:
        file = self.get(f"upload_{self['upload_rev']}")
        self["load_error"] = None
        if file is None:
            return
        try:
            # Sınırı aşan dosyayı belleğe kopyalamadan reddet
            raw = file.getvalue() if file.size <= fd.MAX_YAML_BYTES else bytes(fd.MAX_YAML_BYTES + 1)
            self.load(raw, Path(file.name).stem)
            self["example"] = None
        except InputError as exc:
            self["load_error"] = str(exc)

    def on_edit(self, field: str) -> None:
        """Yazılan değer hemen saklanır: form yeniden çizilmeden başka sayfaya geçilirse de kaybolmaz."""
        self["load_error"] = self["transfer"] = None
        if (key := self.key(f"{field}_{self['rev']}")) not in STATE:
            return
        value = STATE[key]
        if isinstance(value, dict) and "edited_rows" in value:
            value = edited_rows(self["form"][field], value)
        self["current"] = self["current"] | {field: value}

    # ------------------------------------------------------------------ sonuç

    def discard_results(self) -> None:
        """Bu sayfanın eski girdisinden kalan sonuçları ve dosyaları siler."""
        self["outdated"] = self["outdated"] or bool(self["files"])
        self["result"], self["files"] = None, {}
        shutil.rmtree(self.folder, ignore_errors=True)

    def compute(self, data: dict[str, Any], extra: Any, run: Callable[[Path, str], dict[str, Any]]) -> dict[str, Any]:
        """Güncel girdinin sonucu; girdi değişmediyse saklanan. run(klasör, dosya adı) hesabı yapıp sonuçları döndürür."""
        text = json.dumps([data, extra, self["stem"]], sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if self["result"] is not None and self["result"]["digest"] == digest:
            return self["result"]
        self.discard_results()
        folder = self.folder / digest[:16]
        self["result"] = {"digest": digest, "data": data, "folder": folder, "stem": self["stem"], **run(folder, self["stem"])}
        return self["result"]

    def current_file(self, kind: str) -> dict[str, Any] | None:
        item = self["files"].get(kind)
        return item if item is not None and item["digest"] == self["result"]["digest"] else None

    def model(self) -> Any:
        """Güncel girdiyle üretilmiş STEP modeli; yoksa None."""
        step = self.current_file("step")
        return step["model"] if step else None


def _read_shaft(raw: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    data, had_catalog = fd.strip_catalog(fd.read_yaml(raw))
    return fd.form_from_data(data), {"catalog_ignored": had_catalog}


def _settle_shaft(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Eleman türü değiştiyse adı değiştirilmemiş bağlantılar yeni türün adını alır."""
    return fd.change_kinds(old, new) if fd.form_kinds(old) != fd.form_kinds(new) else new


SHAFT = PageState("mil", "", EXAMPLES, "tasarim_cad", _read_shaft, _settle_shaft)
GEAR = PageState("disli", "disli_", EXAMPLES / "disli", "delikli", lambda raw: (gfd.form_from_data(fd.read_yaml(raw)), {}))
BELT = PageState("kayis", "kayis_", EXAMPLES / "kayis", "govdeli", lambda raw: (kfd.form_from_data(fd.read_yaml(raw)), {}))
BOLT = PageState("civata", "civata_", EXAMPLES / "civata", "kapak", lambda raw: (bfd.form_from_data(fd.read_yaml(raw)), {}))


# --------------------------------------------------------------------------- form

def edited_rows(rows: list[dict[str, Any]], edits: dict[str, Any]) -> list[dict[str, Any]]:
    """Tablonun ilk satırlarına, tablo alanının bildirdiği değişiklikler uygulanmış hali."""
    changes = {int(i): change for i, change in edits["edited_rows"].items()}
    result = [dict(row) | changes.get(i, {}) for i, row in enumerate(rows)]
    result = [row for i, row in enumerate(result) if i not in edits["deleted_rows"]]
    return result + [dict(row) for row in edits["added_rows"]]


class Form:
    """Alanları çizer ve güncel değerleri `values` içinde toplar."""

    def __init__(self, page: PageState):
        self.page, self.base, self.values = page, page["form"], {}

    def key(self, field: str) -> str:
        return self.page.key(f"{field}_{self.page['rev']}")

    def _common(self, field: str) -> dict[str, Any]:
        return {"key": self.key(field), "on_change": self.page.on_edit, "args": (field,)}

    @staticmethod
    def shown(value: Any) -> str:
        """Dosyadan gelen sayının ya da yazılmış metnin alandaki hali."""
        return value if isinstance(value, str) else fd.number_text(value)

    def keep(self, *fields: str) -> None:
        """Ekranda olmayan alanlar: değerleri saklanır."""
        for field in fields:
            self.values[field] = self.base[field]

    def keep_last(self, *fields: str) -> None:
        """Bir seçim ya da yazılan bir değer yüzünden gizlenen alanlar: son yazılan, alan geri geldiğinde de durur."""
        for field in fields:
            if (key := self.key(field)) in STATE:        # alan bir önceki çizimde ekrandaydı
                # Tablo yalnız değişikliklerini bildirir; satırları on_edit'in sakladığıdır. Değişiklikler burada uygulansaydı,
                # yarıda kesilen bir çizimden sonra aynı satırlar ikinci kez eklenir ya da silinirdi.
                value = STATE[key]
                self.base[field] = self.page["current"][field] if isinstance(value, dict) else value
            self.values[field] = self.base[field]

    def number(self, box, field: str, label: str, disabled: bool = False, hint: str | None = None) -> str:
        """Metin alanı: tarayıcının sayı alanı virgülü dile göre yutuyor. Yazılanı form_to_data okur. hint: boşken geçerli
        olan değer."""
        base = self.shown(self.base[field])
        text = box.text_input(label, value=base, disabled=disabled, placeholder=hint, **self._common(field))
        self.values[field] = text
        if text != base and not disabled:
            grouping_note(box, [text])
        return text

    def text(self, box, field: str, label: str, disabled: bool = False) -> None:
        self.values[field] = box.text_input(label, value=self.base[field], disabled=disabled, **self._common(field))

    def area(self, box, field: str, label: str) -> None:
        self.values[field] = box.text_area(label, value=self.base[field], height=150, **self._common(field))

    def toggle(self, box, field: str, label: str, disabled: bool = False) -> bool:
        self.values[field] = box.toggle(label, value=self.base[field], disabled=disabled, **self._common(field))
        return self.values[field]

    def select(self, box, field: str, label: str, options: list[str], disabled: bool = False) -> str | None:
        value = self.base[field]
        self.values[field] = box.selectbox(label, options, index=options.index(value) if value else None,
                                           placeholder="Seçin", disabled=disabled, **self._common(field))
        return self.values[field]

    def table(self, box, field: str, columns: dict[str, str], disabled: bool) -> None:
        """columns: sütun → başlık. Sayılar da metin sütunundadır; sayı sütunu virgüllü yazımı bozuyor."""
        base = [{c: v if c in fd.TEXT_COLUMNS or v is None else self.shown(v) for c, v in row.items()}
                for row in self.base[field]]
        config = {c: st.column_config.TextColumn(title, alignment="left" if c in fd.TEXT_COLUMNS else "right")
                  for c, title in columns.items()}
        edited = box.data_editor(pd.DataFrame(base, columns=list(columns), dtype="string"), column_config=config,
                                 num_rows="dynamic", hide_index=True, disabled=disabled, width="stretch",
                                 placeholder="–", **self._common(field))
        self.values[field] = [{c: None if pd.isna(v) else v for c, v in row.items()}
                              for row in edited.to_dict("records")]
        if not disabled:
            known = {v for row in base for v in row.values()}
            grouping_note(box, [v for row in self.values[field] for c, v in row.items()
                                if c not in fd.TEXT_COLUMNS and v not in known])


def grouping_note(box, texts: list[str]) -> None:
    """Yeni yazılan "20.000" binlik sanılabilir; 20 olarak okunduğunu alanın altında bildirir."""
    for text in filter(fd.looks_grouped, texts):
        value = fd.number_text(fd.parse_number(text, ""))
        whole = re.sub("[.,]", "", text.strip())
        box.markdown(f":small[:orange[“{text.strip()}”, {value} olarak okundu. Binlik ayırıcı yazmayın ({whole}).]]")


def render_inputs(page: PageState, render_form: Callable[[Form], None]) -> tuple[dict[str, Any], Any]:
    """Soldaki panel: örnekler, dosya açma, form. (formun değerleri, kaydetme düğmesinin yeri) döndürür."""
    with st.sidebar:
        st.subheader("Girdiler")
        st.caption("Ondalık ayırıcı virgül ya da noktadır (7,5 = 7.5). Binlik ayırıcı yazmayın.")
        page["chosen"] = st.selectbox("Örnek", sorted(p.stem for p in page.examples.glob("*.yaml")), key=page.key("example"),
                                      on_change=page.on_example, index=None, placeholder="Örnek seçin")
        st.file_uploader("Kayıtlı tasarımı aç (.yaml)", type=["yaml", "yml"], key=page.key(f"upload_{page['upload_rev']}"),
                         on_change=page.on_upload, help="En fazla 1 MB, UTF-8 kodlamalı tasarım dosyası.")
        save_slot = st.container()
        form = Form(page)
        render_form(form)
        page["current"] = form.values
    return form.values, save_slot


def render_choice(f: Form, box, choice: str, label: str, options: dict[str, tuple[str, ...]]) -> None:
    """Seçim ve yalnız seçilenin alanı. options: seçim → (form alanı, alanın başlığı[, boşken geçerli olan])."""
    chosen = f.select(box, choice, label, list(options))
    for option, (field, title, *hint) in options.items():
        if option == chosen:
            f.number(box, field, title, hint=hint[0] if hint else None)
        else:
            f.keep_last(field)


def render_bore(f: Form, box, bore: str, keyway: str) -> None:
    """Göbek deliği ve feder yuvası. Deliksizken yuva kapalı ve pasif görünür; seçim, delik girilince geri gelir."""
    if fd.is_positive(f.number(box, bore, "Göbek deliği [mm]", hint="deliksiz")):
        f.toggle(box, keyway, KEYWAY)
    else:
        f.keep_last(keyway)
        box.toggle(KEYWAY, value=False, disabled=True, key=f.key(f"{keyway}_off"))


def render_report_fields(f: Form) -> None:
    f.text(st, "project", "Proje adı")
    f.text(st, "author", "Hazırlayan")
    st.caption("PDF raporunun kapağında yazılır.")


# --------------------------------------------------------------------------- iletiler ve dosyalar

def load_error_shown(page: PageState) -> bool:
    """Açılamayan dosyanın hatası; varsa sonuç gösterilmez."""
    if not page["load_error"]:
        return False
    st.error(f"Tasarım dosyası açılamadı. {page['load_error']}")
    st.caption("Soldaki form önceki girdiyi gösteriyor. Dosyayı düzeltip yeniden açın, dosyayı kaldırın "
               "ya da bir örnek seçin.")
    return True


def show_failure(page: PageState, exc: Exception, words: Callable[[str], str]) -> None:
    """Hesabın durduğu girdi: hata yazılır, eski sonuç ve dosyalar silinir. words: iletiyi formun sözlerine çevirir.
    LinAlgError da ValueError'dur ama iletisi kütüphanenin İngilizce yazısıdır."""
    page.discard_results()
    known = isinstance(exc, ValueError) and not isinstance(exc, LinAlgError)         # InputError, DesignError
    st.error(f"Girdi hatası: {words(str(exc))}" if known
             else f"Hesap beklenmeyen bir hatayla durdu ({type(exc).__name__}). Girdileri kontrol edin.")


def save_button(page: PageState, slot, content: bytes) -> None:
    slot.download_button("Tasarımı kaydet", content, f"{page['result']['stem']}.yaml", "application/yaml",
                         key=page.key("get_yaml"), on_click="ignore", width="stretch")


def overall_box(status: str, warn: bool = False) -> None:
    (st.error if status.startswith(STATUS_FAIL) else st.warning if warn else st.success)(f"### GENEL SONUÇ: {status}")


def render_files(page: PageState, write_step: Callable[[], Any] | None, write_pdf: Callable[[Any], Path], reason: str | None = None,
                 step_text: Callable[[Any], str] = str, pdf_text: str = "") -> None:
    """PDF ve STEP düğmeleri. write_step() modeli, write_pdf(model ya da None) dosya yolunu döndürür; step_text(model)
    indirme düğmesinin, pdf_text modelsiz PDF'in altındaki yazıdır. reason: STEP'in üretilememe nedeni.
    write_step None: sayfanın STEP modeli yoktur, yalnız PDF düğmeleri çizilir."""
    if write_step is not None and not step_worker.cadquery_available():
        reason = NO_CADQUERY

    def make_step() -> None:
        page["files"].pop("step", None)
        model = write_step()
        page["files"]["step"] = {"digest": page["result"]["digest"], "path": model.path, "model": model}

    def make_pdf() -> None:
        page["files"].pop("pdf", None)
        model = page.model()
        page["files"]["pdf"] = {"digest": page["result"]["digest"], "path": write_pdf(model), "model": model}

    jobs: list = []
    if write_step is None:
        pdf, download = st.columns(2)
        if pdf.button("PDF üret", key=page.key("make_pdf"), type="primary", width="stretch"):
            jobs = [make_pdf]
    else:
        both, pdf, step = st.columns(3)
        if both.button("PDF + STEP üret", key=page.key("make_both"), type="primary", disabled=reason is not None, width="stretch"):
            jobs = [make_step, make_pdf]
        if pdf.button("PDF üret", key=page.key("make_pdf"), width="stretch"):
            jobs = [make_pdf]
        if step.button("STEP üret", key=page.key("make_step"), disabled=reason is not None, width="stretch"):
            jobs = [make_step]
    if reason is not None:
        st.caption(reason)

    if jobs:
        page["outdated"] = False
        try:
            with st.spinner("Dosyalar hazırlanıyor…"):
                for job in jobs:
                    job()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Dosya üretilirken beklenmeyen bir hata oluştu ({type(exc).__name__}).")

    pdf_file, step_file = page.current_file("pdf"), page.current_file("step")
    if page["outdated"]:
        st.info("Girdi değişti; önceki PDF dosyası geçersiz. Dosyayı yeniden üretin." if write_step is None else
                "Girdi değişti; önceki PDF ve STEP dosyaları geçersiz. Dosyaları yeniden üretin.")
    if write_step is not None:
        _, download, step = st.columns(3)
    if pdf_file:
        download.download_button("PDF indir", pdf_file["path"].read_bytes(), pdf_file["path"].name, "application/pdf",
                                 key=page.key("get_pdf"), width="stretch", on_click="ignore")
        if pdf_file["model"] is None and pdf_text:
            download.caption(pdf_text)
    if step_file:
        step.download_button("STEP indir", step_file["path"].read_bytes(), step_file["path"].name, "model/step",
                             key=page.key("get_step"), width="stretch", on_click="ignore")
        step.caption(step_text(step_file["model"]))


# --------------------------------------------------------------------------- mile aktarma

@dataclass(frozen=True)
class Transfer:
    """Bir sayfanın sonucunu mil formuna yazan işlevler ve kutunun yazıları. i: aktarılan parça (0 döndüren, 1 döndürülen),
    slot: mildeki eleman (0 ya da 1)."""
    field: str                           # parçayı seçen alanın adı
    label: str
    titles: tuple[str, str]
    assumption: str
    values: Callable[[int], dict[str, Any]]                                          # (i)
    preview: Callable[[dict[str, Any], int, int], str]                               # (values, i, slot)
    written: Callable[[dict[str, Any], dict[str, Any], int, int], str]               # (eski mil formu, values, i, slot)
    place: Callable[[dict[str, Any], int, dict[str, Any], bool], dict[str, Any]]     # (mil formu, slot, values, mili döndürür mü)


def remembered(page: PageState, box, name: str, label: str, options: tuple[str, ...]) -> int:
    """Sayfa değişince de duran seçim; seçilenin sırasını döndürür."""
    key = page.key(name)
    if key not in STATE:
        STATE[key] = page.get(f"{name}_kept", options[0])
    page[f"{name}_kept"] = chosen = box.selectbox(label, options, key=key)
    return options.index(chosen)


def render_transfer(page: PageState, transfer: Transfer, reason: str | None) -> None:
    """"Mile aktar" kutusu. reason: aktarılacak değer yoksa nedeni."""
    with st.container(border=True):
        st.markdown("**Mile aktar**")
        a, b, c = st.columns(3, vertical_alignment="bottom")
        i = remembered(page, a, transfer.field, transfer.label, transfer.titles)
        slot = remembered(page, b, "transfer_slot", "Mildeki yeri", SLOTS)
        pressed = c.button("Mile aktar", key=page.key("send"), disabled=reason is not None, width="stretch")
        if reason is not None:
            st.caption(reason)
            return
        values = transfer.values(i)
        st.caption(f"{plain(transfer.preview(values, i, slot))} {transfer.assumption}")
    if pressed:
        SHAFT.start()                        # mil sayfası hiç açılmadıysa varsayılan örnek üzerine yazılır
        before = SHAFT["current"]
        SHAFT.set_form(transfer.place(before, slot, values, DRIVES[i]))
        SHAFT["transfer"] = {"text": transfer.written(before, values, i, slot), "before": before}
        SHAFT["load_error"] = None
        st.switch_page(SHAFT_PAGE)


# --------------------------------------------------------------------------- sonuç ekranı

def render_numbers(widths: list[float], titles: tuple[str, ...], cells: tuple[tuple[str, str], ...] | None) -> None:
    """Üst sayılar. cells: (sayı, altındaki yazı), sonuç yoksa None; widths: sütunların oranları."""
    for box, title, (value, caption) in zip(st.columns(widths), titles, cells or [("–", "")] * len(titles)):
        box.metric(title, value)
        if caption:
            box.caption(caption)


def count_cell(notices: list[tuple[str, str]]) -> tuple[str, str]:
    """"Uyarı sayısı" ve altındaki not sayısı. notices: (tür, metin)."""
    warnings = sum(kind == WARNING for kind, _ in notices)
    return str(warnings), f"ayrıca {len(notices) - warnings} not"


def render_notices(notices: list[tuple[str, str]]) -> None:
    if not notices:
        st.info("Uyarı yok.")
    for kind, text in notices:
        (st.warning if kind == WARNING else st.info)(f"**{kind}:** {plain(text)}")


def render_sections(sections: list[tuple[str, Callable]], assumptions: list[str], words: Callable[[str], str] = str) -> None:
    """Hesap adımları, her bölüm ayrı açılır kutuda; sonda varsayımlar. words: dosya yazımını formun sözlerine çevirir."""
    for k, (title, write) in enumerate(sections):
        with st.expander(f"{k + 1}\\. {title}", expanded=k == 0):
            st.code(words(report_text(write)), language=None)
    with st.expander("Varsayımlar"):
        st.markdown("\n".join(f"- {plain(words(line))}" for line in assumptions))


def plain(text: str) -> str:
    """Biçimsiz metin: '2. dişli …' liste, addaki $ ya da * işareti formül ya da vurgu sayılmasın."""
    return re.sub(r"^(\d+)\.", r"\1\\.", re.sub(r"([\\`*$~\[\]])", r"\\\1", text))


def report_text(print_function, *args, **kwargs) -> str:
    lines: list[str] = []
    print_function(*args, out=lines.append, **kwargs)
    return "\n".join(lines).strip("\n")


def show_images(images: list[tuple[str, Path]]) -> None:
    for caption, path in images:
        st.image(path.read_bytes(), caption=caption, width="stretch", alt=caption)


def show_table(columns: list[str] | tuple[str, ...], rows: list[list[str]], **kwargs) -> None:
    st.dataframe(pd.DataFrame(rows, columns=list(columns)), hide_index=True, **kwargs)
