"""Uyum puanı: kadro kurucuda seçilen 11 oyuncu birbirine ne kadar uyuyor (0-100).

Yöntem (ayrıntı: Hakkında sayfası):
  * Kullanıcı sadece diziliş seçip 11 oyuncu dizer. Kadronun topla ve topsuz hangi şemaya döndüğünü
    sistem bulur: 10 toplu + 10 topsuz şemanın her birinde oyuncular görevlere dağıtılır, en yüksek
    puan veren toplu ve topsuz şema sayılır. Başka yol varken kimse uygunluğu 0 olan göreve yazılmaz.
  * Her rolün her göreve uygunluğu 100 / 75 / 50 / 20 / 0 (FIT_IN, FIT_OUT). Bazı rozetler ilgili
    görevde uygunluğu bir basamak artırır (0 olan 0 kalır).
  * Şema puanı = 11 oyuncunun uygunluk ortalaması − zayıf görev kesintileri. Kesinti oyuncu başına
    değil, sınır aşılınca bir kez uygulanır (PENALTIES).
  * Uyum puanı = toplu %30 + topsuz %30 + mevki %25 + takım rozetleri (en fazla 15 puan).
  * Oyuncunun kalitesi (overall) puana girmez: bu puan "iyi oyuncular mı" değil "birbirini
    tamamlıyorlar mı" sorusunu cevaplar.

Roller fn/roles.py'den gelir. Rolü olmayan oyuncu varsa (ör. ölçümü olmayan kaleci, fn/keepers.py) puan verilmez.
Ekrandaki anahtarı fn/features.py içindeki "fit".
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from fn import roles
from fn.positions import DETAILS
from fn.roles import BY_BADGE, BY_ROLE

SHARES = dict(toplu=30, topsuz=30, mevki=25, rozet=15)
LEVELS = (0, 20, 50, 75, 100)
# (uygunluk, en az kaç oyuncu, kesilen puan). Sınır aşılınca bir kez kesilir.
PENALTIES = ((50, 4, 5), (20, 4, 10), (0, 2, 15))
# Ham toplam -> ekrandaki puan: ilki ve altı 0, ikincisi ve üstü 100. Mevkisine göre rastgele
# dizilen gerçek kadroların ham toplamı 72-85 arasında kaldığı için aralık genişletildi.
SCALE = (65, 95)


@dataclass(frozen=True)
class Place:
    """Şemadaki bir görev yeri."""
    key: str
    name: str
    description: str


PLACES_IN = [
    Place("ST", "Arka orta", "Topu geriden çıkaran, arkada kalan stoper."),
    Place("AK", "Arka kenar", "Üçlü arka hattın kenarı."),
    Place("GB", "Geniş bek", "Dörtlü hatta kenarda pas seçeneği olan bek."),
    Place("PV", "Pivot", "Savunmanın önünde oyunu yönlendiren."),
    Place("ID", "İç destek", "Orta sahanın içinde sağa sola destek veren."),
    Place("HA", "Hat arası", "Rakip orta saha ile savunma arasında top alan."),
    Place("YA", "Yarı alan koşusu", "Stoper ile bek arasından ceza sahasına koşan."),
    Place("CZ", "Çizgi", "Çizgide genişlik sağlayan."),
    Place("SF", "Son hat", "Rakip savunmanın üstünde oynayan forvet."),
]
PLACES_OUT = [
    Place("SK", "Kalan stoper", "Arkada kalıp boşluğu kapatan."),
    Place("SC", "Öne çıkan stoper", "Rakibin üstüne çıkan."),
    Place("BK", "Bek", "Dörtlü savunmanın kenarı."),
    Place("KB", "Kanat bek", "Beşli savunmanın kenarı."),
    Place("PE", "Perde", "Savunmanın önünü kapatan."),
    Place("TB", "Top kazanan", "Orta sahada ikili mücadeleye giren."),
    Place("KO", "Kenar dönüş", "Kanattan geri dönüp beke yardım eden."),
    Place("OP", "Önde baskı", "Kanattan rakip savunmaya basan."),
    Place("FP", "Forvet baskısı", "En önde ilk baskıyı yapan."),
    Place("FG", "Pas kapatan", "Rakibin orta sahasına giden pası kesen."),
    Place("FC", "Çıkış", "Top kazanılınca ilk koşuyu yapan."),
]

# Rol × görev uygunluğu; sütunlar PLACES_IN / PLACES_OUT sırasında
FIT_IN: dict[str, tuple[int, ...]] = {
    #                    ST   AK   GB   PV   ID   HA   YA   CZ   SF
    "cb_playmaker":      (100, 75, 20, 50, 20, 0, 0, 0, 0),
    "cb_aerial":         (100, 50, 20, 20, 0, 0, 0, 0, 0),
    "cb_aggressive":     (75, 75, 20, 20, 20, 0, 0, 0, 0),
    "cb_cover":          (100, 50, 20, 20, 0, 0, 0, 0, 0),
    "cb_wide":           (50, 100, 75, 20, 50, 0, 0, 20, 0),
    "fb_overlap":        (0, 20, 75, 0, 20, 0, 20, 100, 0),
    "fb_wingback":       (0, 0, 75, 0, 20, 20, 50, 100, 20),
    "fb_inverted":       (20, 50, 50, 75, 100, 50, 50, 20, 0),
    "fb_defensive":      (50, 75, 100, 20, 20, 0, 0, 20, 0),
    "fb_tucked":         (75, 100, 50, 20, 20, 0, 0, 0, 0),
    "dm_destroyer":      (20, 20, 0, 75, 75, 20, 20, 0, 0),
    "dm_deep_playmaker": (50, 20, 0, 100, 75, 20, 0, 0, 0),
    "dm_anchor":         (75, 20, 0, 100, 50, 0, 0, 0, 0),
    "cm_box_to_box":     (0, 0, 20, 50, 100, 50, 75, 20, 20),
    "cm_playmaker":      (0, 0, 0, 75, 100, 75, 20, 0, 0),
    "cm_attacking8":     (0, 0, 0, 20, 50, 75, 100, 20, 50),
    "cm_ten":            (0, 0, 0, 20, 20, 100, 75, 20, 50),
    "w_sprinter":        (0, 0, 0, 0, 0, 20, 50, 100, 50),
    "w_playmaker":       (0, 0, 0, 0, 20, 100, 75, 50, 20),
    "w_inside_forward":  (0, 0, 0, 0, 0, 50, 100, 50, 75),
    "st_target":         (0, 0, 0, 0, 0, 20, 20, 0, 100),
    "st_poacher":        (0, 0, 0, 0, 0, 0, 20, 0, 100),
    "st_false9":         (0, 0, 0, 0, 20, 100, 50, 0, 75),
    "st_runner":         (0, 0, 0, 0, 0, 0, 50, 50, 100),
}
FIT_OUT: dict[str, tuple[int, ...]] = {
    #                    SK   SC   BK   KB   PE   TB   KO   OP   FP   FG   FC
    "cb_playmaker":      (75, 50, 20, 0, 20, 0, 0, 0, 0, 0, 0),
    "cb_aerial":         (100, 50, 20, 0, 20, 0, 0, 0, 0, 0, 0),
    "cb_aggressive":     (50, 100, 50, 20, 50, 20, 0, 0, 0, 0, 0),
    "cb_cover":          (100, 50, 20, 0, 20, 0, 0, 0, 0, 0, 0),
    "cb_wide":           (50, 100, 75, 50, 20, 0, 0, 0, 0, 0, 0),
    "fb_overlap":        (0, 20, 50, 100, 0, 20, 50, 20, 0, 0, 0),
    "fb_wingback":       (0, 0, 50, 75, 0, 20, 75, 50, 0, 0, 20),
    "fb_inverted":       (20, 20, 75, 50, 20, 50, 20, 0, 0, 0, 0),
    "fb_defensive":      (50, 50, 100, 50, 20, 20, 20, 0, 0, 0, 0),
    "fb_tucked":         (75, 50, 100, 20, 20, 20, 0, 0, 0, 0, 0),
    "dm_destroyer":      (20, 20, 20, 0, 75, 100, 20, 20, 0, 0, 0),
    "dm_deep_playmaker": (20, 0, 0, 0, 50, 50, 0, 0, 0, 0, 0),
    "dm_anchor":         (50, 20, 0, 0, 100, 50, 0, 0, 0, 0, 0),
    "cm_box_to_box":     (0, 0, 20, 20, 50, 100, 75, 50, 20, 50, 0),
    "cm_playmaker":      (0, 0, 0, 0, 50, 50, 20, 20, 0, 50, 0),
    "cm_attacking8":     (0, 0, 0, 0, 20, 75, 50, 75, 50, 100, 20),
    "cm_ten":            (0, 0, 0, 0, 0, 20, 20, 20, 50, 75, 50),
    "w_sprinter":        (0, 0, 0, 50, 0, 0, 50, 75, 50, 20, 100),
    "w_playmaker":       (0, 0, 0, 20, 0, 20, 50, 50, 20, 50, 50),
    "w_inside_forward":  (0, 0, 0, 0, 0, 0, 20, 75, 75, 50, 75),
    "st_target":         (0, 0, 0, 0, 0, 0, 0, 0, 50, 50, 100),
    "st_poacher":        (0, 0, 0, 0, 0, 0, 0, 0, 50, 20, 75),
    "st_false9":         (0, 0, 0, 0, 0, 0, 20, 20, 50, 100, 50),
    "st_runner":         (0, 0, 0, 0, 0, 0, 20, 50, 75, 50, 100),
}

# Kaleci: topla tek değer, topsuz savunmanın yüksekliğine göre
HEIGHTS = {"high": "önde", "mid": "ortada", "low": "derinde"}
GK_IN = {"gk_playmaker": 100, "gk_sweeper": 75, "gk_box_commander": 50, "gk_line": 50}
GK_OUT = {
    "gk_sweeper": dict(high=100, mid=75, low=50),
    "gk_playmaker": dict(high=75, mid=75, low=50),
    "gk_box_commander": dict(high=50, mid=75, low=100),
    "gk_line": dict(high=20, mid=75, low=100),
}

# Şemalar: "AK*" = sol + sağ, "PV2" = iki tane, yalın = bir tane
_IN = {
    "3-2-5": "ST AK* PV2 CZ* YA* SF",
    "3-box-3": "ST AK* PV2 CZ* HA* SF",
    "2-3-5": "ST2 PV ID* CZ* YA* SF",
    "3-1-6": "ST AK* PV CZ* YA* SF2",
    "2-2-6": "ST2 PV2 CZ* YA* SF2",
    "4-3-3": "ST2 GB* PV ID* CZ* SF",
    "4-2-3-1": "ST2 GB* PV2 CZ* HA SF",
    "4-2-4": "ST2 GB* PV2 CZ* SF2",
    "4-2-2-2": "ST2 GB* PV2 HA* SF2",
    "3-4-3 elmas": "ST AK* PV ID* HA CZ* SF",
}
_OUT = {
    "4-4-2": ("mid", "SK SC BK* PE TB KO* FP2"),
    "4-2-2-2": ("high", "SK SC BK* PE TB OP* FP2"),
    "4-3-3": ("high", "SK SC BK* PE TB2 OP* FP"),
    "4-2-3-1": ("mid", "SK SC BK* PE TB KO* FG FP"),
    "4-1-4-1": ("mid", "SK SC BK* PE TB2 KO* FG"),
    "4-5-1": ("low", "SK2 BK* PE TB2 KO* FC"),
    "5-4-1": ("low", "SK3 KB* PE TB KO* FC"),
    "5-3-2": ("low", "SK SC2 KB* PE TB2 FP FC"),
    "5-2-3": ("high", "SK SC2 KB* PE TB OP* FP"),
    "Adam adama": ("high", "SC2 BK* TB3 OP* FP"),
}


def _slots(spec: str) -> tuple[tuple[str, str | None], ...]:
    out: list[tuple[str, str | None]] = []
    for t in spec.split():
        if t.endswith("*"):
            out += [(t[:-1], "l"), (t[:-1], "r")]
        else:
            out += [(t[:2], None)] * int(t[2:] or 1)
    return tuple(out)


@dataclass(frozen=True)
class Scheme:
    name: str
    phase: str                                   # "toplu" / "topsuz"
    slots: tuple[tuple[str, str | None], ...]    # (görev, taraf)
    height: str | None = None                    # topsuz: savunma yüksekliği


SCHEMES_IN = [Scheme(n, "toplu", _slots(s)) for n, s in _IN.items()]
SCHEMES_OUT = [Scheme(n, "topsuz", _slots(s), h) for n, (h, s) in _OUT.items()]

# ---------------------------------------------------------------- rozetler

STEP_BADGES = {   # rozet -> uygunluğu bir basamak artan görevler
    "press_resistant": ("PV", "HA"),
    "presser": ("OP", "FP"),
    "tracker": ("KO",),
    "engine": ("TB", "ID"),
}
TEAM_BADGES = [   # (rozet, en az kaç oyuncu, puan)
    ("set_piece", 1, 4), ("aerial", 2, 4), ("penalty_taker", 1, 3), ("long_shot", 1, 2), ("two_footed", 1, 2)]
AERIAL_ROLES = ("cb_aerial", "st_target")        # hava gücü rozeti yerine de sayılan roller
CARD_RISK = ((3, 4), (2, 2))                     # (en az kaç oyuncu, eksi puan)

# ---------------------------------------------------------------- dizilişler ve mevki puanı

SLOT_DETAIL = {
    "KL": "Kaleci", "STP": "Stoper", "SLB": "Bek", "SĞB": "Bek", "SLKB": "Bek", "SĞKB": "Bek",
    "DOS": "Defansif OS", "MO": "Merkez OS", "OOS": "Merkez OS",
    "SLK": "Kanat", "SĞK": "Kanat", "SLO": "Kanat", "SĞO": "Kanat", "SNT": "Santrafor",
}
# Yerler taktik tahtasındaki sırayla (fn/web/static/taktik.js; koordinatlar orada, eşitliği test eder).
# "/l", "/r": oyuncunun tarafı. Ortada oynayanların tarafı yok, iki tarafa da kayabilir.
_FORMATIONS = {
    "4-3-3": "KL SLB/l STP/l STP/r SĞB/r DOS MO/l MO/r SLK/l SNT SĞK/r",
    "4-4-2": "KL SLB/l STP/l STP/r SĞB/r SLO/l MO/l MO/r SĞO/r SNT SNT",
    "4-2-3-1": "KL SLB/l STP/l STP/r SĞB/r DOS/l DOS/r SLK/l OOS SĞK/r SNT",
    "4-1-4-1": "KL SLB/l STP/l STP/r SĞB/r DOS SLK/l MO/l MO/r SĞK/r SNT",
    "4-4-2 elmas": "KL SLB/l STP/l STP/r SĞB/r DOS MO/l MO/r OOS SNT SNT",
    "3-5-2": "KL STP/l STP STP/r SLKB/l DOS MO/l MO/r SĞKB/r SNT SNT",
    "3-4-3": "KL STP/l STP STP/r SLKB/l MO/l MO/r SĞKB/r SLK/l SNT SĞK/r",
    "5-3-2": "KL SLKB/l STP/l STP STP/r SĞKB/r MO/l DOS MO/r SNT SNT",
}
FORMATIONS: dict[str, list[tuple[str, str | None]]] = {
    k: [(t.split("/")[0], t.split("/")[1] if "/" in t else None) for t in v.split()] for k, v in _FORMATIONS.items()}
PAIR_FORMATIONS = ("4-4-2", "3-4-3", "4-2-3-1")  # ikili orta saha: defansif/merkez ayrımı aranmaz

POSITION_MATCH = {frozenset(k): v for k, v in {
    ("Defansif OS", "Merkez OS"): 75,
    ("Stoper", "Bek"): 50, ("Stoper", "Defansif OS"): 50, ("Bek", "Kanat"): 50,
    ("Merkez OS", "Kanat"): 50, ("Kanat", "Santrafor"): 50,
    ("Merkez OS", "Santrafor"): 25,
}.items()}
WINGBACK_WINGER = 75                             # Kanat oyuncusu 3'lü/5'li savunmada kanat bekte


def position_point(detail: str, label: str, formation: str) -> int:
    """Oyuncunun mevkisi, dizildiği yere ne kadar uyuyor."""
    want = SLOT_DETAIL[label]
    if detail == want:
        return 100
    if detail == "Kanat" and label in ("SLKB", "SĞKB"):
        return WINGBACK_WINGER
    if {detail, want} == {"Defansif OS", "Merkez OS"} and formation in PAIR_FORMATIONS and label != "OOS":
        return 100
    return POSITION_MATCH.get(frozenset((detail, want)), 0)


# ---------------------------------------------------------------- hesap

@dataclass(frozen=True)
class Member:
    """Dizilişteki bir oyuncu. roles: ana rol ve varsa hibrit rol (görevde hangisi iyiyse o sayılır)."""
    name: str
    detail: str                                  # 7 mevkiden biri
    roles: tuple[str, ...]
    badges: frozenset[str] = frozenset()


def step_up(value: int) -> int:
    """Uygunluğu bir basamak artırır; 0 (oynayamaz) 0 kalır."""
    return value if value in (0, 100) else LEVELS[LEVELS.index(value) + 1]


def _place_values(m: Member, places: list[Place], table: dict) -> dict[str, int]:
    boosted = {p for b in m.badges for p in STEP_BADGES.get(b, ())}
    out = {}
    for i, p in enumerate(places):
        v = max((table[r][i] for r in m.roles if r in table), default=0)
        out[p.key] = step_up(v) if p.key in boosted else v
    return out


def penalties(values: list[int]) -> list[dict]:
    """Zayıf görev kesintileri: aynı uygunlukta sınır kadar oyuncu varsa bir kez kesilir."""
    n = Counter(values)
    return [dict(level=lv, count=n[lv], points=pts) for lv, least, pts in PENALTIES if n[lv] >= least]


# Uygunluğu 0 olan görev "oynayamaz" demek: başka yol varken kimse oraya yazılmaz (ör. santrafor stopere).
_CANNOT = 10_000


def _assign(values: list[list[int]]) -> tuple[int, ...]:
    """values[oyuncu][görev] toplamını en yüksek yapan birebir dağıtım (her oyuncunun görev sırası)."""
    n = len(values)

    @lru_cache(None)
    def best(i: int, used: int):
        if i == n:
            return 0.0, ()
        top = None
        for j in range(n):
            if not used >> j & 1:
                v, rest = best(i + 1, used | 1 << j)
                if top is None or v + values[i][j] > top[0]:
                    top = (v + values[i][j], (j,) + rest)
        return top

    return best(0, 0)[1]


def _best_places(raw: list[list[int]]) -> tuple[int, ...]:
    """Şemadaki en iyi dağıtım: önce 0'lık görevi en az, sonra kesintiler düşülünce puanı en yüksek olan."""
    values = [[v or -_CANNOT for v in r] for r in raw]
    order = _assign(values)
    # 0 sayısı en azda sabit olduğundan sadece öbür kesintilerden kaçınmak kazandırabilir
    limits = [(lv, least, pts * 11) for lv, least, pts in PENALTIES if lv]
    if all(c["level"] == 0 for c in penalties([raw[i][j] for i, j in enumerate(order)])):
        return order
    # Dolu görevler -> {zayıf görev sayıları: (toplam, sıra)}; sayılar sınırda durur, fazlası fark etmez
    level = {0: {(0,) * len(limits): (0, ())}}
    for row in values:
        after: dict[int, dict] = {}
        for used, states in level.items():
            for j, v in enumerate(row):
                if used >> j & 1:
                    continue
                into = after.setdefault(used | 1 << j, {})
                for counts, (total, places) in states.items():
                    key = tuple(min(least, n + (v == lv)) for n, (lv, least, _) in zip(counts, limits))
                    if key not in into or total + v > into[key][0]:
                        into[key] = (total + v, places + (j,))
        level = after
    (final,) = level.values()
    return max(final.items(), key=lambda x: x[1][0] - sum(cut for n, (_, least, cut) in zip(x[0], limits) if n >= least))[1][1]


def _scheme(scheme: Scheme, keeper: int, outfield: list[tuple[dict[str, int], str | None]]) -> dict:
    raw = [[0 if side and s and s != side else vals[place] for place, s in scheme.slots] for vals, side in outfield]
    order = _best_places(raw)
    got = [raw[i][j] for i, j in enumerate(order)]
    cuts = penalties(got)
    avg = (sum(got) + keeper) / 11
    return dict(name=scheme.name, height=scheme.height, score=max(0.0, avg - sum(c["points"] for c in cuts)), average=avg,
                penalties=cuts, cannot=got.count(0), keeper=keeper,
                places=[(*scheme.slots[j], raw[i][j]) for i, j in enumerate(order)])


def _phases(formation: str, team: list[Member]) -> dict[str, list[dict]]:
    """Bütün şemalar, en iyiden kötüye: önce oynayamayacağı göreve yazılan oyuncu en az olan, sonra puanı
    en yüksek olan. places sırası: dizilişteki kaleci dışındaki 10 oyuncu."""
    keeper = team[0]
    sides = [side for _, side in FORMATIONS[formation][1:]]
    ins = [(_place_values(m, PLACES_IN, FIT_IN), s) for m, s in zip(team[1:], sides)]
    outs = [(_place_values(m, PLACES_OUT, FIT_OUT), s) for m, s in zip(team[1:], sides)]
    gk_in = max((GK_IN.get(r, 0) for r in keeper.roles), default=0)
    toplu = [_scheme(s, gk_in, ins) for s in SCHEMES_IN]
    topsuz = [_scheme(s, max((GK_OUT[r][s.height] for r in keeper.roles if r in GK_OUT), default=0), outs)
              for s in SCHEMES_OUT]
    return {k: sorted(v, key=lambda x: (x["cannot"], -x["score"])) for k, v in (("toplu", toplu), ("topsuz", topsuz))}


def team_badges(team: list[Member]) -> dict:
    """Takım rozetleri: 0-15 puan ve kalem kalem dökümü."""
    n = Counter(b for m in team for b in m.badges)
    n["aerial"] = sum("aerial" in m.badges or any(r in AERIAL_ROLES for r in m.roles) for m in team)
    items = [dict(key=k, name=BY_BADGE[k].name, count=n[k], need=need, points=pts if n[k] >= need else 0, max=pts)
             for k, need, pts in TEAM_BADGES]
    cut = next((pts for least, pts in CARD_RISK if n["card_risk"] >= least), 0)
    score = max(0, min(SHARES["rozet"], sum(i["points"] for i in items) - cut))
    return dict(score=score, items=items, card_risk=dict(count=n["card_risk"], points=-cut))


def _total(phases: dict, mevki: float, rozet: float) -> float:
    return (phases["toplu"][0]["score"] * SHARES["toplu"] + phases["topsuz"][0]["score"] * SHARES["topsuz"]
            + mevki * SHARES["mevki"]) / 100 + rozet


def _position_average(formation: str, team: list[Member]) -> tuple[float, list[int]]:
    pts = [position_point(m.detail, label, formation) for m, (label, _) in zip(team, FORMATIONS[formation])]
    return sum(pts) / 11, pts


_PLACE = {p.key: p for p in PLACES_IN + PLACES_OUT}
_SIDE = {"l": "sol", "r": "sağ"}


def place_name(key: str, side: str | None) -> str:
    return _PLACE[key].name + (f" ({_SIDE[side]})" if side else "")


def _warnings(formation: str, team: list[Member], phases: dict) -> list[dict]:
    """Ekranın kenarındaki uyarılar, oyuncu adlarıyla: çakışanlar ve zayıf görevler."""
    out, nofit = [], []
    sides = [side for _, side in FORMATIONS[formation][1:]]
    for phase, places, table in (("toplu", PLACES_IN, FIT_IN), ("topsuz", PLACES_OUT, FIT_OUT)):
        best = phases[phase][0]
        slots = [(p, s) for p, s, _ in best["places"]]
        # En iyi şemada bile 0'lık görev varsa hiçbir şema uymuyor demektir: puan yine verilir (kesintiler aynen),
        # ama sorun çıkaran oyuncu ayrıca yazılır
        cannot = [(team[i + 1].name, place_name(p, s)) for i, (p, s, v) in enumerate(best["places"]) if v == 0]
        if cannot:
            when = {"toplu": "topla", "topsuz": "topsuz"}[phase]
            nofit.append(dict(kind="nofit", phase=phase, level=0, players=[n for n, _ in cannot],
                              text=f"Bu kadro {when} hiçbir şemaya oturmuyor. En az sorunlu düzen {best['name']}, orada da "
                              + ", ".join(f"{n} oynayamayacağı bir göreve düşüyor ({place})" for n, place in cannot)
                              + ". Puan bu haliyle verildi."))
        values = [_place_values(m, places, table) for m in team[1:]]
        clash = set()
        for place, side in dict.fromkeys(slots):
            # Aynı yerde en iyi olan oyuncular, o yerin sayısından çoksa ve biri zayıf göreve kaydıysa
            want = [i for i, v in enumerate(values)
                    if v[place] == 100 and not (side and sides[i] and sides[i] != side)]
            pushed = [i for i in want if best["places"][i][2] <= 50 and i not in clash]
            if len(want) > slots.count((place, side)) and pushed:
                keep = [i for i in want if (best["places"][i][0], best["places"][i][1]) == (place, side)]
                if not keep:
                    continue
                clash.update(pushed)
                names = [team[i + 1].name for i in keep + pushed]
                out.append(dict(kind="clash", phase=phase, level=min(best["places"][i][2] for i in pushed), players=names,
                                text=f"{', '.join(names)}: hepsinin en iyi olduğu yer aynı, {place_name(place, side)}. "
                                + " ".join(f"{team[i + 1].name} {place_name(*best['places'][i][:2])} görevine kayıyor."
                                           for i in pushed)))
        for i, (place, side, v) in enumerate(best["places"]):
            if 0 < v <= 50 and i not in clash:
                out.append(dict(kind="weak", phase=phase, level=v, players=[team[i + 1].name],
                                text=f"{team[i + 1].name}: {place_name(place, side)} görevine uygunluğu {v}."))
    label_of = [label for label, _ in FORMATIONS[formation]]
    for m, label in zip(team, label_of):
        v = position_point(m.detail, label, formation)
        if v <= 50:
            out.append(dict(kind="position", phase="mevki", level=v, players=[m.name],
                            text=f"{m.name}: asıl mevkisi {m.detail}, burada {SLOT_DETAIL[label]} oynuyor."))
    return nofit + sorted(out, key=lambda w: w["level"])


def scaled(total: float) -> float:
    low, high = SCALE
    return min(100.0, max(0.0, (total - low) / (high - low) * 100))


SWAP_MIN_GAIN = 2                                # öneri için ham toplam en az bu kadar artmalı


def _swap(formation: str, team: list[Member], total: float, rozet: float) -> dict | None:
    """Sol ve sağdaki eşleri (ör. iki bek) yer değiştirmek puanı artırıyorsa en iyi öneri."""
    slots = FORMATIONS[formation]
    top = None
    for i, (a, sa) in enumerate(slots):
        for j, (b, sb) in enumerate(slots):
            if sa != "l" or sb != "r" or SLOT_DETAIL[a] != SLOT_DETAIL[b]:
                continue
            other = list(team)
            other[i], other[j] = other[j], other[i]
            new = _total(_phases(formation, other), _position_average(formation, other)[0], rozet)
            gain = scaled(new) - scaled(total)
            if new - total >= SWAP_MIN_GAIN and gain > (top["gain"] if top else 0):
                top = dict(slots=[i, j], players=[team[i].name, team[j].name], gain=round(gain, 1))
    return top


def evaluate(formation: str, team: list[Member]) -> dict:
    """11 oyuncunun uyum puanı. team sırası FORMATIONS[formation] ile aynı olmalı, ilki kaleci."""
    if len(team) != 11:
        raise ValueError("Uyum puanı için 11 oyuncu gerekir")
    phases = _phases(formation, team)
    mevki, mevki_points = _position_average(formation, team)
    badges = team_badges(team)
    total = _total(phases, mevki, badges["score"])

    def public(x: dict) -> dict:
        return dict(name=x["name"], height=HEIGHTS.get(x["height"]), score=round(x["score"], 1),
                    average=round(x["average"], 1), penalties=x["penalties"], keeper=x["keeper"],
                    places=[dict(place=p, name=place_name(p, s), side=s, value=v) for p, s, v in x["places"]])

    return dict(
        score=round(scaled(total)), raw=round(total, 1), toplu=public(phases["toplu"][0]), topsuz=public(phases["topsuz"][0]),
        others=dict((k, [dict(name=x["name"], score=round(x["score"], 1)) for x in v[1:4]]) for k, v in phases.items()),
        mevki=dict(score=round(mevki, 1), players=mevki_points), rozet=badges,
        warnings=_warnings(formation, team, phases), swap=_swap(formation, team, total, badges["score"]))


BASES = {"season": "Sezon", "career": "Tüm kariyer"}   # puan hangi etiketle hesaplanır


def member(row: dict, all_rows: list[dict], basis: str = "season") -> Member | None:
    """Arama tablosu satırından (fn/roles.py ile) dizilişteki oyuncu; seçilen etiketi (sezon ya da
    tüm kariyer) hesaplanamıyorsa None."""
    got = roles.player(row, all_rows)
    tag = got[basis]
    if not tag or not tag.get("role"):
        return None
    keys = [tag["role"]["key"]] + ([tag["hybrid"]["key"]] if tag.get("hybrid") else [])
    badges = got["badges"] if basis == "season" else tag["badges"]
    # Ayrıntılı mevkisi bilinmiyorsa (ör. sadece "Defans") rolünün mevkisi
    detail = row["position"] if row.get("position") in DETAILS else tag["role"]["detail"]
    return Member(row["player_name"], detail, tuple(keys), frozenset(b["key"] for b in badges))


# ---------------------------------------------------------------- Hakkında

def about() -> dict:
    """Yöntemin bütün tabloları, Hakkında sayfası için."""
    def table(places, fits):
        return dict(places=[dict(key=p.key, name=p.name, description=p.description) for p in places],
                    rows=[dict(role=BY_ROLE[r].name, detail=BY_ROLE[r].detail, values=list(v)) for r, v in fits.items()])

    def scheme(s: Scheme) -> dict:
        n = Counter(p for p, _ in s.slots)
        return dict(name=s.name, height=HEIGHTS.get(s.height), slots=[dict(name=_PLACE[p].name, count=c) for p, c in n.items()])

    return dict(
        shares=SHARES, scale=list(SCALE), swap_min_gain=SWAP_MIN_GAIN, levels=list(LEVELS)[::-1],
        penalties=[dict(level=lv, least=n, points=pts) for lv, n, pts in PENALTIES],
        toplu=dict(**table(PLACES_IN, FIT_IN), schemes=[scheme(s) for s in SCHEMES_IN]),
        topsuz=dict(**table(PLACES_OUT, FIT_OUT), schemes=[scheme(s) for s in SCHEMES_OUT]),
        keepers=[dict(role=BY_ROLE[k].name, toplu=GK_IN[k], **GK_OUT[k]) for k in GK_IN],
        steps=[dict(badge=BY_BADGE[b].name, places=[_PLACE[p].name for p in ps]) for b, ps in STEP_BADGES.items()],
        team_badges=[dict(name=BY_BADGE[k].name, need=n, points=p) for k, n, p in TEAM_BADGES],
        aerial_roles=[BY_ROLE[r].name for r in AERIAL_ROLES],
        card_risk=[dict(least=n, points=p) for n, p in sorted(CARD_RISK)],
        positions=[dict(a=a, b=b, points=v) for (a, b), v in ((sorted(k), v) for k, v in POSITION_MATCH.items())],
        pair_formations=list(PAIR_FORMATIONS), wingback_winger=WINGBACK_WINGER,
        formations=list(FORMATIONS),
    )
