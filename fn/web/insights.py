"""Takım profili ve oyuncu gelişim çizgisi (altyapı; ekranda "Çok yakında").

Takım profili: bir takımın mevki mevki oyuncuları ve her mevkide, süre ağırlıklı ortalama
yüzdeliklere göre en güçlü / en zayıf statlar ("bu takımın sol bekine kim uyar" sorusunun
zemini). Takımın oyun tarzı (topla oynama, pres...) takım istatistikleri gelince eklenecek.

Gelişim çizgisi: oyuncunun sezon sezon overall'ı, dakikası ve profil statlarındaki yüzdeliği.
"Yükselen yıldızlar": art arda iki sezonda overall'ı en çok artan oyuncular.
"""
from collections import defaultdict

from sqlalchemy import text

from fn.similar import PROFILE_STATS
from fn.stats_catalog import BY_KEY


def _pct(row: dict, s: str) -> float | None:
    t = row.get(f"{s}_top")
    return None if t is None else round(100 - t, 1)


def _cols(stats) -> str:
    base = ["row_id", "player_id", "player_name", "age", "position", "team_name", "league_code", "league_name",
            "season_year", "season_label", "minutes", "overall"]
    extra = []
    for s in stats:
        extra.append(f"{s}_top")
        if BY_KEY[s].rank_column:
            extra.append(BY_KEY[s].rank_column)
    return ", ".join(f'"{c}"' for c in dict.fromkeys(base + extra))


def team_profile(conn, team_name: str, league_code: str, season: int) -> dict | None:
    stats = sorted({s for w in PROFILE_STATS.values() for s in w})
    rows = [dict(r) for r in conn.execute(text(
        f"SELECT {_cols(stats)} FROM player_search WHERE team_name = :t AND league_code = :l "
        "AND season_year = :s ORDER BY minutes DESC"), {"t": team_name, "l": league_code, "s": season}).mappings()]
    if not rows:
        return None
    by_pos: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_pos[r["position"] or "Belirsiz"].append(r)
    positions = []
    for pos, players in by_pos.items():
        prof = []
        for s in PROFILE_STATS.get(pos, {}):
            vals = [(_pct(p, s), p["minutes"] or 0) for p in players]
            vals = [(v, m) for v, m in vals if v is not None and m > 0]
            if not vals:
                continue
            avg = sum(v * m for v, m in vals) / sum(m for _, m in vals)
            prof.append(dict(stat=s, name=BY_KEY[s].name_tr, pct=round(avg, 1)))
        prof.sort(key=lambda x: -x["pct"])
        positions.append(dict(position=pos, minutes=sum(p["minutes"] or 0 for p in players),
                              players=[dict(row_id=p["row_id"], player_name=p["player_name"], age=p["age"],
                                            minutes=p["minutes"], overall=p["overall"]) for p in players],
                              strengths=prof[:3], weaknesses=prof[::-1][:3]))
    return dict(team_name=team_name, league_name=rows[0]["league_name"], season_label=rows[0]["season_label"],
                positions=positions, style=None)


def progression(conn, player_id: int) -> dict:
    stats = sorted({s for w in PROFILE_STATS.values() for s in w})
    rows = [dict(r) for r in conn.execute(text(
        f"SELECT {_cols(stats)} FROM player_search WHERE player_id = :p ORDER BY season_year, minutes DESC"),
        {"p": player_id}).mappings()]
    seasons = []
    for r in rows:
        keys = PROFILE_STATS.get(r["position"] or "", {})
        seasons.append(dict(row_id=r["row_id"], season_year=r["season_year"], season_label=r["season_label"],
                            team_name=r["team_name"], league_name=r["league_name"], minutes=r["minutes"],
                            overall=r["overall"],
                            stats=[dict(stat=s, name=BY_KEY[s].name_tr, pct=_pct(r, s),
                                        value=r.get(BY_KEY[s].rank_column)) for s in keys]))
    return dict(player_id=player_id, seasons=seasons,
                ready=len({s["season_year"] for s in seasons}) >= 2)


def rising(conn, limit: int = 20, min_minutes: int = 900) -> list[dict]:
    """Art arda iki sezonda overall'ı en çok artanlar (en az min_minutes oynamış olmalı)."""
    rows = [dict(r) for r in conn.execute(text(
        "SELECT row_id, player_id, player_name, age, position, team_name, league_name, season_year, "
        "season_label, minutes, overall FROM player_search WHERE overall IS NOT NULL AND minutes >= :m"),
        {"m": min_minutes}).mappings()]
    best: dict[tuple, dict] = {}
    for r in rows:   # oyuncu-sezon başına en çok oynanan satır
        k = (r["player_id"], r["season_year"])
        if k not in best or (r["minutes"] or 0) > (best[k]["minutes"] or 0):
            best[k] = r
    out = []
    for (pid, year), r in best.items():
        prev = best.get((pid, year - 1))
        if prev:
            out.append(dict(**r, prev_overall=prev["overall"], prev_label=prev["season_label"],
                            change=round(r["overall"] - prev["overall"], 1)))
    return sorted(out, key=lambda x: -x["change"])[:limit]
