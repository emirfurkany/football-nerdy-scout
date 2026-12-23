"""Uydurma verilerle demo: API anahtarı ve gerçek veri olmadan siteyi gösterir.

Oyuncular, takımlar ve istatistikler rastgele üretilir; gerçek kişilerle ilgisi yoktur.
Ayrı bir veritabanı kullanır (data/demo.db), asıl veritabanına dokunmaz.

Kullanım:  python tools/demo.py [--port 8000] [--no-browser]
"""
import argparse
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = "sqlite:///data/demo.db"

from sqlalchemy import MetaData  # noqa: E402

from fn import db  # noqa: E402
from fn.leagues import BY_CODE  # noqa: E402
from fn.pipeline import derive  # noqa: E402
from fn.ranking import minutes_band  # noqa: E402
from fn.textnorm import fold  # noqa: E402

LEAGUES = ("ENG1", "ESP1", "GER1", "NED1", "POR1", "TUR1")
FIRST = ("Arin Belo Caro Deno Elio Faro Galo Hario Ivo Jaro Kelo Laro Milo Naro Oro Pelo Rino Savo Taro Ugo "
         "Varo Yaro Zelo Mirko Tamo Neri Dario Lino Remo Santo").split()
LAST = ("Aldenar Bravenko Corvell Dormeida Estrano Falkerin Gravello Hollmar Istvari Jorvath Kestelan Lorvano "
        "Mardovic Norvane Ostrelli Pelgrano Quintarel Rosvald Stelmark Torvani Ulmerez Valdorin Westerlo Yarvenko "
        "Zandrelli Almirov Beltrano Castovar Dervani Elmsted").split()
TOWNS = "Kuzey Güney Liman Kale Nehir Vadi Tepe Ada Köprü Orman Göl Yıldız".split()
NATIONS = ("Türkiye", "Brezilya", "Hollanda", "Portekiz", "Sırbistan", "Gana", "Fransa", "Uruguay")
# mevki: (kadrodaki sayı, hücum, pas, savunma, hava topu)
POSITIONS = {
    "Kaleci": (2, 0.0, 0.5, 0.0, 0.1), "Stoper": (4, 0.12, 1.0, 1.0, 1.0), "Bek": (4, 0.3, 0.9, 1.0, 0.5),
    "Defansif OS": (3, 0.3, 1.1, 1.1, 0.6), "Merkez OS": (4, 0.55, 1.1, 0.7, 0.4),
    "Kanat": (4, 0.9, 0.7, 0.4, 0.3), "Santrafor": (3, 1.2, 0.45, 0.2, 0.9),
}


def _raw(rnd: random.Random, pos: str, minutes: int, skill: float) -> dict:
    _, att, pas, dfn, air = POSITIONS[pos]
    f = minutes / 90

    def n(low, high, weight=1.0):
        return round((low + (high - low) * min(1, max(0, rnd.gauss(skill, 0.18)))) * weight * f)
    apps = min(34, max(1, round(minutes / 80)))
    raw = dict(appearances=apps, starts=max(0, apps - rnd.randint(0, 5)), minutes=minutes,
               goals=n(0, .7, att), assists=n(0, .35, att + .1), shots=n(.8, 3.6, att), penalties_scored=0, penalties_missed=0,
               passes=n(25, 70, pas), key_passes=n(.3, 2.6, att + .15), dribbles_attempted=n(.4, 5, att + .1),
               tackles=n(.8, 3.2, dfn + .1), interceptions=n(.4, 2.2, dfn + .1), blocks=n(0, 1.1, dfn),
               fouls_drawn=n(.4, 2.6, att + .2), fouls_committed=round(rnd.uniform(.4, 1.8) * f),
               yellow_cards=rnd.randint(0, 8), red_cards=int(rnd.random() < .08), rating=round(6.3 + skill * 1.2, 2))
    raw["shots_on_target"] = max(raw["goals"], round(raw["shots"] * rnd.uniform(.3, .5)))
    raw["dribbles_completed"] = round(raw["dribbles_attempted"] * rnd.uniform(.35, .65))
    raw["duels"] = raw["dribbles_attempted"] + raw["tackles"] * 2 + n(1.5, 6, air) + raw["fouls_drawn"]
    raw["duels_won"] = round(raw["duels"] * rnd.uniform(.42, .62))
    if pos == "Kaleci":
        raw.update(saves=n(1.6, 4), goals_conceded=round(rnd.uniform(.7, 1.9) * f), penalties_saved=rnd.randint(0, 2))
    return raw


def make_rows(seed: int = 11, year: int = 2024) -> list[dict]:
    rnd = random.Random(seed)
    names = [(a, b) for a in FIRST for b in LAST]
    rnd.shuffle(names)
    # 900 ad yetmez, kalanlara ikinci ad eklenir
    names += [(f"{a} {c}", b) for (a, b), c in zip(names, FIRST * 30) if a != c]
    rows: list[dict] = []
    for code in LEAGUES:
        lg = BY_CODE[code]
        for town in TOWNS:
            for pos, (count, *_) in POSITIONS.items():
                for _ in range(count):
                    first, last = names[len(rows)]
                    age = min(38, max(17, round(rnd.gauss(25.5, 4.5))))
                    minutes = rnd.choice((rnd.randint(90, 890), rnd.randint(900, 3000), rnd.randint(900, 3000)))
                    band = minutes_band(minutes)
                    rows.append(dict(
                        player_id=len(rows) + 1, player_name=f"{first[0]}. {last}", name_key=fold(f"{first[0]}. {last} {first} {last}"),
                        birth_date=f"{year - age}-{rnd.randint(1, 7):02d}-{rnd.randint(1, 28):02d}", age=age,
                        nationality=rnd.choice(NATIONS), height_cm=rnd.randint(170, 196), weight_kg=rnd.randint(64, 92),
                        team_name=f"{town} {lg.country}", team_count=1, league_code=code, league_name=lg.name,
                        country=lg.country, tier=lg.tier, season_year=year, season_label=f"{year}/{(year + 1) % 100}",
                        position=pos, team_matches=34, minutes_band=band,
                        _raw=_raw(rnd, pos, minutes, rnd.betavariate(3, 3))))
    return rows


def build() -> int:
    db.init_db()
    rows = make_rows()
    derive._fill_values(rows)
    derive._fill_ranks(rows)
    derive._fill_overall(rows)
    md = MetaData()
    table = derive._search_table(md)
    table.drop(db.engine(), checkfirst=True)
    table.create(db.engine())
    names = table.columns.keys()
    with db.engine().begin() as conn:
        for i, r in enumerate(rows, start=1):
            r["row_id"] = i
        conn.execute(table.insert(), [{c: r.get(c) for c in names} for r in rows])
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    print(f"Demo verisi hazır: {build()} uydurma oyuncu (data/demo.db).")
    from fn.web import app
    app.run(port=a.port, open_browser=not a.no_browser)
