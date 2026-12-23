"""Kaynağın kopyaladığı transfer satırlarında oyuncunun o sezon gerçekte hangi takımda olduğu.

API-Football bazen sezon başında transfer olan oyuncunun bütün sezon istatistiğini eski (ya da
yeni) takımına da yazıyor: iki takım satırı neredeyse aynı (bkz. derive._same_stats). Kopyanın
hangisi olduğu satırlardan anlaşılmıyor; dakikası 1-2 dk fazla olan bile kopya olabiliyor
(ör. Koopmeiners 2024/25: Juventus 1996 dk, Atalanta kopyası 1997 dk).

Çözüm: oyuncunun transfer geçmişi (API-Football `transfers?player=`, oyuncu başına 1 istek).
Oyuncunun sezonun ortasına yakın bir tarihte (REFERENCE) hangi kulüpte olduğu bulunur;
iki satırdan o kulübünki kalır. Kiralıklar da transfer kaydıdır (kiralandığı kulüp sayılır).
Gerçekten iki takımda ayrı dönem oynayanların satırları farklı olduğu için bu kurala girmez,
ikisi de kalır ve toplanır.
"""
from datetime import date


def reference_date(season_year: int, calendar_year: bool) -> str:
    """Sezonun o kulüpte geçtiği kabul edilen gün: yaz transfer dönemi kapandıktan sonrası."""
    return f"{season_year}-06-15" if calendar_year else f"{season_year}-10-01"


def club_on(body: dict | None, on: str) -> str | None:
    """`transfers` cevabından oyuncunun `on` tarihindeki kulübünün kaynak no'su (bilinmiyorsa None)."""
    best: tuple[str, str] | None = None
    for item in (body or {}).get("response") or []:
        for t in item.get("transfers") or []:
            d = (t.get("date") or "")[:10]
            club = ((t.get("teams") or {}).get("in") or {}).get("id")
            try:
                date.fromisoformat(d)
            except ValueError:
                continue
            if club and d <= on and (best is None or d >= best[0]):
                best = (d, str(club))
    return best[1] if best else None
