"""Benzer oyuncu bul: seçilen oyuncunun stat profiline en çok benzeyen oyuncular.

Yöntem (şeffaf, açıklanabilir):
  1. Profil statları mevkiye göre seçilir (PROFILE_STATS, ağırlıklı). Sonradan ücretli statlar
     (xG, progresif pas...) dolarsa overall'ın "tam" tablosundaki statlar da kendiliğinden
     1 ağırlıkla eklenir. Verisi hiç olmayan stat atlanır.
  2. Her stat yüzdeliğe çevrilir (0-100, 100 = en iyi): aynı sezon + aynı mevki, TÜM ligler
     birlikte, en az 900 dk oynayanlar havuzu. Böylece farklı liglerden oyuncular aynı ölçekte.
     Sayısal statlar 90 dakikalık haliyle, oranlar (ör. ikili kazanma %) olduğu gibi kullanılır.
  3. Fark = statlardaki yüzdelik farklarının ağırlıklı ortalaması. Benzerlik = 100 − fark.
     Aday oyuncuda bazı statlar boşsa ağırlık kalanlara dağılır; ağırlığın en az %60'ı
     dolu olmalı.
  4. Sonuç: en benzer oyuncular, her biri için en çok benzediği ve en çok ayrıştığı statlar.

Lig gücü burada çarpan olarak girmez (benzerlik "oyun tarzı + havuzdaki yer"); bunun yerine
"daha düşük katsayılı liglerden" seçeneğiyle ucuz liglerde aranabilir.
"""
from sqlalchemy import bindparam, text

from fn import overall as OV
from fn.positions import pool_key
from fn.ranking import MIN_MINUTES, rank_against_pool
from fn.stats_catalog import BY_KEY

PROFILE_STATS: dict[str, dict[str, int]] = {
    "Stoper": {
        "interceptions": 2, "blocks": 2, "duels": 1, "duel_success": 2, "tackles": 2, "passes": 2,
        "fouls_committed": 1, "dribbles_attempted": 1, "np_goals": 1,
    },
    "Bek": {
        "tackles": 2, "interceptions": 2, "key_passes": 2, "dribbles_attempted": 2, "assists": 1,
        "duels": 1, "duel_success": 1, "blocks": 1, "passes": 2, "fouls_drawn": 1, "fouls_committed": 1,
    },
    "Defansif OS": {
        "tackles": 2, "interceptions": 2, "passes": 3, "duels": 1, "duel_success": 2, "blocks": 1,
        "key_passes": 1, "dribbles_attempted": 1, "fouls_committed": 1, "shots": 1,
    },
    "Merkez OS": {
        "key_passes": 3, "passes": 2, "assists": 2, "np_goals": 2, "shots": 2, "dribbles_attempted": 2,
        "dribbles_completed": 1, "tackles_interceptions": 2, "duels": 1, "duel_success": 1,
        "fouls_drawn": 1,
    },
    "Kanat": {
        "dribbles_attempted": 3, "dribbles_completed": 1, "key_passes": 3, "assists": 2, "np_goals": 2,
        "shots": 2, "shots_on_target": 1, "fouls_drawn": 1, "duel_success": 1, "passes": 1,
        "tackles_interceptions": 1,
    },
    "Santrafor": {
        "np_goals": 3, "shots": 2, "shots_on_target": 1, "goals_per_shot": 1, "assists": 1, "key_passes": 2,
        "dribbles_attempted": 1, "duels": 2, "duel_success": 1, "fouls_drawn": 1, "passes": 1,
    },
    # Aşağıdaki gruplar sadece ayrıntılı mevkisi henüz bilinmeyen oyuncular için
    "Forvet": {
        "np_goals": 3, "shots": 2, "shots_on_target": 1, "assists": 2, "key_passes": 2,
        "dribbles_attempted": 2, "dribbles_completed": 1, "fouls_drawn": 1, "duels": 1,
        "duel_success": 1, "tackles_interceptions": 1, "passes": 1,
    },
    "Orta saha": {
        "key_passes": 2, "passes": 2, "assists": 1, "np_goals": 1, "shots": 1,
        "dribbles_attempted": 1, "dribbles_completed": 1, "tackles": 2, "interceptions": 2,
        "duels": 1, "duel_success": 1, "fouls_drawn": 1, "fouls_committed": 1,
    },
    "Defans": {
        "tackles": 2, "interceptions": 2, "blocks": 2, "duels": 1, "duel_success": 2, "passes": 2,
        "key_passes": 1, "dribbles_attempted": 1, "fouls_committed": 1, "np_goals": 1,
    },
    "Kaleci": {
        "save_pct": 3, "saves": 2, "goals_conceded": 2, "passes": 1, "penalties_saved": 1,
    },
}
MIN_COVERAGE = 0.6      # aday oyuncuda profil ağırlığının en az bu kadarı dolu olmalı
DEFAULT_MIN_MINUTES = 900


def _check() -> None:
    for pos, w in PROFILE_STATS.items():
        for k in w:
            assert k in BY_KEY and BY_KEY[k].rank_column, f"{pos}: {k} sıralanan bir stat değil"


_check()


def profile_weights(position: str | None, available: set[str]) -> dict[str, int]:
    """Bu mevki için kullanılacak statlar ve ağırlıkları (verisi olanlar)."""
    base = dict(PROFILE_STATS.get(position or "", {}))
    for k in OV.WEIGHTS_FULL.get(position or "", {}):
        base.setdefault(k, 1)
    return {k: w for k, w in base.items() if k in available}


def _percentiles(rows: list[dict], pool_rows: list[dict], stats: list[str]) -> None:
    """rows içindeki her satıra `_pct[stat]` (0-100, yüksek = iyi) yazar."""
    for s in stats:
        st = BY_KEY[s]
        col = st.rank_column
        pool = [p[col] for p in pool_rows if p.get(col) is not None and (p["minutes"] or 0) >= MIN_MINUTES]
        res = rank_against_pool([r.get(col) for r in rows], pool, st.higher_is_better)
        for r, rr in zip(rows, res):
            r.setdefault("_pct", {})[s] = None if rr is None else round(100 - rr[0], 1)


def find_similar(conn, row_id: int, *, leagues: list[str] | None = None, age_min: int | None = None,
                 age_max: int | None = None, min_minutes: int | None = DEFAULT_MIN_MINUTES,
                 cheaper: bool = False, other_leagues: bool = False, limit: int = 25,
                 available: set[str] | None = None) -> dict | None:
    from fn.web.search import availability, table_ready
    if not table_ready(conn):
        return None
    target = conn.execute(text("SELECT * FROM player_search WHERE row_id = :id"), {"id": row_id}).mappings().first()
    if target is None:
        return None
    target = dict(target)
    pos, season = target.get("position"), target.get("season_year")
    if available is None:
        available = {k for k, n in availability(conn).items() if n > 0}
    weights = profile_weights(pos, available)
    base = dict(target=_brief(target), position=pos, season_label=target.get("season_label"))
    if not pos or not weights:
        return dict(**base, features=[], rows=[], total=0,
                    message="Bu oyuncunun mevkisi belli değil, benzerlik hesaplanamıyor.")

    stats = list(weights)
    cols = {"row_id", "player_id", "player_name", "age", "position", "team_name", "league_code",
            "league_name", "season_label", "minutes", "minutes_band", "overall", "nationality"}
    cols |= {BY_KEY[s].rank_column for s in stats}
    sql = "SELECT " + ", ".join(f'"{c}"' for c in sorted(cols)) + \
          " FROM player_search WHERE position IN :pos AND season_year = :season"
    rows = [dict(r) for r in conn.execute(
        text(sql).bindparams(bindparam("pos", expanding=True)), {"pos": pool_key(pos), "season": season}).mappings()]
    _percentiles(rows, rows, stats)
    me = next((r for r in rows if r["row_id"] == row_id), None)
    if me is None:
        return dict(**base, features=[], rows=[], total=0, message="Oyuncu bulunamadı.")

    my_coef = OV.LEAGUE_COEF.get(target.get("league_code") or "")
    total_w = sum(weights.values())
    out = []
    for r in rows:
        if r["player_id"] == target["player_id"]:
            continue
        if leagues and r["league_code"] not in leagues:
            continue
        if other_leagues and r["league_code"] == target.get("league_code"):
            continue
        coef = OV.LEAGUE_COEF.get(r["league_code"] or "")
        if cheaper and (my_coef is None or coef is None or coef >= my_coef):
            continue
        if age_min is not None and (r["age"] is None or r["age"] < age_min):
            continue
        if age_max is not None and (r["age"] is None or r["age"] > age_max):
            continue
        if min_minutes and (r["minutes"] or 0) < min_minutes:
            continue
        diffs, used = [], 0
        for s, w in weights.items():
            a, b = me["_pct"].get(s), r["_pct"].get(s)
            if a is None or b is None:
                continue
            diffs.append((s, w, a, b, abs(a - b)))
            used += w
        if not diffs or used < MIN_COVERAGE * total_w:
            continue
        dist = sum(w * d for _, w, _, _, d in diffs) / used
        by_diff = sorted(diffs, key=lambda x: x[4])
        out.append(dict(
            **_brief(r), league_coef=coef, similarity=round(100 - dist, 1),
            closest=[_feat(x) for x in by_diff[:3]],
            furthest=[_feat(x) for x in by_diff[::-1][:3] if x[4] >= 15],
        ))
    out.sort(key=lambda x: -x["similarity"])
    # Devre arası transferde aynı oyuncunun iki takım satırı olabilir: en benzer olanı kalsın
    seen: set[int] = set()
    out = [x for x in out if not (x["player_id"] in seen or seen.add(x["player_id"]))]
    features = [dict(key=s, name=BY_KEY[s].name_tr, weight=w, per90=BY_KEY[s].per90,
                     pct=me["_pct"].get(s), value=me.get(BY_KEY[s].rank_column))
                for s, w in sorted(weights.items(), key=lambda x: -x[1])]
    return dict(**base, target_coef=my_coef, features=features, total=len(out), rows=out[:max(1, min(limit, 100))],
                message=None)


def _brief(r: dict) -> dict:
    return {k: r.get(k) for k in ("row_id", "player_id", "player_name", "age", "position", "team_name",
                                  "league_code", "league_name", "season_label", "minutes", "minutes_band",
                                  "overall", "nationality")}


def _feat(x) -> dict:
    s, _, a, b, _ = x
    return dict(key=s, name=BY_KEY[s].name_tr, me=a, them=b)

