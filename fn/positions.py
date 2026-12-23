"""7 mevki: Kaleci, Stoper, Bek, Defansif OS, Merkez OS, Kanat, Santrafor.

API-Football oyuncu verisinde mevki sadece 4 grup (Kaleci/Defans/Orta saha/Forvet). Ayrıntılı mevki
başka yerden bulunur; ilk bulunan geçerlidir (`position_source`):
  1. "season"   Açık Transfermarkt veri seti: oyuncunun O SEZON ilk 11'de en çok başladığı mevki
                (en az MIN_STARTS maç). Aynı oyuncu bir sezon bek, öbür sezon kanat olabilir.
  2. "lineup"   API-Football maç kadroları: dizilişteki yeri (en az MIN_LINEUPS maç).
  3. "profile"  Veri setindeki genel (asıl) mevkisi.
  4. "group"    Hiçbiri yoksa 4'lü grup kalır (ör. "Defans"). Mevkisi tahmin edilmez; yüzdeliği
                grubunun tamamına (stoper + bek) göre hesaplanır.

Veri seti: fn/data/positions.csv.gz (50 bin oyuncu; tools/mevki_dosyasi.py üretir). Eşleştirme arama
tablosu her yenilendiğinde baştan yapılır, yani yeni gelen oyuncular da kendiliğinden eşleşir.
Oyuncu eşleştirme: doğum tarihi aynı + ad uyumlu; doğum tarihi tutmuyorsa ad birebir aynı + doğum
tarihi en fazla 1 yıl farklı + aynı 4'lü grup (en fazla 1 ay farklıysa grup aranmaz, kaynaklar
oyuncuyu farklı gruba yazabiliyor: Tyler Dibling birinde orta saha, öbüründe kanat).
"""
import csv
import gzip
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from fn.textnorm import fold

DETAIL_TO_GROUP = {
    "Kaleci": "Kaleci", "Stoper": "Defans", "Bek": "Defans", "Defansif OS": "Orta saha",
    "Merkez OS": "Orta saha", "Kanat": "Forvet", "Santrafor": "Forvet",
}
DETAILS = list(DETAIL_TO_GROUP)
GROUPS = ["Kaleci", "Defans", "Orta saha", "Forvet"]

MIN_STARTS = 5      # veri setinde sezon mevkisi için en az ilk 11 maçı
MIN_LINEUPS = 2     # API-Football kadrolarında en az maç
SOURCES = {
    "season": "o sezon ilk 11'de en çok oynadığı yer", "lineup": "maç kadrolarındaki dizilişi",
    "profile": "genel mevkisi", "group": "ayrıntılı mevkisi henüz bilinmiyor",
}

DATA_FILE = Path(__file__).resolve().parent / "data" / "positions.csv.gz"
FIELDS = ["tm_id", "name", "birth_date", "position", "foot", "height_cm", "seasons"]

_TM = {
    "Goalkeeper": "Kaleci", "Centre-Back": "Stoper", "Sweeper": "Stoper", "Left-Back": "Bek",
    "Right-Back": "Bek", "Defensive Midfield": "Defansif OS", "Central Midfield": "Merkez OS",
    "Attacking Midfield": "Merkez OS", "Left Midfield": "Kanat", "Right Midfield": "Kanat",
    "Left Winger": "Kanat", "Right Winger": "Kanat", "Second Striker": "Santrafor",
    "Centre-Forward": "Santrafor",
}
FEET = {"left": "Sol", "right": "Sağ", "both": "İki ayak"}


def group_of(position: str | None) -> str | None:
    """7 mevkiden ya da 4 gruptan birinin grubu."""
    return DETAIL_TO_GROUP.get(position or "", position if position in GROUPS else None)


def members(position: str) -> list[str]:
    """Filtrede seçilen mevkinin kapsadığı değerler: "Defans" -> Defans, Stoper, Bek."""
    return [position] + [d for d, g in DETAIL_TO_GROUP.items() if g == position and d != position]


def pool_key(position: str | None) -> list[str | None]:
    """Bu mevkideki oyuncunun kıyaslandığı havuzdaki mevkiler. Ayrıntısı bilinen oyuncu kendi
    mevkisiyle, bilinmeyen ("Defans") grubunun tamamıyla kıyaslanır."""
    return members(position) if position in GROUPS else [position]


def from_transfermarkt(name: str | None, formation: str | None = None, main: str | None = None) -> str | None:
    """Veri setindeki mevki adı -> 7 mevki. Üçlü/beşli savunmada kenar orta saha = kanat bek -> Bek."""
    pos = _TM.get((name or "").strip())
    if name in ("Left Midfield", "Right Midfield"):
        if formation and formation[0] in "35":
            return "Bek"
        if not formation and main == "Bek":
            return "Bek"
    return pos


# ---------------------------------------------------------------- API-Football dizilişi

def from_grid(formation: str | None, grid: str | None) -> str | None:
    """Diziliş ("4-2-3-1") ve oyuncunun yeri ("satır:sütun", 1:1 = kaleci) -> 7 mevki."""
    try:
        lines = [int(x) for x in formation.split("-")]
        row, col = (int(x) for x in grid.split(":"))
    except (AttributeError, ValueError):
        return None
    if row == 1:
        return "Kaleci"
    i = row - 2
    if sum(lines) != 10 or len(lines) < 3 or not 0 <= i < len(lines) or not 1 <= col <= lines[i]:
        return None
    n = lines[i]
    edge = col in (1, n)
    back = lines[0]
    if i == 0:
        return "Bek" if edge and n >= 4 else "Stoper"
    if i == len(lines) - 1:
        return "Kanat" if edge and n >= 3 else "Santrafor"
    first = i == 1
    if edge and n >= 4:
        return "Bek" if back == 3 else "Kanat"
    if edge and n == 3 and not first:
        return "Kanat"
    if first:
        if n <= 2 and len(lines) > 3:       # 4-2-3-1, 4-1-4-1: savunmanın önündeki(ler)
            return "Defansif OS"
        if n % 2 and col == (n + 1) // 2:   # 4-3-3, 3-5-2: ortadaki
            return "Defansif OS"
    return "Merkez OS"


def lineup_counts(bodies) -> dict[str, Counter]:
    """API-Football `fixtures/lineups` cevapları -> {oyuncunun kaynak no'su: {mevki: maç}}."""
    out: dict[str, Counter] = defaultdict(Counter)
    for body in bodies:
        for side in body.get("response") or []:
            for entry in side.get("startXI") or []:
                p = entry.get("player") or {}
                pos = from_grid(side.get("formation"), p.get("grid"))
                if pos and p.get("id"):
                    out[str(p["id"])][pos] += 1
    return out


# ---------------------------------------------------------------- veri seti ve eşleştirme

@dataclass(frozen=True)
class Known:
    tm_id: str
    name: str
    birth_date: str
    position: str | None
    foot: str | None
    seasons: str
    tokens: frozenset
    last: str          # soyadı (son kelime)

    def starts(self, season_key: str) -> Counter:
        for part in self.seasons.split(";"):
            key, _, items = part.partition(":")
            if key == season_key:
                return Counter({k: int(n) for k, n in (x.split("=") for x in items.split(","))})
        return Counter()


def _tokens(*names: str | None) -> list[str]:
    text = " ".join(n for n in names if n).replace("&apos;", "'")
    for ch in "-'.":
        text = text.replace(ch, " ")
    return [t for t in fold(text).split() if len(t) > 1]


@lru_cache(maxsize=1)
def dataset() -> tuple[dict[str, list[Known]], dict[str, list[Known]]]:
    """(doğum tarihi -> oyuncular, ad -> oyuncular)"""
    by_birth, by_name = defaultdict(list), defaultdict(list)
    if not DATA_FILE.exists():
        return by_birth, by_name
    with gzip.open(DATA_FILE, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            toks = _tokens(r["name"])
            if not toks:
                continue
            k = Known(r["tm_id"], r["name"], r["birth_date"], r["position"] or None, FEET.get(r["foot"]),
                      r["seasons"], frozenset(toks), toks[-1])
            if k.birth_date:
                by_birth[k.birth_date].append(k)
            by_name[" ".join(toks)].append(k)
    return by_birth, by_name


def _score(k: Known, short: list[str], full: list[str], group: str | None) -> float:
    """Doğum tarihi aynı olan adayın ad uyumu (0 = uymuyor)."""
    mine = set(short) | set(full)
    kgroup = group_of(k.position)
    if group and kgroup and (group == "Kaleci") != (kgroup == "Kaleci"):
        return 0          # kaleci / saha oyuncusu karışmaz
    shared = len(mine & k.tokens) / min(len(mine), len(k.tokens)) if mine else 0
    if shared == 1 and len(k.tokens) > 1:
        return 3
    surname = short[-1] if short else ""
    if k.last in mine and (surname in k.tokens or shared >= 0.5 and k.last == (full or short)[-1]):
        return 2 + shared
    # Farklı yazım (Dzhikiya / Dzhikia): soyadı çok benzer ve aynı grup
    if group == kgroup and surname and SequenceMatcher(None, surname, k.last).ratio() >= 0.8:
        return 1 + shared
    if group == kgroup and shared == 1:   # tek adla bilinenler (ör. Rodrygo)
        return 1
    return 0


def match(name: str, first: str | None, last: str | None, birth: str | None, group: str | None) -> Known | None:
    by_birth, by_name = dataset()
    short, full = _tokens(name), _tokens(first, last)
    if birth:
        scored = sorted(((_score(k, short, full, group), k) for k in by_birth.get(birth, [])),
                        key=lambda x: -x[0])
        if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[1][0] < scored[0][0]):
            return scored[0][1]
    # Doğum tarihi kaynaklarda farklı yazılmış olabilir
    keys = {" ".join(short), " ".join(full)}
    if first and last and _tokens(first) and _tokens(last):
        keys.add(f"{_tokens(first)[0]} {_tokens(last)[0]}")
        close_keys = keys | {f"{_tokens(first)[0]} {_tokens(last)[-1]}"}     # Giraud-Hutchinson / Hutchinson
    else:
        close_keys = keys

    def same(k: Known, key: str) -> bool:
        days = abs((date.fromisoformat(k.birth_date) - date.fromisoformat(birth)).days)
        kgroup = group_of(k.position)
        return (key in keys and days <= 366 and kgroup == group
                or days <= 31 and (kgroup == "Kaleci") == (group == "Kaleci"))
    near = {k.tm_id: k for key in close_keys if " " in key for k in by_name.get(key, [])
            if birth and k.birth_date and group and same(k, key)}
    return next(iter(near.values())) if len(near) == 1 else None


def _top(counts: Counter, prefer: str | None) -> str:
    best = max(counts.values())
    tied = [p for p, n in counts.items() if n == best]
    return prefer if prefer in tied else tied[0]


def resolve(known: Known | None, lineups: Counter | None, group: str | None, year: int,
            calendar_year: bool) -> tuple[str | None, str | None, str | None]:
    """(mevki, kaynağı, döküm). Döküm ör. "Bek 21, Kanat 6"."""
    prefer = known.position if known else None
    if known:
        starts = known.starts(f"{'C' if calendar_year else 'E'}{year}")
        if sum(starts.values()) >= MIN_STARTS:
            return _top(starts, prefer), "season", _text(starts)
    if lineups and sum(lineups.values()) >= MIN_LINEUPS:
        return _top(lineups, prefer), "lineup", _text(lineups)
    if prefer:
        return prefer, "profile", None
    if group == "Kaleci":
        return "Kaleci", "profile", None
    return (group, "group", None) if group else (None, None, None)


def _text(counts: Counter) -> str:
    return ", ".join(f"{p} {n}" for p, n in counts.most_common())
