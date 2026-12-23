"""Taktik tahtası için takım listesi ve kadrolar (Gerçek takımlar modu).

Kadro, veritabanındaki oyuncu-sezon kayıtlarından gelir (player_seasons + player_stats):
o sezon o takımda kaydı olan herkes. Forma numarası kaynakta yok; ekranda sırayla verilir.
"""
from collections import defaultdict

from sqlalchemy import inspect, select, text

from fn import db
from fn.positions import group_of

_STATS = ("minutes", "appearances", "starts", "bench", "rating")


def teams(conn, season: int | None = None) -> dict:
    """Sezonlar ve seçili sezonda lig lig takımlar (en az bir oyuncusu olanlar)."""
    S, L, T, PS = db.Season.__table__, db.League.__table__, db.Team.__table__, db.PlayerSeason.__table__
    seasons = sorted({r.year: r.label for r in conn.execute(
        select(S.c.year, S.c.label).join(PS, PS.c.season_id == S.c.id))}.items(), reverse=True)
    if not seasons:
        return {"seasons": [], "season": None, "leagues": []}
    year = season if season in dict(seasons) else seasons[0][0]
    rows = conn.execute(
        select(L.c.code, L.c.name, L.c.tier, T.c.id, T.c.name.label("team"), PS.c.player_id)
        .select_from(PS)
        .join(S, PS.c.season_id == S.c.id).join(L, S.c.league_id == L.c.id).join(T, PS.c.team_id == T.c.id)
        .where(S.c.year == year))
    leagues: dict[str, dict] = {}
    counts: dict[tuple[str, int], set] = defaultdict(set)
    names: dict[tuple[str, int], str] = {}
    for r in rows:
        leagues.setdefault(r.code, {"code": r.code, "name": r.name, "tier": r.tier})
        counts[(r.code, r.id)].add(r.player_id)
        names[(r.code, r.id)] = r.team
    out = []
    for code, lg in sorted(leagues.items(), key=lambda kv: (kv[1]["tier"], kv[1]["name"])):
        ts = [{"id": tid, "name": names[(c, tid)], "players": len(counts[(c, tid)])}
              for (c, tid) in counts if c == code]
        out.append({**lg, "teams": sorted(ts, key=lambda t: t["name"])})
    return {"seasons": [{"year": y, "label": lab} for y, lab in seasons], "season": year, "leagues": out}


def squad(conn, team_id: int, season: int) -> dict | None:
    """Takımın o sezonki oyuncuları: en çok ilk 11'de başlayan, eşitse en çok maç kadrosuna yazılan önce."""
    S, L, T, PS, P, ST = (db.Season.__table__, db.League.__table__, db.Team.__table__,
                          db.PlayerSeason.__table__, db.Player.__table__, db.PlayerStat.__table__)
    rows = list(conn.execute(
        select(PS.c.id, PS.c.position, PS.c.age, P.c.id.label("player_id"), P.c.name, T.c.name.label("team"),
               L.c.name.label("league"), S.c.label)
        .select_from(PS)
        .join(P, PS.c.player_id == P.c.id).join(T, PS.c.team_id == T.c.id)
        .join(S, PS.c.season_id == S.c.id).join(L, S.c.league_id == L.c.id)
        .where(PS.c.team_id == team_id, S.c.year == season)))
    if not rows:
        return None
    stats: dict[int, dict] = defaultdict(dict)
    for ps_id, key, value in conn.execute(
            select(ST.c.player_season_id, ST.c.stat_key, ST.c.value)
            .where(ST.c.player_season_id.in_([r.id for r in rows]), ST.c.stat_key.in_(_STATS))):
        stats[ps_id][key] = value
    detail = {}   # 7 mevki (fn/positions.py), arama tablosundan
    if inspect(conn).has_table("player_search"):
        detail = {r.player_id: r.position for r in conn.execute(text(
            "SELECT player_id, position FROM player_search WHERE season_year = :y AND league_name = :l"),
            {"y": season, "l": rows[0].league})}
    players = {}
    for r in rows:
        st = stats[r.id]
        p = {"player_id": r.player_id, "name": r.name, "position": detail.get(r.player_id) or r.position,
             "group": group_of(detail.get(r.player_id) or r.position), "age": r.age,
             "minutes": int(st.get("minutes") or 0), "appearances": int(st.get("appearances") or 0),
             "starts": int(st.get("starts") or 0),
             # maç kadrosuna yazılma: oynadığı maçlar + yedekte kalıp girmediği maçlar
             "squad": int(st.get("appearances") or 0) + int(st.get("bench") or 0),
             "rating": round(st["rating"], 2) if st.get("rating") else None}
        old = players.get(r.player_id)   # kaynakta aynı oyuncu iki kez gelirse çok oynayanı tut
        if old is None or p["minutes"] > old["minutes"]:
            players[r.player_id] = p
    ordered = sorted(players.values(), key=lambda p: (-p["starts"], -p["squad"], -p["minutes"], p["name"]))
    first = rows[0]
    return {"team": first.team, "league": first.league, "season_label": first.label, "players": ordered,
            "fetch": fetch_status(conn, team_id, season)}


def fetch_status(conn, team_id: int, season: int) -> dict | None:
    """Kadronun ne kadarı çekildi: kaynak oyuncuları sayfa sayfa (20'şer) verir, sıradaki sayfalar
    günlük görevle gelir. Ücretsiz plan en fazla 3 sayfa izin verir; fazlası hiç gelmez."""
    from fn.pipeline.fetch import MAX_PAGE
    E, J, R = db.ExternalId.__table__, db.FetchJob.__table__, db.RawResponse.__table__
    ids = {r.source_id for r in conn.execute(
        select(E.c.source_id).where(E.c.entity == "team", E.c.source == "api_football", E.c.internal_id == team_id))}
    if not ids:
        return None
    jobs = list(conn.execute(select(J.c.page, J.c.status).where(
        J.c.kind == "team_players", J.c.season_year == season, J.c.team_source_id.in_(ids))))
    if not jobs:
        return None
    total = None   # kaynaktaki toplam sayfa: 1. sayfanın cevabında yazar
    for rid, params in conn.execute(select(R.c.id, R.c.params).where(R.c.endpoint == "players").order_by(R.c.id.desc())):
        if str(params.get("team")) in ids and params.get("season") == season and params.get("page") == 1:
            body = conn.execute(select(R.c.body).where(R.c.id == rid)).scalar_one()
            total = (body.get("paging") or {}).get("total")
            break
    fill = list(conn.execute(select(J.c.kind, J.c.status).where(
        J.c.kind.in_(["team_fixtures", "lineup", "player_by_id"]), J.c.season_year == season,
        J.c.team_source_id.in_(ids))))
    return {"done": sum(1 for j in jobs if j.status == "done"), "planned": len(jobs),
            "total": total, "max": MAX_PAGE,
            # kadro tamamlama (bkz. fetch.py): planned yoksa henüz başlamadı
            "fill_planned": len(fill), "fill_pending": sum(1 for j in fill if j.status == "pending"),
            "fill_players": sum(1 for j in fill if j.kind == "player_by_id" and j.status == "done")}
