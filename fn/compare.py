"""Oyuncu karşılaştırma: seçilen 2-3 oyuncunun statları ve yüzdelikleri yan yana.

Yöntem (şeffaf):
  - Her stat için oyuncunun sezon değeri, 90 dk hali ve yüzdeliği (0-100, 100 = en iyi) gösterilir.
  - Yüzdelik havuzu iki türlü seçilebilir:
      "own"  her oyuncu kendi ligi + sezonu + mevkisindeki havuza göre (profil ekranıyla aynı sayılar)
      "all"  aynı sezon + mevki, TÜM ligler tek havuz (farklı liglerden oyuncular aynı ölçekte)
    Her iki durumda havuz en az 900 dk oynayanlardır; daha az oynayan da havuza göre sıralanır.
  - Bir statta "önde" olan: yüzdeliği en yüksek oyuncu (sıralanmayan toplamlarda ham değer).
    Yüzdelikler arasında 3 puandan az fark varsa "başa baş" sayılır, kimse önde yazılmaz.
  - Radar grafiği: ilk oyuncunun mevkisi için benzer oyuncu ekranının kullandığı ana statlar.
Lig gücü yüzdeliğe girmez; her oyuncunun lig katsayısı ve overall puanı ayrıca gösterilir.
"""
from collections import defaultdict

from sqlalchemy import bindparam, text

from fn import overall as OV
from fn.positions import pool_key
from fn.ranking import MIN_MINUTES, TIE_WARN_PCT, rank_against_pool
from fn.stats_catalog import BY_KEY, STATS

MAX_PLAYERS = 3
LEAD_MARGIN = 3          # yüzdelik farkı bundan küçükse "başa baş"
RADAR_MAX = 8
POOLS = {"own": "Kendi ligi ve mevkisi", "all": "Tüm ligler, aynı mevki"}
CATEGORY_ORDER = ["Oyun süresi", "Hücum", "Pas", "Top taşıma", "Savunma", "Disiplin", "Kaleci"]
BRIEF = ("row_id", "player_id", "player_name", "age", "position", "nationality", "height_cm", "preferred_foot",
         "team_name", "league_code", "league_name", "season_label", "season_year", "minutes", "minutes_band",
         "overall", "overall_mult")


def _rows(conn, row_ids: list[int]) -> dict[int, dict]:
    q = text("SELECT * FROM player_search WHERE row_id IN :ids").bindparams(bindparam("ids", expanding=True))
    return {r["row_id"]: dict(r) for r in conn.execute(q, {"ids": row_ids}).mappings()}


def _all_league_pcts(conn, players: list[dict], stats: list[str]) -> None:
    """Her oyuncuya `_all[stat] = (top, rank, pool, tie)` yazar: aynı sezon + mevki, tüm ligler."""
    cols = sorted({BY_KEY[s].rank_column for s in stats})
    by_key: dict[tuple, list[dict]] = defaultdict(list)
    for p in players:
        by_key[(p["season_year"], p["position"])].append(p)
    for (season, pos), members in by_key.items():
        sql = "SELECT minutes, " + ", ".join(f'"{c}"' for c in cols) + \
              " FROM player_search WHERE season_year = :season AND position IN :pos AND minutes >= :m"
        pool = [dict(r) for r in conn.execute(
            text(sql).bindparams(bindparam("pos", expanding=True)),
            {"season": season, "pos": pool_key(pos), "m": MIN_MINUTES}).mappings()]
        for s in stats:
            st = BY_KEY[s]
            col = st.rank_column
            vals = [r[col] for r in pool if r[col] is not None]
            res = rank_against_pool([m.get(col) for m in members], vals, st.higher_is_better)
            for m, rr in zip(members, res):
                m.setdefault("_all", {})[s] = rr


def _cell(p: dict, s: str, pool: str) -> dict:
    st = BY_KEY[s]
    if st.ranked:
        if pool == "all":
            rr = p.get("_all", {}).get(s)
            top, rank, size, tie = rr if rr else (None, None, None, None)
        else:
            top, rank, size, tie = (p.get(f"{s}_top"), p.get(f"{s}_rank"), p.get(f"{s}_pool"), p.get(f"{s}_tie"))
    else:
        top = rank = size = tie = None
    return dict(
        season=p.get(s),
        p90=p.get(f"{s}_p90") if st.per90 else None,
        pct=None if top is None else round(max(0.0, 100 - top), 1),
        rank=rank, pool=size, tie=tie, tie_warn=bool(tie is not None and tie >= TIE_WARN_PCT),
    )


def _leader(cells: list[dict], st) -> int | None:
    """Önde olan oyuncunun sırası (0, 1, 2); başa baş ya da veri eksikse None."""
    raw = [c["p90"] if st.per90 else c["season"] for c in cells]
    if st.ranked:
        vals = [(c["pct"], i) for i, c in enumerate(cells) if c["pct"] is not None]
        margin = LEAD_MARGIN
    else:
        sign = 1 if st.higher_is_better else -1
        vals = [(sign * c["season"], i) for i, c in enumerate(cells) if c["season"] is not None]
        margin = 1e-9
    if len(vals) < 2:
        return None
    vals.sort(reverse=True)
    if vals[0][0] - vals[1][0] < margin:
        return None
    # Ham değerler aynıysa (ör. ikisi de 0 penaltı golü) yüzdelik farkı yuvarlamadandır: önde yok
    if st.ranked and raw[vals[0][1]] is not None and raw[vals[0][1]] == raw[vals[1][1]]:
        return None
    return vals[0][1]


def compare(conn, row_ids: list[int], pool: str = "own", available: set[str] | None = None) -> dict | None:
    from fn.similar import profile_weights
    from fn.web.search import availability, table_ready
    if not table_ready(conn):
        return None
    pool = pool if pool in POOLS else "own"
    ids = list(dict.fromkeys(int(i) for i in row_ids))[:MAX_PLAYERS]
    found = _rows(conn, ids)
    players = [found[i] for i in ids if i in found]
    missing = [i for i in ids if i not in found]
    if available is None:
        available = {k for k, n in availability(conn).items() if n > 0}
    positions = {p["position"] for p in players}

    stats = [st for st in STATS if st.key in available and not st.broken
             and (not st.positions or positions & set(st.positions))]
    if pool == "all" and players:
        _all_league_pcts(conn, players, [st.key for st in stats if st.ranked])

    wins = [0] * len(players)
    groups: dict[str, list] = defaultdict(list)
    for st in stats:
        cells = [_cell(p, st.key, pool) for p in players]
        if all(c["season"] is None for c in cells):
            continue
        lead = _leader(cells, st)
        if lead is not None and st.ranked:
            wins[lead] += 1
        groups[st.category].append(dict(
            key=st.key, name=st.name_tr, unit=st.unit, per90=st.per90, ranked=st.ranked,
            lower_better=not st.higher_is_better, note=st.note, cells=cells, leader=lead))

    radar = []
    if players:
        w = profile_weights(players[0]["position"], available)
        for s, _ in sorted(w.items(), key=lambda x: -x[1])[:RADAR_MAX]:
            cells = [_cell(p, s, pool) for p in players]
            if sum(c["pct"] is not None for c in cells) >= 1:
                radar.append(dict(key=s, name=BY_KEY[s].name_tr, per90=BY_KEY[s].per90,
                                  pcts=[c["pct"] for c in cells]))

    out_players = []
    for p, n in zip(players, wins):
        others = conn.execute(text("SELECT row_id, season_label, league_name, team_name, minutes FROM player_search "
                                   "WHERE player_id = :pid ORDER BY season_year DESC, minutes DESC"),
                              {"pid": p["player_id"]}).mappings().all()
        out_players.append(dict(**{k: p.get(k) for k in BRIEF}, league_coef=OV.LEAGUE_COEF.get(p.get("league_code") or ""),
                                leads=n, seasons=[dict(r) for r in others]))

    notes = []
    if len(positions) > 1:
        notes.append("Oyuncular farklı mevkilerde: her biri kendi mevkisindeki havuza göre yüzdelik alır, "
                     "radar ilk oyuncunun mevkisinin statlarını gösterir.")
    if pool == "own" and len({p["league_code"] for p in players}) > 1:
        notes.append("Farklı liglerden oyuncular kendi liglerine göre yüzdelik alır. Aynı ölçekte görmek için "
                     "\"Tüm ligler\" havuzunu seç; lig gücü için katsayıya bak.")
    if any(p.get("minutes_band") for p in players):
        notes.append("900 dakikanın altında oynayan oyuncunun yüzdelikleri az maça dayanır, dikkatle oku.")
    if any(p["season_year"] != players[0]["season_year"] for p in players):
        notes.append("Oyuncular farklı sezonlardan: her biri kendi sezonunun havuzuna göre yüzdelik alır.")

    return dict(
        pool=pool, pool_name=POOLS[pool], pools=[dict(key=k, name=v) for k, v in POOLS.items()],
        players=out_players, missing=missing, notes=notes, radar=radar, lead_margin=LEAD_MARGIN,
        categories=[dict(name=c, stats=groups[c]) for c in CATEGORY_ORDER if c in groups]
                   + [dict(name=c, stats=v) for c, v in groups.items() if c not in CATEGORY_ORDER],
    )
