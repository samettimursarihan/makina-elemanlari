"""Hesabın iletilerindeki dosya yazımının formun sözlerine çevrilmesi. Bütün sayfalar için ortaktır; her formun kendi
sözleri ve yerleri form_data modülündedir. Tasarım dosyasını açarken ve komut satırında iletiler olduğu gibi kalır."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

_PATH = r"'([a-z]\w*(?:\.\w+|\[\d+\])*)'"                        # 'press_fits[1].hub_outer_mm', 'keys.1.hub_width_mm'
_NOTE = re.compile(rf" \({_PATH}(?:(?:, |: )([^()]+))?\)( \()?")   # parantezdeki yol, varsa değeri ve ardındaki parantez
_INDEX = re.compile(r"(\w+)(?:\[(\d+)\]|\.(\d+)(?=\.|$))")


def in_form_words(text: str, words: Mapping[str, str], place: Callable[[str, int], str | None],
                  symbols: Mapping[str, str] | None = None) -> str:
    """İleti, dosyadaki alan adları yerine formdaki karşılıklarıyla.

    words: iletideki parça → karşılığı; önce bunlar değişir. Kalan "('alan.yolu')" parantezleri silinir: yolda liste sırası
    varsa yerine place(listenin adı, sıra) yazılır (None: yer yazılmaz), parantezdeki değer kalır. symbols: sırasız yol →
    parantezin önüne yazılan simge.
    """
    for old, new in words.items():
        text = text.replace(old, new)

    def note(match: re.Match[str]) -> str:
        path, value, more = match.groups()
        index = _INDEX.search(path)
        where = place(index[1], int(index[2] or index[3])) if index else None
        symbol = (symbols or {}).get(re.sub(r"\[\d+\]", "", path))
        inside = ", ".join(filter(None, (where, value)))
        if more:                                                 # ardındaki parantezle birleşir
            closing = f" ({inside}, " if inside else more
        else:
            closing = f" ({inside})" if inside else ""
        return (f" {symbol}" if symbol else "") + closing
    return _NOTE.sub(note, text)
