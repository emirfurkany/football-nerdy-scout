"""7 mevki: diziliş çözümü, veri setiyle eşleştirme, havuzlar ve mevki kadrolarının sıraya eklenmesi."""
import copy
import json
from collections import Counter

import pytest
from sqlalchemy import select, text

from fn import positions as P
from tests.test_stats import FIXTURE, fresh_db  # noqa: F401
from tests.test_web import client  # noqa: F401


def _xi(formation):
    out = [P.from_grid(formation, "1:1")]
    for i, n in enumerate(int(x) for x in formation.split("-")):
        out += [P.from_grid(formation, f"{i + 2}:{c}") for c in range(1, n + 1)]
    return Counter(out)


@pytest.mark.parametrize("formation,expected", [
    ("4-3-3", dict(Kaleci=1, Stoper=2, Bek=2, DOS=1, MOS=2, Kanat=2, Santrafor=1)),
    ("4-2-3-1", dict(Kaleci=1, Stoper=2, Bek=2, DOS=2, MOS=1, Kanat=2, Santrafor=1)),
    ("4-4-2", dict(Kaleci=1, Stoper=2, Bek=2, MOS=2, Kanat=2, Santrafor=2)),
    ("4-1-4-1", dict(Kaleci=1, Stoper=2, Bek=2, DOS=1, MOS=2, Kanat=2, Santrafor=1)),
    ("3-5-2", dict(Kaleci=1, Stoper=3, Bek=2, DOS=1, MOS=2, Santrafor=2)),
    ("3-4-2-1", dict(Kaleci=1, Stoper=3, Bek=2, MOS=4, Santrafor=1)),
    ("5-3-2", dict(Kaleci=1, Stoper=3, Bek=2, DOS=1, MOS=2, Santrafor=2)),
])
def test_grid(formation, expected):
    names = {"DOS": "Defansif OS", "MOS": "Merkez OS"}
    assert _xi(formation) == Counter({names.get(k, k): v for k, v in expected.items()})


def test_grid_bad_input():
    assert P.from_grid(None, "2:1") is None
    assert P.from_grid("4-3-3", None) is None
    assert P.from_grid("4-3-3", "2:5") is None


def test_wingback():
    assert P.from_transfermarkt("Left Midfield", "3-5-2 flat") == "Bek"
    assert P.from_transfermarkt("Left Midfield", "4-4-2") == "Kanat"
    assert P.from_transfermarkt("Right Midfield", "", "Bek") == "Bek"


def _match(*a):
    k = P.match(*a)
    return k and (k.name, k.position)


@pytest.mark.skipif(not P.DATA_FILE.exists(), reason="positions.csv.gz depoda yok (bkz. fn/data/README.md)")
def test_match_real_players():
    assert _match("V. van Dijk", "Virgil", "van Dijk", "1991-07-08", "Defans") == ("Virgil van Dijk", "Stoper")
    assert _match("B. Davies", "Benjamin Thomas", "Davies", "1993-04-24", "Defans")[0] == "Ben Davies"
    # aynı gün doğan başka biri: sadece ortak ad (André) yetmez
    assert _match("A. Hansen", "André", "Hansen", "1989-12-17", "Kaleci") != ("André Ayew", "Kanat")
    assert _match("X. Yokböyle", "Xaver", "Yokböyle", "1991-07-08", "Defans") is None
    # Doğum tarihi birkaç gün, grup da farklı yazılmış; soyadın sadece sonu tutuyor
    assert _match("T. Dibling", "Tyler-Jay", "Dibling", "2006-03-12", "Orta saha") == ("Tyler Dibling", "Kanat")
    assert _match("O. Hutchinson", "Omari Elijah", "Giraud-Hutchinson", "2003-10-29", "Forvet")[0] == "Omari Hutchinson"
    assert _match("Diego Campo", "Diego", "Campo González", "2001-11-16", "Orta saha") is None


def test_resolve_order():
    k = P.Known("1", "A B", "2000-01-01", "Bek", None, "C2024:Bek=1;E2024:Kanat=20,Bek=4", frozenset("ab"), "b")
    assert P.resolve(k, None, "Defans", 2024, False) == ("Kanat", "season", "Kanat 20, Bek 4")
    lineups = Counter({"Stoper": 3})
    assert P.resolve(k, lineups, "Defans", 2024, True)[:2] == ("Stoper", "lineup")   # o yıl 1 maç: yetmez
    assert P.resolve(k, None, "Defans", 2024, True)[:2] == ("Bek", "profile")
    assert P.resolve(None, None, "Defans", 2024, False) == ("Defans", "group", None)
    assert P.resolve(None, None, "Kaleci", 2024, False)[0] == "Kaleci"
    assert P.resolve(None, None, None, 2024, False) == (None, None, None)


def test_pools_and_filter(client):  # noqa: F811
    """Stoper stoperlerle; ayrıntısı bilinmeyen "Defans" bütün defanslarla kıyaslanır."""
    from fn import db
    from fn.pipeline import derive
    from fn.ranking import cross_league
    from tests import demo_data
    rows = demo_data.make_rows()
    defs = [r for r in rows if r["position"] == "Defans"]
    for i, r in enumerate(defs):
        r["position"] = ("Stoper", "Bek", "Defans")[i % 3]
    derive._fill_ranks(rows)
    derive._fill_overall(rows)
    assert all(r["overall"] is not None for r in defs)
    demo_data.write(db.engine(), rows)
    bel = [r for r in defs if r["league_code"] == "BEL1" and r["minutes_band"] is None]
    n = Counter(r["position"] for r in bel)
    size = {r["position"]: r["passes_pool"] for r in bel}
    assert size == {"Stoper": n["Stoper"], "Bek": n["Bek"], "Defans": len(bel)}

    def find(pos, **kw):
        q = {"season": 2024, "positions": [pos], "columns": ["passes"], "page_size": 500, **kw}
        return client.post("/api/search", json=q).json()["rows"]
    assert {r["position"] for r in find("Defans")} == {"Stoper", "Bek", "Defans"}
    assert {r["position"] for r in find("Stoper")} == {"Stoper"}
    every = sum(r["minutes_band"] is None for r in defs)
    group = find("Defans", pool="selected")
    assert {r["cells"]["passes"]["pool"] for r in group if r["position"] == "Defans"} == {every}
    loose = next(r for r in group if r["position"] == "Defans")
    sim = client.post(f"/api/similar/{loose['row_id']}", json={})
    assert sim.status_code == 200 and {r["position"] for r in sim.json()["rows"]} > {"Defans"}
    with db.engine().connect() as c:
        res = cross_league(c, "passes", ["BEL1"], 2024, "Defans")
        assert len(res) == sum(r["league_code"] == "BEL1" for r in defs)
    prof = client.get(f"/api/player/{loose['row_id']}").json()
    assert "position" in prof


def test_pick_fixtures_covers_every_team_each_quarter():
    from fn.pipeline import fetch
    games, fid = [], 0
    for rnd in range(38):
        for i in range(10):
            fid += 1
            a, b = (i + rnd) % 20, (i + rnd + 10) % 20
            games.append({"fixture": {"id": fid, "timestamp": rnd}, "teams": {"home": {"id": a}, "away": {"id": b}}})
    assert len(fetch.pick_fixtures(games)) == 10 * fetch.POSITION_FIXTURES


def test_unknown_positions_filled_from_lineups(fresh_db, monkeypatch):  # noqa: F811
    from fn.pipeline import derive, fetch, load
    db = fresh_db
    monkeypatch.setattr(P, "dataset", lambda: ({}, {}))
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    page["paging"]["total"] = 1
    who = page["response"][0]["player"]["id"]
    games = {"response": [{"fixture": {"id": 500 + i, "timestamp": i},
                           "teams": {"home": {"id": 10}, "away": {"id": 11}}} for i in range(8)]}
    lineup = {"response": [{"team": {"id": 10}, "formation": "4-3-3",
                            "startXI": [{"player": {"id": who, "grid": "4:1"}}], "substitutes": []}]}
    calls = []

    class FakeClient:
        remaining_today = 99
        def __init__(self, key): pass
        def get(self, endpoint, **params):
            calls.append(endpoint)
            return copy.deepcopy({"teams": {"response": [{"team": {"id": 10}}]}, "players": page,
                                  "fixtures": games, "fixtures/lineups": lineup}[endpoint])

    monkeypatch.setattr(fetch, "ApiFootballClient", FakeClient)
    monkeypatch.setenv("API_FOOTBALL_KEY", "test")
    monkeypatch.setenv("DAILY_REQUEST_BUDGET", "100")

    def turn():
        n = fetch.run(log=lambda *_: None)
        load.run(log=lambda *_: None)
        derive.run(log=lambda *_: None)
        return n

    def row():
        with db.engine().connect() as c:
            return c.execute(text("SELECT p.* FROM player_search p JOIN external_ids e ON e.internal_id = p.player_id "
                                  "AND e.entity = 'player' WHERE e.source_id = :i"), {"i": str(who)}).mappings().first()
    fetch.plan(2024, ["TUR1"])
    assert turn() == 2 and row()["position_source"] == "group"
    assert turn() == 1 + fetch.POSITION_FIXTURES
    assert (row()["position"], row()["position_source"], row()["position_detail"]) == ("Kanat", "lineup", "Kanat 4")
    assert turn() == 0
    with db.session() as s:
        assert not s.scalars(select(db.FetchJob).filter_by(status="pending")).all()
