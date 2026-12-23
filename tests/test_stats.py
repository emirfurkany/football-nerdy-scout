"""İstatistik kataloğu, yüzdelik/sıralama ve arama tablosu kuralları."""
import copy
import json
from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "players_page.json"


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    from fn import db
    db._engine = None
    db.init_db()
    yield db
    db._engine = None


def _load(db, body):
    from fn.pipeline import load
    with db.session() as s:
        load.load_players_response(s, {"league": 203, "season": 2024, "page": 1}, body)
        s.commit()


def _search(db, where):
    from sqlalchemy import text
    with db.engine().connect() as c:
        return c.execute(text(f"select * from player_search where {where}")).mappings().all()


def test_catalog_formulas_and_filter_fields():
    from fn.stats_catalog import BY_KEY, filter_fields
    np_goals = BY_KEY["np_goals"].formula
    assert np_goals.evaluate({"goals": 9, "penalties_scored": 2}) == 7
    assert np_goals.describe() == "goals − penalties_scored"
    acc = BY_KEY["shot_accuracy"].formula
    assert acc.evaluate({"shots_on_target": 5, "shots": 9}) is None      # 10 şuttan az
    assert acc.evaluate({"shots_on_target": 5, "shots": 10}) == 50
    cols = {f.column: f for f in filter_fields()}
    assert {"goals", "goals_p90", "goals_top", "goals_rank"} <= set(cols)
    assert "minutes_top" not in cols                     # toplam dakika sıralanmaz
    assert "shot_accuracy_top" in cols and "shot_accuracy_p90" not in cols
    assert cols["goals_top"].smaller_is_better


def test_rank_against_pool():
    from fn.ranking import rank_against_pool
    pool = [1.0, 2.0, 3.0, 4.0]
    res = rank_against_pool([4.0, 5.0, 2.5, 1.0, None], pool, True)
    assert res[0] == (25.0, 1, 4, 25)
    assert res[1] == (25.0, 1, 4, 0)      # havuz dışı (az süre) ama havuza göre sıralanır
    assert res[2] == (75.0, 3, 4, 0)
    assert res[3] == (100.0, 4, 4, 25)
    assert res[4] is None
    assert rank_against_pool([1.0], pool, False)[0] == (25.0, 1, 4, 25)
    assert rank_against_pool([2.0, 2.0], [2.0, 2.0, 1.0], True) == [(33.3, 1, 3, 67), (33.3, 1, 3, 67)]
    # Çoğunluk 0: 12 kişiden 11'i 0 ise 0 olanlar 2-12. sıraların ortasında (7.), en iyi %9 değil
    zeros = [0.0] * 11 + [1.0]
    assert rank_against_pool([0.0, 1.0], zeros, True) == [(58.3, 7, 12, 92), (8.3, 1, 12, 8)]
    assert rank_against_pool([1.0], [], True) == [None]


def test_minutes_band():
    from fn.ranking import minutes_band
    assert minutes_band(0) == "0-300"
    assert minutes_band(180) == "0-300"
    assert minutes_band(300) == "300-600"
    assert minutes_band(750) == "600-900"
    assert minutes_band(900) is None


def test_new_api_fields_mapped():
    from fn.sources.api_football.mapping import parse_player
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    _, lines = parse_player(body["response"][0], 203)
    assert lines[0].stats["subs_in"] == 2 and lines[0].stats["subs_out"] == 10
    assert lines[0].stats["bench"] == 3 and lines[0].stats["second_yellows"] == 0


def test_zero_fill_broken_and_position_rules(fresh_db):
    from fn.pipeline import derive
    db = fresh_db
    _load(db, json.loads(FIXTURE.read_text(encoding="utf-8")))
    derive.run(log=lambda *_: None)
    b = _search(db, "player_name='B. Forvet'")[0]
    assert b["blocks"] == 0                   # boş geldi, oynadı, ligde bu stat var -> 0
    assert b["pass_accuracy"] is None         # hatalı veri: hücre boş
    assert b["goals_conceded"] is None        # sadece kaleciler
    assert b["progressive_passes"] is None    # ücretli kaynak: henüz boş
    assert b["np_goals"] == 9 and b["penalty_success"] == 75.0
    assert b["minutes_band"] is None
    c = _search(db, "player_name='C. Yedek'")[0]
    assert c["blocks"] is None                # hiç oynamadı -> 0 ile doldurulmaz


def test_same_league_transfer_rows_are_merged(fresh_db):
    from fn.pipeline import derive
    db = fresh_db
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    forvet = body["response"][1]
    second = copy.deepcopy(forvet["statistics"][0])
    second["team"] = {"id": 12, "name": "Takım C"}
    second["games"].update({"minutes": 300, "appearences": 5})
    second["goals"] = {"total": 2, "assists": 1}
    second["passes"] = {"total": 120, "key": 3}
    forvet["statistics"].append(second)
    # kaynağın aynı satırı iki takımda tekrar verdiği durum
    kanat = body["response"][0]
    dup = copy.deepcopy(kanat["statistics"][0])
    dup["team"] = {"id": 13, "name": "Takım D"}
    dup["games"].update({"minutes": 2000, "appearences": 25})   # sadece maç alanları farklı
    kanat["statistics"].append(dup)
    _load(db, body)
    assert derive.run(log=lambda *_: None) == 3
    b = _search(db, "player_name='B. Forvet'")[0]
    assert b["team_count"] == 2 and b["team_name"] == "Takım B / Takım C"
    assert b["goals"] == 14 and b["minutes"] == 2100
    a = _search(db, "player_name='A. Kanat'")[0]
    assert a["goals"] == 9 and a["minutes"] == 2430 and a["team_name"] == "Takım A"
    assert "Takım D" in a["data_note"]
    assert b["data_note"] is None


def test_cross_league_pool(fresh_db):
    from fn.pipeline import derive
    from fn.ranking import cross_league
    db = fresh_db
    _load(db, json.loads(FIXTURE.read_text(encoding="utf-8")))
    derive.run(log=lambda *_: None)
    with db.engine().connect() as conn:
        res = cross_league(conn, "key_passes", ["TUR1", "ENG1"], 2024, "Forvet")
    assert sorted(v[1] for v in res.values()) == [1, 2]
    with pytest.raises(ValueError):
        with db.engine().connect() as conn:
            cross_league(conn, "minutes", ["TUR1"], 2024, "Forvet")


def test_old_stat_definitions_table_is_rebuilt(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, inspect, text
    url = f"sqlite:///{tmp_path / 'old.db'}"
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("create table stat_definitions (key varchar(40) primary key, name_tr varchar(60), "
                       "category varchar(30), unit varchar(10), per90 boolean, higher_is_better boolean)"))
    monkeypatch.setenv("DATABASE_URL", url)
    from fn import db
    db._engine = None
    db.init_db()
    cols = {c["name"] for c in inspect(db.engine()).get_columns("stat_definitions")}
    assert {"source", "formula", "broken"} <= cols
    db._engine = None


def test_rank_never_exceeds_pool_size():
    from fn.ranking import rank_against_pool
    # Havuz dışındaki (az süreli) oyuncu herkesten kötüyse "10 oyuncu içinde 11." değil 10. olur
    assert rank_against_pool([0.0], [float(i) for i in range(1, 11)], True) == [(100.0, 10, 10, 0)]
