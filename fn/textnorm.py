"""İsim aramasında harf farklarını yok sayar: "mbappe" = "Mbappé", "sukru" = "Şükrü"."""
import unicodedata

_EXTRA = str.maketrans({"ı": "i", "ø": "o", "đ": "d", "ð": "d", "ł": "l", "ß": "ss", "æ": "ae",
                        "œ": "oe", "þ": "th", "’": "'", "`": "'"})


def fold(text: str | None) -> str:
    """Küçük harfe çevirir, aksanları ve Türkçe/İskandinav vb. özel harfleri sadeleştirir."""
    if not text:
        return ""
    s = unicodedata.normalize("NFKD", text.lower().translate(_EXTRA))
    s = "".join(c for c in s if not unicodedata.combining(c)).translate(_EXTRA)
    return " ".join(s.split())
