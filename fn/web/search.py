"""Oyuncu arama: filtre ekranının arkasındaki hesap.

Ekran `player_search` tablosunu okur (bkz. fn/pipeline/derive.py). Burada:
  1. Temel seçim: sezon, lig(ler), mevki, yaş, dakika, isim.
  2. Yüzdelik havuzu: "own" (oyuncunun kendi ligi, tabloda hazır), "selected" (seçili liglerin
     hepsi birlikte) ya da "group" (başka bir lig grubu). Son ikisinde "en iyi %X" ve sıralama
     anında hesaplanır: aynı sezon + aynı mevki, en az 900 dakika oynayanlar.
  3. İstatistik filtreleri: her biri bir stat, bir tür (value / p90 / top / rank) ve min/max.
     Verisi hiç olmayan bir stat filtresi kimseyi elemez (ekranda uyarı çıkar).
  4. Sıralama ve sayfalama.
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import bindparam, inspect, text

from fn import features, roles
from fn import overall as OV
from fn.leagues import LEAGUES
from fn.positions import SOURCES as POSITION_SOURCES, members, pool_key
from fn.ranking import MIN_MINUTES, TIE_WARN_PCT, rank_against_pool
from fn.stats_catalog import BY_KEY, SOURCE_NAMES, STATS
from fn.textnorm import fold
from fn.web import labels as L

KINDS = ("value", "p90", "top", "rank")
KIND_NAMES = {"value": "Değer", "p90": "90 dk", "top": "En iyi %", "rank": "Sıralama"}
# Mevki seçenekleri: 7 mevki + "hepsi" seçenekleri (ör. "Defans" = stoper + bek + ayrıntısı bilinmeyenler)
POSITIONS = [dict(value=v, label=n) for v, n in [
    ("Kaleci", "Kaleci"),
    ("Stoper", "Stoper"), ("Bek", "Bek"),
    ("Defansif OS", "Defansif orta saha"), ("Merkez OS", "Merkez orta saha"),
    ("Kanat", "Kanat"), ("Santrafor", "Santrafor"),
    ("Defans", "Defans (hepsi)"), ("Orta saha", "Orta saha (hepsi)"), ("Forvet", "Forvet (hepsi)"),
]]
CATEGORY_ORDER = ["Oyun süresi", "Hücum", "Pas", "Top taşıma", "Savunma", "Disiplin", "Kaleci", "Fiziksel",
                  "Pozisyon"]

# Hızlı lig grupları (ekrandaki "Hızlı seç" düğmeleri)
LEAGUE_GROUPS = {
    "big5": ("5 büyük lig", ["ENG1", "ESP1", "ITA1", "GER1", "FRA1"]),
    "tier2": ("2. ligler", ["ENG2", "ESP2", "ITA2", "GER2", "FRA2", "TUR2"]),
    "europe": ("Avrupa'nın diğer 1. ligleri",
               ["TUR1", "NED1", "POR1", "BEL1", "SRB1", "CRO1", "ROU1", "RUS1", "AUT1", "DEN1",
                "NOR1", "SUI1"]),
    "southam": ("Güney Amerika", ["BRA1", "ARG1", "URU1", "ECU1", "COL1"]),
    "all": ("Hepsi (28)", [lg.code for lg in LEAGUES]),
}

# Kişisel bilgi sütunları (tabloda "Kişisel bilgi" grubunda): (sütun, ekrandaki ad)
INFO_FIELDS = [
    ("age", "Yaş"), ("birth_date", "Doğum tarihi"), ("nationality", "Uyruk"),
    ("height_cm", "Boy (cm)"), ("weight_kg", "Kilo (kg)"), ("preferred_foot", "Kullandığı ayak"),
    ("position", "Mevki"), ("team_name", "Takım"), ("league_name", "Lig"), ("season_label", "Sezon"),
]
INFO_KEYS = [k for k, _ in INFO_FIELDS]

# Tablodaki sütun grupları: aynı gruptaki sütunlar hep yan yana durur.
# Katalogdaki her kategori bir gruba bağlanır.
COLUMN_GROUPS = [
    ("Kişisel bilgi", []),
    ("Oyun süresi", ["Oyun süresi"]),
    ("Hücum", ["Hücum"]),
    ("Orta saha", ["Pas", "Top taşıma"]),
    ("Savunma", ["Savunma", "Disiplin"]),
    ("Kaleci", ["Kaleci"]),
    ("Fiziksel ve pozisyon", ["Fiziksel", "Pozisyon"]),
]
GROUP_OF_CATEGORY = {c: g for g, cats in COLUMN_GROUPS for c in cats}

OVERALL_COLUMNS = ["overall", "overall_season", "overall_prev", "overall_prev_label", "overall_model",
                   "overall_base", "overall_bonus", "overall_conf", "overall_mult"]
BASE_COLUMNS = ["row_id", "player_id", "player_name", *INFO_KEYS, "team_count", "league_code",
                "season_year", "minutes_band", "data_note", "minutes", *OVERALL_COLUMNS]
DEFAULT_COLUMNS = ["age", "position", "role_label", "minutes", "appearances", "goals", "assists", "rating"]


@dataclass
class StatFilter:
    stat: str
    kind: str
    min: float | None = None
    max: float | None = None


@dataclass
class Query:
    season: int | None = None
    leagues: list[str] = field(default_factory=list)       # boş = hepsi
    positions: list[str] = field(default_factory=list)     # boş = hepsi
    age_min: int | None = None
    age_max: int | None = None
    min_minutes: int | None = None
    label: str = ""                   # rol ya da rozet anahtarı (ana ya da ikinci rol)
    include_low: bool = True          # 900 dk altındakiler de görünsün mü
    name: str = ""
    pool: str = "own"                 # own / selected / group
    compare: str = "position"         # "position": mevkisinde sıra dışı / "all": mutlak en iyi (herkesle)
    pool_leagues: list[str] = field(default_factory=list)
    filters: list[StatFilter] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)       # tabloda gösterilecek statlar
    combo: list[str] = field(default_factory=list)          # birleşik sıralamaya giren statlar
    sort: str | None = None           # "<stat>:<kind>", "combo" ya da temel sütun adı
    desc: bool = True
    page: int = 1
    page_size: int = 50


# ---------------------------------------------------------------- yardımcılar

def table_ready(conn) -> bool:
    return inspect(conn).has_table("player_search")


def _column(stat: str, kind: str) -> str | None:
    """Bir stat + tür için tablodaki sütun adı (top/rank için kendi ligi havuzu)."""
    st = BY_KEY[stat]
    if kind == "value":
        return st.key
    if kind == "p90":
        return f"{st.key}_p90" if st.per90 else None
    if kind in ("top", "rank"):
        return f"{st.key}_{kind}" if st.ranked else None
    return None


def kinds_for(stat: str) -> list[str]:
    return [k for k in KINDS if _column(stat, k)]


def main_kind(stat: str) -> str:
    """Tablo hücresinde gösterilen ana değer: 90 dk hali varsa o, yoksa sezon değeri."""
    return "p90" if BY_KEY[stat].per90 else "value"


_availability_cache: dict[str, tuple[int, dict[str, int]]] = {}


def availability(conn) -> dict[str, int]:
    """Her stat için verisi dolu satır sayısı (0 = bu stat için hiç veri yok)."""
    total = conn.execute(text("SELECT COUNT(*) FROM player_search")).scalar() or 0
    cached = _availability_cache.get("v")
    if cached and cached[0] == total:
        return cached[1]
    parts = ", ".join(f'COUNT("{st.key}")' for st in STATS)
    counts = conn.execute(text(f"SELECT {parts} FROM player_search")).one()
    out = {st.key: int(n) for st, n in zip(STATS, counts)}
    _availability_cache["v"] = (total, out)
    return out


def meta(conn) -> dict:
    """Ekranın ihtiyaç duyduğu sabit bilgiler: ligler, sezonlar, mevkiler, stat kataloğu."""
    ready = table_ready(conn)
    seasons, league_counts = [], {}
    avail: dict[str, int] = {}
    if ready:
        seasons = [dict(year=r.season_year, label=r.season_label) for r in conn.execute(text(
            "SELECT season_year, MAX(season_label) AS season_label FROM player_search "
            "GROUP BY season_year ORDER BY season_year DESC"))]
        league_counts = {r.league_code: r.n for r in conn.execute(text(
            "SELECT league_code, COUNT(*) AS n FROM player_search GROUP BY league_code"))}
        avail = availability(conn)
    info_avail = {}
    if ready:
        parts = ", ".join(f'COUNT("{k}")' for k in INFO_KEYS)
        info_avail = dict(zip(INFO_KEYS, conn.execute(text(f"SELECT {parts} FROM player_search")).one()))
        have = L.by_row(conn).values()
        info_avail |= {k: sum(x[k] is not None for x in have) for k in L.KEYS}
    stats = []
    for st in STATS:
        stats.append(dict(
            key=st.key, name=st.name_tr, category=st.category, unit=st.unit,
            per90=st.per90, ranked=st.ranked, higher_is_better=st.higher_is_better,
            source=SOURCE_NAMES.get(st.source, st.source), positions=st.positions,
            group=GROUP_OF_CATEGORY.get(st.category, st.category),
            note=st.note, broken=st.broken, kinds=kinds_for(st.key), has_data=avail.get(st.key, 0) > 0,
            formula=st.formula.describe() if st.formula else None,
        ))
    return dict(
        ready=ready,
        seasons=seasons,
        leagues=[dict(code=lg.code, name=lg.name, country=lg.country, tier=lg.tier,
                      players=league_counts.get(lg.code, 0)) for lg in LEAGUES],
        groups=[dict(key=k, name=n, leagues=codes) for k, (n, codes) in LEAGUE_GROUPS.items()],
        positions=POSITIONS,
        categories=CATEGORY_ORDER,
        stats=stats,
        info=[dict(key=k, name=n, has_data=info_avail.get(k, 0) > 0) for k, n in INFO_FIELDS + L.FIELDS],
        labels=L.options(conn) if ready else [],
        column_groups=[g for g, _ in COLUMN_GROUPS],
        kinds=KIND_NAMES,
        default_columns=DEFAULT_COLUMNS,
        min_minutes_pool=MIN_MINUTES,
        tie_warn_pct=TIE_WARN_PCT,
        features=features.public(),
    )


# ---------------------------------------------------------------- arama

def _select(conn, cols: list[str], where: list[str], params: dict, expanding: list[str]):
    quoted = ["*" if c == "*" else '"' + c + '"' for c in dict.fromkeys(cols)]
    sql = "SELECT " + ", ".join(quoted) + " FROM player_search"
    if where:
        sql += " WHERE " + " AND ".join(where)
    q = text(sql)
    if expanding:
        q = q.bindparams(*(bindparam(n, expanding=True) for n in expanding))
    return [dict(r._mapping) for r in conn.execute(q, params)]


def _base_where(q: Query) -> tuple[list[str], dict, list[str]]:
    where, params, expanding = [], {}, []
    if q.season is not None:
        where.append("season_year = :season")
        params["season"] = q.season
    if q.leagues:
        where.append("league_code IN :leagues")
        params["leagues"] = list(q.leagues)
        expanding.append("leagues")
    if q.positions:
        where.append("position IN :positions")
        params["positions"] = sorted({m for p in q.positions for m in members(p)})
        expanding.append("positions")
    if q.age_min is not None:
        where.append("age >= :age_min")
        params["age_min"] = q.age_min
    if q.age_max is not None:
        where.append("age <= :age_max")
        params["age_max"] = q.age_max
    if q.min_minutes:
        where.append("minutes >= :min_minutes")
        params["min_minutes"] = q.min_minutes
    if not q.include_low:
        where.append("minutes >= :pool_min")
        params["pool_min"] = MIN_MINUTES
    # İsim: her kelime adın içinde geçmeli; aksan / büyük-küçük harf / Türkçe harf farkı yok sayılır
    for i, word in enumerate(fold(q.name).split()[:5]):
        where.append(f"name_key LIKE :name{i}")
        params[f"name{i}"] = f"%{word}%"
    return where, params, expanding


def _pool_codes(q: Query) -> list[str] | None:
    """Anlık yüzdelik için havuz ligleri; None = kendi ligi (tablodaki hazır değerler)."""
    if q.pool == "selected":
        return list(q.leagues) or [lg.code for lg in LEAGUES]
    if q.pool == "group" and q.pool_leagues:
        return list(q.pool_leagues)
    return None


def _rerank(conn, rows: list[dict], stats: list[str], codes: list[str] | None, season: int | None,
            by_position: bool = True) -> int:
    """Satırların top/rank/pool/tie değerlerini anlık havuza göre yeniden yazar.

    codes: havuzdaki ligler; None = her oyuncunun kendi ligi (lig başına ayrı havuz).
    by_position: True ise havuz mevkiye göre ayrılır; False ise ("Tüm mevkiler" seçiliyken)
    bütün mevkiler tek havuzdadır. Her durumda havuz aynı sezon ve en az 900 dk oynayanlardır.
    Havuz büyüklüğünü (en büyük havuz) döndürür.
    """
    ranked = [s for s in stats if BY_KEY[s].rank_column]
    if not ranked or not rows:
        return 0
    per_league = codes is None
    if per_league:
        codes = sorted({r["league_code"] for r in rows})
    cols = ["league_code", "position", "season_year", "minutes"] + [BY_KEY[s].rank_column for s in ranked]
    where = ["league_code IN :codes", "minutes >= :pool_min"]
    params = {"codes": list(codes), "pool_min": MIN_MINUTES}
    if season is not None:
        where.append("season_year = :season")
        params["season"] = season
    pool_rows = _select(conn, cols, where, params, ["codes"])

    def key(r):
        return (r["season_year"], r["league_code"] if per_league else None,
                r["position"] if by_position else None)

    pools: dict[tuple, list[dict]] = defaultdict(list)
    for r in pool_rows:
        pools[key(r)].append(r)
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    biggest = max((len(v) for v in pools.values()), default=0)
    for (year, league, pos), players in groups.items():
        # Ayrıntılı mevkisi bilinmeyen oyuncu grubunun tamamıyla kıyaslanır (bkz. fn/positions.py)
        pool = [p for x in (pool_key(pos) if by_position else [None]) for p in pools.get((year, league, x), [])]
        for s in ranked:
            st = BY_KEY[s]
            col = st.rank_column
            vals = [p[col] for p in pool if p[col] is not None]
            res = rank_against_pool([m.get(col) for m in players], vals, st.higher_is_better)
            for m, rr in zip(players, res):
                (m[f"{s}_top"], m[f"{s}_rank"], m[f"{s}_pool"],
                 m[f"{s}_tie"]) = rr if rr else (None, None, None, None)
    return biggest


def _passes(row: dict, f: StatFilter) -> bool:
    col = _column(f.stat, f.kind)
    v = row.get(col)
    if v is None:
        return False
    if f.min is not None and v < f.min:
        return False
    if f.max is not None and v > f.max:
        return False
    return True


def _cell(row: dict, stat: str) -> dict:
    st = BY_KEY[stat]
    kind = main_kind(stat)
    return dict(
        value=row.get(_column(stat, kind)),
        total=row.get(st.key) if st.per90 else None,
        season=row.get(st.key),                                   # sezon değeri (toplam ya da oran)
        p90=row.get(f"{st.key}_p90") if st.per90 else None,
        top=row.get(f"{st.key}_top") if st.ranked else None,
        rank=row.get(f"{st.key}_rank") if st.ranked else None,
        pool=row.get(f"{st.key}_pool") if st.ranked else None,
        tie=row.get(f"{st.key}_tie") if st.ranked else None,
    )


def search(conn, q: Query) -> dict:
    if not table_ready(conn):
        return dict(ready=False, total=0, rows=[], columns=[], warnings=[])
    avail = availability(conn)
    warnings = []
    active: list[StatFilter] = []
    for f in q.filters:
        if f.stat not in BY_KEY or _column(f.stat, f.kind) is None:
            continue
        if f.min is None and f.max is None:
            continue
        if avail.get(f.stat, 0) == 0:
            warnings.append(f"{BY_KEY[f.stat].name_tr}: bu stat için henüz veri yok, filtre kimseyi elemedi.")
            continue
        active.append(f)

    shown = [c for c in dict.fromkeys(q.columns) if c in BY_KEY]
    for f in q.filters:
        if f.stat in BY_KEY and f.stat not in shown:
            shown.append(f.stat)
    sort_stat, sort_kind = None, None
    if q.sort and ":" in q.sort:
        sort_stat, sort_kind = q.sort.split(":", 1)
        if sort_stat not in BY_KEY or _column(sort_stat, sort_kind) is None:
            sort_stat = None
    combo = [c for c in dict.fromkeys(q.combo) if c in BY_KEY and BY_KEY[c].ranked]
    needed = list(dict.fromkeys(shown + [f.stat for f in active] + combo
                                + ([sort_stat] if sort_stat else [])))

    cols = list(BASE_COLUMNS)
    for s in needed:
        st = BY_KEY[s]
        cols.append(st.key)
        if st.per90:
            cols.append(f"{st.key}_p90")
        if st.ranked:
            cols += [f"{st.key}_top", f"{st.key}_rank", f"{st.key}_pool", f"{st.key}_tie"]

    where, params, expanding = _base_where(q)
    rows = _select(conn, cols, where, params, expanding)
    similar_names = False
    if not rows and q.name.strip():
        # Ad tam tutmadıysa yazım hatası olabilir: benzer adlı oyuncuları göster
        ids = [r["player_id"] for _, r in fuzzy_players(conn, fold(q.name).split()[:5])][:50]
        if ids:
            where, params, expanding = _base_where(Query(**{**q.__dict__, "name": ""}))
            where.append("player_id IN :fz")
            params["fz"] = ids
            rows = _select(conn, cols, where, params, expanding + ["fz"])
            similar_names = bool(rows)

    tags = L.by_row(conn)
    for r in rows:
        r.update(tags.get(r["row_id"], L.EMPTY))
    if q.label:
        rows = [r for r in rows if q.label in r["label_keys"]]

    pool_codes = _pool_codes(q)
    pool_size = None
    # Kıyas: "position" = oyuncu kendi mevkisindekilerle (mevkisinde sıra dışı),
    # "all" = mevki ayırmadan herkesle (mutlak en iyi). Mevki seçili olsa da ikisi de geçerli.
    by_position = q.compare != "all"
    if pool_codes is not None or not by_position:
        pool_size = _rerank(conn, rows, needed, pool_codes, q.season, by_position=by_position)

    rows = [r for r in rows if all(_passes(r, f) for f in active)]
    for r in rows:
        r["combo"] = combo_score(r, combo)

    # Sıralama: boş değerler her zaman sonda
    if q.sort == "combo" and combo:
        key_fn = lambda r: r.get("combo")  # noqa: E731
    elif sort_stat:
        col = _column(sort_stat, sort_kind)
        key_fn = lambda r: r.get(col)  # noqa: E731
    elif q.sort in ("player_name", "minutes", "overall", *INFO_KEYS, *L.KEYS):
        col = q.sort
        key_fn = lambda r: r.get(col)  # noqa: E731
    else:
        key_fn = lambda r: r.get("minutes")  # noqa: E731
    filled = [r for r in rows if key_fn(r) is not None]
    empty = [r for r in rows if key_fn(r) is None]
    filled.sort(key=key_fn, reverse=q.desc)
    rows = filled + empty

    total = len(rows)
    size = max(1, min(q.page_size, 500))
    page = max(1, q.page)
    chunk = rows[(page - 1) * size: page * size]
    out_rows = []
    for r in chunk:
        out_rows.append(dict(
            **{c: r.get(c) for c in BASE_COLUMNS},
            **{c: r.get(c) for c in (*L.KEYS, "role_approx", "role_note")},
            cells={s: _cell(r, s) for s in shown},
            combo=r.get("combo"),
        ))
    return dict(
        ready=True, total=total, page=page, page_size=size, rows=out_rows,
        columns=[dict(key=s, name=BY_KEY[s].name_tr, kind=main_kind(s), unit=BY_KEY[s].unit,
                      has_data=avail.get(s, 0) > 0, ranked=BY_KEY[s].ranked) for s in shown],
        pool=q.pool, pool_leagues=pool_codes, pool_size=pool_size, warnings=warnings,
        combo=combo, pool_by_position=by_position, similar_names=similar_names,
    )


def combo_score(row: dict, stats: list[str]) -> float | None:
    """Birleşik puan (0-100, yüksek = iyi): seçilen statlardaki "en iyi %X" değerlerinin
    ortalaması, ters çevrilmiş halde: 100 − ortalama(en iyi %).

    Statların birimleri farklı (gol sayısı, yüzde...) olduğu için ham değerler toplanmaz;
    her stat önce havuzdaki yerine (yüzdeliğe) çevrilir, sonra ortalaması alınır. Böylece her
    stat eşit ağırlık taşır. Örnek: golde en iyi %10, şut isabetinde en iyi %20, ikili
    kazanmada en iyi %30 olan oyuncunun puanı 100 − 20 = 80. Seçilen statlardan biri bile
    boşsa puan boş kalır (oyuncu listenin sonuna düşer).
    """
    if not stats:
        return None
    tops = [row.get(f"{s}_top") for s in stats]
    if any(t is None for t in tops):
        return None
    return round(100 - sum(tops) / len(tops), 1)


def all_rows(conn, q: Query) -> tuple[list[dict], list[dict]]:
    """CSV için: sayfalamasız, tüm sonuçlar."""
    q2 = Query(**{**q.__dict__, "page": 1, "page_size": 10**9})
    res = search(conn, q2)
    return res["rows"], res["columns"]


def player_detail(conn, row_id: int) -> dict | None:
    """Oyuncu profili: bir satırın tüm statları, kategorilere göre (kendi ligi havuzu)."""
    if not table_ready(conn):
        return None
    rows = _select(conn, ["*"], ["row_id = :id"], {"id": row_id}, [])
    if not rows:
        return None
    r = rows[0]
    other = _select(conn, ["row_id", "season_label", "league_name", "team_name", "minutes"],
                    ["player_id = :pid"], {"pid": r["player_id"]}, [])
    enabled = features.FEATURES["roles"]["enabled"]
    labels = roles.labels(r, _select(conn, ["*"] if enabled else ["position", "season_year", "minutes"],
                                     ["player_id = :pid"], {"pid": r["player_id"]}, []), enabled)
    groups: dict[str, list] = defaultdict(list)
    for st in STATS:
        if st.positions and r.get("position") not in st.positions:
            continue
        groups[st.category].append(dict(key=st.key, name=st.name_tr, unit=st.unit, note=st.note,
                                        source=SOURCE_NAMES.get(st.source, st.source),
                                        **_cell(r, st.key), season_total=r.get(st.key)))
    return dict(
        info={c: r.get(c) for c in BASE_COLUMNS},
        position=dict(source=r.get("position_source"), detail=r.get("position_detail"),
                      source_name=POSITION_SOURCES.get(r.get("position_source"))),
        overall=overall_detail(r),
        seasons=sorted(other, key=lambda x: x["season_label"] or "", reverse=True),
        labels=labels,
        categories=[dict(name=c, stats=groups[c]) for c in CATEGORY_ORDER if c in groups],
    )


def overall_detail(r: dict) -> dict | None:
    """Profildeki "puan nereden geldi" dökümü."""
    if r.get("overall") is None:
        return None
    parts = json.loads(r.get("overall_detail") or "[]")
    for p in parts:
        st = BY_KEY.get(p["stat"])
        p["name"] = st.name_tr if st else p["stat"]
        p["per90"] = bool(st and st.per90)
        p["lower_better"] = bool(st and not st.higher_is_better)
    return dict(
        overall=r["overall"], season=r.get("overall_season"), prev=r.get("overall_prev"),
        prev_label=r.get("overall_prev_label"), model=OV.MODEL_NAMES.get(r.get("overall_model"), ""),
        base=r.get("overall_base"), bonus=r.get("overall_bonus"), conf=r.get("overall_conf"),
        mult=r.get("overall_mult"), coef=OV.LEAGUE_COEF.get(r.get("league_code") or ""),
        league_effect=OV.LEAGUE_EFFECT, bonus_top=OV.BONUS_TOP, bonus_max=OV.BONUS_MAX,
        season_weights=list(OV.SEASON_WEIGHTS), parts=parts,
    )


# ---------------------------------------------------------------- ana sayfa

HOME_LISTS = [
    # (başlık, yaş alt sınırı, yaş üst sınırı)
    ("23 yaş altı en iyi 10", None, 23),
    ("34 yaş üstü en iyi 10", 34, None),
    ("19 yaş altı en iyi 10", None, 19),
]


def home(conn) -> dict:
    """Ana sayfa: veri durumu ve hazır "en iyi 10" listeleri.

    "En iyi" = son sezonda en az 900 dakika oynayanlar arasında en yüksek overall puan
    (lig çarpanı dahil, bkz. fn/overall.py). Lig ayırmadan tüm ligler birlikte.
    """
    if not table_ready(conn):
        return dict(ready=False)
    n_players, n_leagues = conn.execute(text(
        "SELECT COUNT(DISTINCT player_id), COUNT(DISTINCT league_code) FROM player_search")).one()
    last = None
    if inspect(conn).has_table("raw_responses"):
        last = conn.execute(text("SELECT MAX(fetched_at) FROM raw_responses")).scalar()
    season = conn.execute(text(
        "SELECT season_year, MAX(season_label) FROM player_search "
        "GROUP BY season_year ORDER BY season_year DESC LIMIT 1")).first()
    lists = []
    for title, a_min, a_max in HOME_LISTS:
        res = search(conn, Query(season=season[0] if season else None, age_min=a_min, age_max=a_max,
                                 include_low=False, columns=["rating"], sort="overall",
                                 desc=True, page_size=10))
        lists.append(dict(title=title, rows=[dict(
            row_id=r["row_id"], player_name=r["player_name"], age=r["age"], position=r["position"],
            team_name=r["team_name"], league_name=r["league_name"], minutes=r["minutes"],
            overall=r["overall"], rating=r["cells"]["rating"]["season"])
            for r in res["rows"] if r["overall"] is not None]))
    return dict(ready=True, players=n_players, leagues=n_leagues,
                season_label=season[1] if season else None,
                last_update=str(last)[:16] if last else None, lists=lists)


_SUGGEST_COLS = ("row_id, player_id, player_name, age, position, team_name, league_name, season_label, "
                 "season_year, minutes, name_key")
_name_index_cache: dict[str, tuple] = {}


def _latest_per_player(rows) -> dict[int, dict]:
    """Oyuncu başına tek satır: en son sezon, en çok dakika (satırlar o sırayla gelmeli)."""
    out: dict[int, dict] = {}
    for r in rows:
        out.setdefault(r["player_id"], dict(r))
    return out


def _name_index(conn) -> tuple[dict[str, set[int]], dict[int, dict]]:
    """Yazım hatalı arama için: isimlerdeki her kelime -> oyuncular. Tablo değişince yenilenir."""
    stamp = tuple(conn.execute(text("SELECT COUNT(*), MAX(row_id) FROM player_search")).one())
    cached = _name_index_cache.get("v")
    if cached and cached[0] == stamp:
        return cached[1], cached[2]
    players = _latest_per_player(conn.execute(text(
        f"SELECT {_SUGGEST_COLS} FROM player_search ORDER BY season_year DESC, minutes DESC")).mappings())
    tokens: dict[str, set[int]] = defaultdict(set)
    for pid, r in players.items():
        for t in _tokens(r["name_key"]):
            tokens[t].add(pid)
    _name_index_cache["v"] = (stamp, tokens, players)
    return tokens, players


def _tokens(name_key: str | None) -> list[str]:
    return [t for t in (name_key or "").replace(".", " ").replace("-", " ").replace("'", " ").split() if len(t) > 1]


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Levenshtein uzaklığı (harf ekleme/silme/değiştirme sayısı); limit aşılınca erken çıkar."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def _word_distance(word: str, token: str) -> int:
    """Aranan kelime ile isimdeki kelime arasındaki hata sayısı. Kelime yazılırken (yarım)
    de eşleşsin diye isim kelimesinin baş kısmıyla da karşılaştırılır."""
    limit = 1 if len(word) < 6 else 2
    if word in token:
        return 0
    if word[0] != token[0]:      # ilk harf yanlış yazılan isimler nadir; gürültüyü keser
        return limit + 1
    d = _edit_distance(word, token, limit)
    if len(token) > len(word):
        d = min(d, _edit_distance(word, token[:len(word)], limit))
    return d


def fuzzy_players(conn, words: list[str]) -> list[tuple[int, dict]]:
    """Yazım hatasına dayanıklı eşleşme: her aranan kelime, ismin bir kelimesine en fazla
    1 (5 harfli kelimede) ya da 2 harf farkla uymalı; 5 harften kısa kelimeler aynen geçmeli. Dönen: (toplam hata, oyuncu satırı)."""
    if not words or max(len(w) for w in words) < 5:
        return []    # çok kısa yazımda benzer ad önermek gürültü olur
    tokens, players = _name_index(conn)
    best: dict[int, int] | None = None
    for w in words:
        hits: dict[int, int] = {}
        for t, pids in tokens.items():
            d = (0 if w in t else 9) if len(w) < 5 else _word_distance(w, t)
            if d <= (1 if len(w) < 6 else 2):
                for pid in pids:
                    if d < hits.get(pid, 99):
                        hits[pid] = d
        best = hits if best is None else {p: best[p] + d for p, d in hits.items() if p in best}
        if not best:
            return []
    return sorted(((d, players[p]) for p, d in best.items()), key=lambda x: (x[0], -(x[1]["minutes"] or 0)))


def suggest(conn, text_: str, limit: int = 8) -> list[dict]:
    """Yazarken çıkan öneriler: adı eşleşen oyuncular, her oyuncunun en son sezonu (tek satır).
    Tam eşleşme yetmezse yazım hatalı isimler için benzer adlar eklenir (similar=True)."""
    words = fold(text_).split()[:5]
    if not words or not table_ready(conn) or len(" ".join(words)) < 2:
        return []
    where = " AND ".join(f"name_key LIKE :w{i}" for i in range(len(words)))
    params = {f"w{i}": f"%{w}%" for i, w in enumerate(words)}
    out = list(_latest_per_player(conn.execute(text(
        f"SELECT {_SUGGEST_COLS} FROM player_search WHERE " + where +
        " ORDER BY season_year DESC, minutes DESC"), params).mappings()).values())
    # Adı aranan kelimeyle başlayanlar önce, sonra çok oynayanlar
    first = words[0]
    out.sort(key=lambda r: (not any(p.startswith(first) for p in _tokens(r["name_key"])),
                            -(r["minutes"] or 0)))
    out = [dict(r, similar=False) for r in out[:limit]]
    if len(out) < limit:
        have = {r["player_id"] for r in out}
        for _, r in fuzzy_players(conn, words):
            if r["player_id"] not in have:
                out.append(dict(r, similar=True))
            if len(out) >= limit:
                break
    return [{k: v for k, v in r.items() if k != "name_key"} for r in out]
