"""Testler ve ekran denemesi için uydurma arama tablosu (gerçek oyuncu değildir)."""
import random

from sqlalchemy import MetaData

from fn.pipeline import derive
from fn.textnorm import fold

LEAGUES = [("BEL1", "Jupiler Pro League", "Belçika"), ("NED1", "Eredivisie", "Hollanda"),
           ("POR1", "Primeira Liga", "Portekiz"), ("TUR1", "Süper Lig", "Türkiye")]
POSITIONS = ["Kaleci", "Defans", "Orta saha", "Forvet"]


def make_rows(n_per_league: int = 60, seed: int = 7) -> list[dict]:
    rnd = random.Random(seed)
    rows = []
    pid = 0
    for code, name, country in LEAGUES:
        for i in range(n_per_league):
            pid += 1
            pos = POSITIONS[i % 4]
            minutes = rnd.choice([rnd.randint(100, 890), rnd.randint(900, 3200), rnd.randint(900, 3200)])
            apps = max(1, minutes // 80)
            f = minutes / 90
            att = {"Forvet": 1.0, "Orta saha": 0.5, "Defans": 0.15, "Kaleci": 0.0}[pos]
            raw = {
                "appearances": apps, "starts": max(0, apps - rnd.randint(0, 5)), "minutes": minutes,
                "goals": round(rnd.uniform(0, 0.6) * att * f), "assists": round(rnd.uniform(0, 0.3) * f * (att + .1)),
                "shots": round(rnd.uniform(0.2, 3) * att * f), "shots_on_target": round(rnd.uniform(0.1, 1.2) * att * f),
                "penalties_scored": 0, "penalties_missed": 0,
                "passes": round(rnd.uniform(15, 60) * f), "key_passes": round(rnd.uniform(0, 2.5) * f * (att + .2)),
                "dribbles_attempted": round(rnd.uniform(0, 4) * f * (att + .2)),
                "tackles": round(rnd.uniform(0.3, 3) * f), "interceptions": round(rnd.uniform(0.2, 2) * f),
                "blocks": round(rnd.uniform(0, 1) * f), "duels": round(rnd.uniform(4, 14) * f),
                "fouls_drawn": round(rnd.uniform(0, 2.5) * f), "fouls_committed": round(rnd.uniform(0, 2) * f),
                "yellow_cards": rnd.randint(0, 8), "red_cards": rnd.randint(0, 1),
                "rating": round(rnd.uniform(6.2, 7.6), 2),
            }
            raw["dribbles_completed"] = round(raw["dribbles_attempted"] * rnd.uniform(.3, .7))
            raw["duels_won"] = round(raw["duels"] * rnd.uniform(.35, .65))
            if pos == "Kaleci":
                raw.update(saves=round(rnd.uniform(1.5, 4) * f), goals_conceded=round(rnd.uniform(.7, 2) * f),
                           penalties_saved=rnd.randint(0, 2))
            rows.append({
                "player_id": pid, "player_name": f"Örnek Oyuncu {pid}",
                "age": rnd.randint(17, 37), "nationality": rnd.choice(["Belçika", "Brezilya", "Türkiye", "Gana", "Sırbistan"]),
                "height_cm": rnd.randint(168, 195), "weight_kg": rnd.randint(62, 90), "preferred_foot": None,
                "birth_date": f"{2024 - rnd.randint(17, 37)}-0{rnd.randint(1, 9)}-1{rnd.randint(0, 9)}", "team_name": f"{country} Takım {i % 12 + 1}", "team_count": 1,
                "league_code": code, "league_name": name, "country": country, "tier": 1,
                "season_year": 2024, "season_label": "2024/25", "position": pos, "team_matches": 34,
                "data_note": None, "_raw": raw,
            })
    derive._fill_values(rows)
    derive._fill_ranks(rows)
    derive._fill_overall(rows)
    # İsim araması için gerçek görünümlü birkaç ad (aksanlı / Türkçe harfli)
    for r, (short, full) in zip(rows, [("K. Mbappé", "Kylian Mbappé Lottin"), ("Ş. Güneş", "Şükrü Güneş"),
                                       ("İ. Yılmaz", "İlkay Yılmaz")]):
        r["player_name"] = short
        r["_full"] = full
    for i, r in enumerate(rows, start=1):
        r["row_id"] = i
        r["name_key"] = fold(" ".join(filter(None, [r["player_name"], r.get("_full")])))
    return rows


def write(engine, rows: list[dict]) -> None:
    md = MetaData()
    table = derive._search_table(md)
    table.drop(engine, checkfirst=True)
    table.create(engine)
    names = table.columns.keys()
    with engine.begin() as conn:
        conn.execute(table.insert(), [{c: r.get(c) for c in names} for r in rows])


def write_squads(n_players: int = 26, seed: int = 3) -> None:
    """Taktik tahtası için iki uydurma takım ve kadroları (asıl tablolara yazılır)."""
    from fn import db
    rnd = random.Random(seed)
    positions = ["Kaleci"] * 3 + ["Defans"] * 9 + ["Orta saha"] * 8 + ["Forvet"] * 6
    with db.session() as s:
        league = s.query(db.League).filter_by(code="TUR1").one()
        season = db.Season(league_id=league.id, year=2024, label="2024/25")
        s.add(season)
        for t in ("Örnek Spor", "Deneme FK"):
            team = db.Team(name=t)
            s.add(team)
            s.flush()
            for i in range(n_players):
                player = db.Player(name=f"{t.split()[0]} Oyuncu {i + 1}")
                s.add(player)
                s.flush()
                ps = db.PlayerSeason(player_id=player.id, season_id=season.id, team_id=team.id,
                                     position=positions[i % len(positions)], age=rnd.randint(18, 34))
                s.add(ps)
                s.flush()
                minutes = rnd.randint(0, 3000)
                for key, value in (("minutes", minutes), ("appearances", minutes // 80), ("starts", minutes // 90)):
                    s.add(db.PlayerStat(player_season_id=ps.id, stat_key=key, value=value, source="demo"))
        s.commit()
