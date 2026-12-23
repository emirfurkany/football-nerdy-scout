"""Yaklaşık roller: elimizde olmayan statlar eldekilerden tahmin edilip fn/roles.py'nin rolleri hesaplanır.

Rollerin tanımı, ağırlıkları ve puanlaması fn/roles.py'dedir, burada değişmez. Bu dosya sadece şunları ekler:
  * Eksik statlar: mevki başına, en çok 4 statlı doğrusal formüller (fn/data/approx_roles.json, "models").
    Formüller StatsBomb açık verisinden (2015/16, 4 büyük lig, 900+ dk oynayanlar) öğrenildi, sayılar
    API-Football ölçeğine çevrildi. Kazanılan hava topu tahmin değil, hesap: kazanılan ikili mücadele
    - top kapma - başarılı çalım - kazanılan faul.
  * Referanslar ("refs"): 100 puan, o mevkide en iyi %10'un ulaştığı sabit değer. Asıl referanslarla
    neredeyse herkes aynı rolü alıyordu.
  * Rol adayları: oyuncunun o sezon ilk 11'de tam oynadığı yerler (fn/data/spots.csv.gz). Rolün yeri
    başlamaların en az %25'i olmalı. Kaydı olmayan oyuncu 7 mevkili mevkisiyle puanlanır.
  * Verilmeyen roller: bu statlardan ayırt edilemeyenler (OFF_ROLES).
  * Kaleciler ayrı: formülle değil, ölçülmüş statlarla (fn/keepers.py).

BU ETİKETLER TAM DOĞRU DEĞİL. Sınamada ana rol %81 aynı çıktı (Bek %78). Bilinen hatalar: box-to-box orta
sahalar "Oyun kurucu" çıkabiliyor (Goretzka), hızlı oyuncular ayırt edilemiyor (sprint verisi yok), üçlünün
ortasındaki stoper "yan stoper" sayılabiliyor. Gerçek statlar gelince roles.assign onları kullanır.
"""
import csv
import gzip
import json
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from fn import keepers, positions
from fn.leagues import BY_CODE
from fn.stats_catalog import BY_KEY
from fn.textnorm import fold

_DATA = Path(__file__).resolve().parent / "data"
MODEL_FILE = _DATA / "approx_roles.json"
SPOTS_FILE = _DATA / "spots.csv.gz"
FIRST_SPOT_YEAR = 2018       # spots.csv.gz bu yıldan başlar

MIN_SHARE = 0.25             # rolün yeri ilk 11 başlamalarının en az bu kadarı olmalı
OTHER_POSITION_GAP = 10      # başka mevkinin rolü ana rol olmak için bu kadar puan önde olmalı
# (en çok oynadığı mevki, geçemeyen mevki): puan farkı ne olursa olsun ana rol en çok oynadığı yerden.
# Stoper ve bek puanları birbiriyle kıyaslanamıyor. Kanatçının statları "Düşen forvet" puanını şişiriyor:
# web araştırmasında bu yüzden forvet rolü alan kanatçıların kaynağı olan 5'i de yanlış çıktı.
LOCKED = {("Stoper", "Bek"), ("Bek", "Stoper"), ("Kanat", "Santrafor")}

# Bu statlarla ayırt edilemediği için verilmeyen roller ve nedeni
OFF_ROLES = {
    "st_runner": "sprint verisi yok",
    "fb_inverted": "oyuncunun içeride mi çizgide mi durduğu bilinmiyor",
    "fb_tucked": "oyuncunun ortalama pozisyonu bilinmiyor",
}
NAMES = {"w_sprinter": "Çalımcı kanat"}     # sprint ölçülmediği için "Sprinter" denmiyor

# Sahadaki yer -> (mevki, o yerde olabilecek roller; None = mevkinin bütün rolleri)
SPOTS: dict[str, tuple[str, tuple[str, ...] | None]] = {
    "CB": ("Stoper", ("cb_playmaker", "cb_aerial", "cb_aggressive", "cb_cover")), "CB3": ("Stoper", None),
    "LB": ("Bek", None), "RB": ("Bek", None), "LWB": ("Bek", None), "RWB": ("Bek", None),
    "DM": ("Defansif OS", None),
    "CM": ("Merkez OS", ("cm_box_to_box", "cm_playmaker", "cm_attacking8")),
    "AM": ("Merkez OS", ("cm_attacking8", "cm_ten")),
    "LM": ("Kanat", None), "RM": ("Kanat", None), "LW": ("Kanat", None), "RW": ("Kanat", None),
    "SS": ("Santrafor", ("st_false9",)), "CF": ("Santrafor", None),
}
_TM_SPOTS = {
    "Centre-Back": "CB", "Sweeper": "CB", "Left-Back": "LB", "Right-Back": "RB", "Defensive Midfield": "DM",
    "Central Midfield": "CM", "Attacking Midfield": "AM", "Left Midfield": "LM", "Right Midfield": "RM",
    "Left Winger": "LW", "Right Winger": "RW", "Second Striker": "SS", "Centre-Forward": "CF",
}
_BACK_THREE = {"CB": "CB3", "LM": "LWB", "RM": "RWB"}    # üçlü/beşli savunmada


def spot_code(name: str | None, formation: str | None) -> str | None:
    """Veri setindeki mevki adı ve diziliş -> yer kodu (SPOTS)."""
    code = _TM_SPOTS.get((name or "").strip())
    return _BACK_THREE.get(code, code) if formation and formation[0] in "35" else code


# ---------------------------------------------------------------- veri dosyaları

@lru_cache(maxsize=1)
def _model() -> tuple[dict[str, list[dict]], dict]:
    data = json.loads(MODEL_FILE.read_text(encoding="utf-8"))
    by_detail: dict[str, list[dict]] = {}
    for m in data["models"]:
        by_detail.setdefault(m["detail"], []).append(m)
    return by_detail, data["refs"]


@lru_cache(maxsize=1)
def _roles() -> dict:
    """Ayarlı referanslı roller {anahtar: Role}; verilmeyenler yok."""
    from fn import roles
    _, refs = _model()
    return {r.key: replace(r, items=tuple(replace(i, ref=refs[r.key].get(i.stat)) for i in r.items))
            for r in roles.ROLES if r.key in refs}


@lru_cache(maxsize=1)
def _spot_data() -> dict[str, str]:
    if not SPOTS_FILE.exists():
        return {}
    with gzip.open(SPOTS_FILE, "rt", encoding="utf-8", newline="") as f:
        return {r["tm_id"]: r["seasons"] for r in csv.DictReader(f)}


@lru_cache(maxsize=4096)
def _match(name: str, full: str | None, birth: str | None, group: str | None) -> positions.Known | None:
    return positions.match(name, None, full, birth, group)


def _known(row: dict) -> positions.Known | None:
    name = row.get("player_name")
    if not name:
        return None
    # name_key = kısa ad + tam ad (katlanmış); kısa adı çıkarınca tam ad kalır
    full = (row.get("name_key") or "").removeprefix(fold(name)).strip()
    group = positions.group_of(row.get("position"))
    return _match(name, full or None, row.get("birth_date"), group)


def _seasons(tm_id: str) -> dict[str, Counter]:
    parts = (part.partition(":") for part in _spot_data().get(tm_id, "").split(";") if part)
    return {season: Counter({k: int(n) for k, n in (x.split("=") for x in items.split(","))})
            for season, _, items in parts}


def spots(row: dict) -> Counter:
    """Oyuncunun ilk 11'de başladığı yerler {yer kodu: maç}; kayıt 5 maçtan azsa boş.

    Kariyer satırında (roles.career_row) `season_rows` içindeki bütün sezonlar toplanır.
    """
    known = _known(row)
    if not known:
        return Counter()
    by_season = _seasons(known.tm_id)
    keys = set()
    for r in row.get("season_rows") or [row]:
        league = BY_CODE.get(r.get("league_code"))
        if league:
            keys.add(f"{'C' if league.calendar_year else 'E'}{r.get('season_year')}")
    out = sum((by_season.get(k, Counter()) for k in keys), Counter())
    return out if sum(out.values()) >= positions.MIN_STARTS else Counter()


# ---------------------------------------------------------------- stat tahmini

def usable(row: dict) -> bool:
    """Yaklaşık hesap yapılabilir mi: temel statlar var, tahmin edeceğimiz statların gerçeği hiç gelmemiş."""
    return (all(row.get(f"{k}_p90") is not None for k in ("passes", "duels", "duels_won"))
            and all(row.get(_column(m["stat"])) is None for ms in _model()[0].values() for m in ms))


def _column(stat: str) -> str:
    return f"{stat}_p90" if BY_KEY[stat].per90 else stat


def _inputs(row: dict) -> dict[str, float | None]:
    def g(k):
        return row.get(f"{k}_p90")

    def minus(first, *rest):
        vals = [g(first), *map(g, rest)]
        return None if None in vals else vals[0] - sum(vals[1:])
    won = minus("duels_won", "tackles", "dribbles_completed", "fouls_drawn")
    lost = minus("duels", "duels_won", "dribbles_attempted", "fouls_committed")
    return dict(aerials_won=won, height=row.get("height_cm"),
                aerials_lost=None if lost is None else lost + g("dribbles_completed"))


def estimate(row: dict, detail: str) -> dict:
    """Satırın kopyası: o mevkinin formülleriyle tahmin edilen statlar eklenmiş."""
    out, extra = dict(row), _inputs(row)
    out["aerials_won_p90"] = extra["aerials_won"]
    for m in _model()[0].get(detail, []):
        value = m["intercept"]
        for k, (coef, mean) in m["coef"].items():
            x = extra[k] if k in extra else row.get(f"{k}_p90")
            value += coef * (mean if x is None else x)
        out[_column(m["stat"])] = value if m["signed"] else max(0.0, value)
    return out


# ---------------------------------------------------------------- rol

def _candidates(detail: str | None, played: Counter) -> tuple[str | None, dict[str, list[str]]]:
    """(en çok oynadığı mevki, {mevki: aday roller})"""
    every = _roles()
    if not played:
        # Üçlüde oynadığı bilinmeyen stopere "üçlüde yan stoper" verilmez
        return detail, {detail: [k for k, r in every.items() if r.detail == detail and k != "cb_wide"]}
    total, starts, by_role = sum(played.values()), Counter(), {}
    for code, n in played.items():
        detail, allowed = SPOTS[code]
        starts[detail] += n
        for k, r in every.items():
            if r.detail == detail and (allowed is None or k in allowed):
                by_role.setdefault(detail, Counter())[k] += n
    top = max(starts.values())
    # Kanatta ve forvette eşit başlayan oyuncu kanat sayılır (bkz. LOCKED)
    main = "Kanat" if starts["Kanat"] == top == starts["Santrafor"] else max(starts, key=starts.get)
    return main, {
        d: [k for k, n in by_role[d].items() if n >= MIN_SHARE * total]
        for d, n in starts.items() if n >= MIN_SHARE * total or n == top}


def ranked(row: dict, detail: str | None = None) -> list[dict]:
    """Oyuncunun yaklaşık rol puanları, ana rol başta (boş: hesaplanamıyor)."""
    from fn import roles
    detail = detail or row.get("position")
    if detail == "Kaleci":
        return keepers.ranked(row)
    if not usable(row):
        return []
    main, groups = _candidates(detail, spots(row))
    scored = []
    for detail, keys in groups.items():
        full = estimate(row, detail) if keys else row
        for k in keys:
            r = _roles()[k]
            s = roles.score(full, r.items)
            if s["score"] is not None:
                scored.append(dict(key=k, name=NAMES.get(k, r.name), detail=detail, score=s["score"],
                                   coverage=s["coverage"], parts=s["parts"]))
    scored.sort(key=lambda x: -x["score"])
    own = next((x for x in scored if x["detail"] == main), None)
    if own and own is not scored[0]:
        first = scored[0]
        if first["score"] - own["score"] < OTHER_POSITION_GAP or (main, first["detail"]) in LOCKED:
            scored.remove(own)
            scored.insert(0, own)
    # Forvette de sık başlayan kanat: forvet yönünü "Düşen forvet" değil, yakınsa "Forvetleşen kanat" anlatır
    if main == "Kanat" and "Santrafor" in groups and scored and scored[0]["detail"] == "Kanat":
        inside = next((x for x in scored[1:] if x["key"] == "w_inside_forward"), None)
        if inside and scored[0]["score"] - inside["score"] < roles.HYBRID_GAP:
            scored.remove(inside)
            scored.insert(1, inside)
    return scored


_SIDES = ("LM", "LW", "LWB", "RM", "RW", "RWB")
FOOT_NOTES = ("ters ayaklı kanat", "düz ayaklı kanat", "iki kanatta")


def wing_note(row: dict, role_key: str) -> str | None:
    """Kanat için ek bilgi: ayağının tersi mi düzü mü olan kanatta oynuyor."""
    known = _known(row) if role_key.startswith("w_") else None
    if not known or known.foot not in ("Sol", "Sağ"):
        return None
    left = right = 0
    played = spots(row)
    if sum(played[c] for c in _SIDES) < positions.MIN_STARTS:      # o sezon kaydı azsa bütün sezonlar
        played = sum((c for s, c in _seasons(known.tm_id).items() if s[0] == "E"), Counter())
    for code, n in played.items():
        left += n * (code in ("LM", "LW", "LWB"))
        right += n * (code in ("RM", "RW", "RWB"))
    if left + right < positions.MIN_STARTS:
        return None
    share = (left if known.foot == "Sağ" else right) / (left + right)
    return FOOT_NOTES[0] if share >= 2 / 3 else FOOT_NOTES[1] if share <= 1 / 3 else FOOT_NOTES[2]


# Sınama sonuçları: her lig, diğer 3 ligden öğrenilen formüllerle tahmin edildi (StatsBomb 2015/16).
# (ana rol aynı, ana rol gerçek ana rol ya da hibrit rollerden biri), yüzde
ACCURACY = {"Hepsi": (81, 94), "Bek": (78, 94), "Santrafor": (93, 99)}

INPUT_NAMES = {"aerials_won": "kazanılan hava topu", "aerials_lost": "kaybedilen hava topu", "height": "boy (cm)"}
CALCULATED = {"aerials_won": "Kazanılan ikili mücadele − top kapma − başarılı çalım − kazanılan faul"}


def about() -> dict:
    """Hakkında sayfası için: her mevkinin rollerindeki statlar nereden geliyor, formülleri ve referansları."""
    from fn import roles
    by_detail, _ = _model()
    positions_out = []
    for detail in dict.fromkeys(r.detail for r in _roles().values()):
        models = {m["stat"]: m for m in by_detail.get(detail, [])}
        stats: dict[str, dict] = {}
        for r in _roles().values():
            for i in r.items if r.detail == detail else ():
                m, st = models.get(i.stat), BY_KEY[i.stat]
                x = stats.setdefault(i.stat, dict(name=st.name_tr, unit=st.unit, per90=st.per90, ref=i.ref,
                                                  inverse=i.inverse, roles=[], kind="yok"))
                x["roles"].append(NAMES.get(r.key, r.name))
                if i.stat in CALCULATED:
                    x.update(kind="hesap", formula=CALCULATED[i.stat])
                elif m:
                    x.update(kind="tahmin", fit=m["r"], intercept=m["intercept"],
                             terms=[dict(name=INPUT_NAMES.get(k) or BY_KEY[k].name_tr, coef=c)
                                    for k, (c, _) in m["coef"].items()])
                elif st.source in ("api_football", "derived"):
                    x["kind"] = "gercek"
        positions_out.append(dict(detail=detail, stats=sorted(
            stats.values(), key=lambda x: (("hesap", "tahmin", "gercek", "yok").index(x["kind"]), -x.get("fit", 0)))))
    return dict(positions=positions_out, min_share=MIN_SHARE, gap=OTHER_POSITION_GAP, min_starts=positions.MIN_STARTS,
                accuracy=[dict(name=k, same=a, either=b) for k, (a, b) in ACCURACY.items()],
                keepers=keepers.about(),
                off=[dict(name=roles.BY_ROLE[k].name, why=why) for k, why in OFF_ROLES.items()],
                renamed=[dict(name=roles.BY_ROLE[k].name, shown=n) for k, n in NAMES.items()])
