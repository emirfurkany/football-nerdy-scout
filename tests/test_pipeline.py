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


def test_mapping_parses_only_requested_league():
    from fn.sources.api_football.mapping import parse_player
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    rec, lines = parse_player(body["response"][0], 203)
    assert rec.height_cm == 178 and rec.birth_date.isoformat() == "2003-05-01"
    assert len(lines) == 1
    assert lines[0].position == "Forvet"
    assert lines[0].stats["key_passes"] == 54
    assert lines[0].stats["rating"] == 7.12
    _, lines2 = parse_player(body["response"][1], 203)
    assert lines2[0].stats["pass_accuracy"] == 70


def test_load_is_idempotent_and_build_search(fresh_db):
    from sqlalchemy import func, select, text
    from fn.pipeline import derive, load
    db = fresh_db
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    params = {"league": 203, "season": 2024, "page": 1}
    with db.session() as s:
        load.load_players_response(s, params, body)
        load.load_players_response(s, params, body)  # ikinci kez: kopya oluşmamalı
        s.commit()
        assert s.scalar(select(func.count()).select_from(db.Player)) == 3
        assert s.scalar(select(func.count()).select_from(db.PlayerSeason)) == 3
        season = s.scalar(select(db.Season))
        assert season.label == "2024/25"

    assert derive.run(log=lambda *_: None) == 3
    with db.engine().connect() as c:
        row = c.execute(text(
            "select key_passes_p90, key_passes_top, key_passes_rank, key_passes_pool, "
            "dribble_success, minutes_band, minutes_share from player_search "
            "where player_name='A. Kanat'")).one()
        assert row.key_passes_p90 == pytest.approx(2.0)
        assert (row.key_passes_top, row.key_passes_rank, row.key_passes_pool) == (50.0, 1, 2)
        assert row.dribble_success == pytest.approx(58.3, abs=0.1)
        assert row.minutes_band is None
        assert row.minutes_share == pytest.approx(90.0)     # 2430 / (30 maç × 90)
        bench = c.execute(text(
            "select goals_p90, goals_top, minutes_band from player_search "
            "where player_name='C. Yedek'")).one()
        assert bench.goals_p90 is None and bench.goals_top is None
        assert bench.minutes_band == "0-300"


def test_plan_adds_team_list_jobs(fresh_db):
    from sqlalchemy import select
    from fn.pipeline import fetch
    db = fresh_db
    assert fetch.plan(2024, ["TUR1", "BRA1"]) == 2
    assert fetch.plan(2024, ["TUR1"]) == 0
    with db.session() as s:
        jobs = {(j.league_code, j.kind, j.season_year) for j in s.scalars(select(db.FetchJob))}
    assert jobs == {("TUR1", "teams", 2024), ("BRA1", "teams", 2024)}


def test_fetch_run_teams_then_players_with_page_cap(fresh_db, monkeypatch):
    from sqlalchemy import select
    from fn.pipeline import fetch
    db = fresh_db
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    body["paging"]["total"] = 5          # 5 sayfa olsa da en fazla 3 çekilmeli
    teams = {"response": [{"team": {"id": 10}}, {"team": {"id": 11}}], "results": 2}
    calls = []

    class FakeClient:
        remaining_today = 99
        def __init__(self, key): pass
        def get(self, endpoint, **params):
            calls.append((endpoint, params))
            return teams if endpoint == "teams" else body

    monkeypatch.setattr(fetch, "ApiFootballClient", FakeClient)
    monkeypatch.setenv("API_FOOTBALL_KEY", "test")
    monkeypatch.setenv("DAILY_REQUEST_BUDGET", "4")
    fetch.plan(2024, ["TUR1"])
    assert fetch.run(log=lambda *_: None) == 4       # takım listesi + 3 oyuncu sayfası
    assert calls[0] == ("teams", {"league": 203, "season": 2024})
    assert calls[1] == ("players", {"team": 10, "league": 203, "season": 2024, "page": 1})
    assert fetch.run(log=lambda *_: None) == 0       # bütçe doldu
    with db.session() as s:
        jobs = s.scalars(select(db.FetchJob).where(db.FetchJob.kind == "team_players")).all()
        pages = sorted((j.team_source_id, j.page) for j in jobs)
    assert pages == [("10", 1), ("10", 2), ("10", 3), ("11", 1), ("11", 2), ("11", 3)]


def test_plan_error_marks_job_failed_and_counts_request(fresh_db, monkeypatch):
    from sqlalchemy import select
    from fn.pipeline import fetch
    from fn.sources.api_football.client import ApiError
    db = fresh_db

    class FakeClient:
        remaining_today = 99
        def __init__(self, key): pass
        def get(self, endpoint, **params):
            raise ApiError("{'plan': 'Free plans do not have access to this season'}")

    monkeypatch.setattr(fetch, "ApiFootballClient", FakeClient)
    monkeypatch.setenv("API_FOOTBALL_KEY", "test")
    fetch.plan(2025, ["TUR1"])
    assert fetch.run(log=lambda *_: None) == 1
    with db.session() as s:
        assert s.scalar(select(db.FetchJob)).status == "failed"
        assert fetch.requests_used_today(s) == 1


def test_run_lock_blocks_second_run(tmp_path, monkeypatch):
    import fn.config
    from fn.__main__ import run_lock
    monkeypatch.setattr(fn.config, "ROOT", tmp_path)
    with run_lock() as first:
        assert first
        with run_lock() as second:
            assert not second
    with run_lock() as again:
        assert again


def test_squad_fill_from_lineups_for_long_squads(fresh_db, monkeypatch):
    """3 sayfadan uzun kadro: maç kadroları çekilir, sayfalarda olmayan düzenli oyuncu tek tek çekilir."""
    import copy
    from sqlalchemy import select
    from fn.pipeline import fetch, load
    db = fresh_db
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    page["paging"]["total"] = 4
    teams = {"response": [{"team": {"id": 10}}], "results": 1}
    games = {"response": [{"fixture": {"id": 500 + i, "timestamp": 1000 + i}} for i in range(10)]}
    star = copy.deepcopy(page["response"][2])
    star["player"].update(id=999, name="Z. Yıldız")

    def lineup(fid):
        xi = [{"player": {"id": 1001, "name": "A. Kanat"}}, {"player": {"id": 999, "name": "Z. Yıldız"}}]
        subs = [{"player": {"id": 998, "name": "Tek Maçlık"}}] if fid == 500 else []
        return {"response": [{"team": {"id": 10}, "startXI": xi, "substitutes": subs},
                             {"team": {"id": 77}, "startXI": [{"player": {"id": 5, "name": "Rakip"}}], "substitutes": []}]}
    calls = []

    class FakeClient:
        remaining_today = 99
        def __init__(self, key): pass
        def get(self, endpoint, **params):
            calls.append((endpoint, params))
            if endpoint == "teams":
                return teams
            if endpoint == "fixtures":
                return games
            if endpoint == "fixtures/lineups":
                return lineup(params["fixture"])
            if "id" in params:
                return {"response": [star], "results": 1}
            return page

    monkeypatch.setattr(fetch, "ApiFootballClient", FakeClient)
    monkeypatch.setenv("API_FOOTBALL_KEY", "test")
    monkeypatch.setenv("DAILY_REQUEST_BUDGET", "100")
    fetch.plan(2024, ["TUR1"])
    spent = fetch.run(log=lambda *_: None)
    # takım listesi + 3 sayfa + maç listesi + 6 maç kadrosu + 1 eksik oyuncu
    assert spent == 1 + 3 + 1 + fetch.FILL_FIXTURES + 1
    kinds = [c[0] for c in calls]
    assert kinds.index("fixtures") > max(i for i, k in enumerate(kinds) if k == "players" and "page" in calls[i][1])
    lineup_ids = sorted(c[1]["fixture"] for c in calls if c[0] == "fixtures/lineups")
    assert lineup_ids[0] == 500 and lineup_ids[-1] == 509        # sezona yayılmış
    assert calls[-1] == ("players", {"id": 999, "league": 203, "season": 2024})   # 998 sadece 1 maçta: çekilmez
    load.run(log=lambda *_: None)
    with db.session() as s:
        names = set(s.scalars(select(db.Player.name)))
    assert "Z. Yıldız" in names


def test_backfill_opens_fill_jobs_for_already_fetched_long_squads(fresh_db):
    from sqlalchemy import select
    from fn.pipeline import fetch
    db = fresh_db
    page = json.loads(FIXTURE.read_text(encoding="utf-8"))
    with db.session() as s:
        for team, total in ((10, 4), (11, 3)):
            s.add(db.FetchJob(source="api_football", kind="team_players", league_code="TUR1", season_year=2024,
                              team_source_id=str(team), page=1, status="done"))
            body = {**page, "paging": {"current": 1, "total": total}}
            s.add(db.RawResponse(source="api_football", endpoint="players",
                                 params={"team": team, "league": 203, "season": 2024, "page": 1}, body=body))
        s.commit()
        assert fetch.backfill_fill_jobs(s) == 1
        assert fetch.backfill_fill_jobs(s) == 0
        assert [j.team_source_id for j in s.scalars(select(db.FetchJob).filter_by(kind="team_fixtures"))] == ["10"]


def _copy_pair():
    """Koopmeiners örneği: asıl satır (Takım A) ve kaynağın eski takıma kopyası (1 dk fazla)."""
    import copy
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    real = copy.deepcopy(body["response"][0])
    real["statistics"] = real["statistics"][:1]
    fake = copy.deepcopy(real)
    fake["statistics"][0]["team"] = {"id": 99, "name": "Eski Takım", "logo": None}
    fake["statistics"][0]["games"]["minutes"] += 1
    return real, fake


def test_transfer_copy_kept_team_follows_transfer_history(fresh_db):
    from sqlalchemy import select, text
    from fn.pipeline import derive, fetch, load
    db = fresh_db
    real, fake = _copy_pair()
    params = {"league": 203, "season": 2024, "page": 1}
    with db.session() as s:
        load.load_players_response(s, params, {"response": [real, fake]})
        s.commit()
        # kopya bulunur, oyuncu için tek transfer işi açılır (ikinci çağrıda tekrar açılmaz)
        assert fetch.plan_transfer_checks(s) == 1
        assert fetch.plan_transfer_checks(s) == 0
        job = s.scalar(select(db.FetchJob).filter_by(kind="transfers"))
        assert (job.page, fetch._request_for(job)) == (1001, ("transfers", {"player": 1001}))

    # transfer geçmişi gelmeden: en çok dakikalı (kopya) satır kalır, not düşülür
    derive.run(log=lambda *_: None)
    with db.engine().connect() as c:
        row = c.execute(text("select team_name, data_note from player_search where player_name='A. Kanat'")).one()
    assert row.team_name == "Eski Takım" and "doğrulanmadı" in row.data_note

    # 28 Ağustos 2024'te Eski Takım (99) -> Takım A (10): 2024/25 sezonu Takım A'da
    history = {"response": [{"player": {"id": 1001, "name": "A. Kanat"}, "transfers": [
        {"date": "2024-08-28", "teams": {"in": {"id": 10}, "out": {"id": 99}}},
        {"date": "2021-07-01", "teams": {"in": {"id": 99}, "out": {"id": 5}}},
        {"date": "2025-07-01", "teams": {"in": {"id": 7}, "out": {"id": 10}}}]}]}
    with db.session() as s:
        s.add(db.RawResponse(source="api_football", endpoint="transfers", params={"player": 1001},
                             body=history, processed=True))
        s.commit()
    derive.run(log=lambda *_: None)
    with db.engine().connect() as c:
        row = c.execute(text("select team_name, minutes, data_note from player_search "
                             "where player_name='A. Kanat'")).one()
    assert row.team_name == "Takım A" and row.minutes == 2430
    assert "Eski Takım" in row.data_note and "doğrulanmadı" not in row.data_note


def test_club_on_reference_date():
    from fn.transfers import club_on, reference_date
    body = {"response": [{"transfers": [
        {"date": "2024-08-30", "teams": {"in": {"id": 2}}},     # kiralık gitti
        {"date": "2025-06-30", "teams": {"in": {"id": 1}}},     # kiralıktan döndü
        {"date": "bozuk", "teams": {"in": {"id": 9}}}]}]}
    assert club_on(body, reference_date(2024, False)) == "2"
    assert club_on(body, reference_date(2023, False)) is None
    assert reference_date(2024, True) == "2024-06-15"


def test_split_season_keeps_both_teams(fresh_db):
    """İki takımda gerçekten ayrı dönem oynayan oyuncunun satırları toplanır, ikisi de kalır."""
    import copy
    from sqlalchemy import text
    from fn.pipeline import derive, load
    db = fresh_db
    first, _ = _copy_pair()
    second = copy.deepcopy(first)
    st = second["statistics"][0]
    st["team"] = {"id": 99, "name": "Yeni Takım", "logo": None}
    st["games"]["minutes"] = 900
    for group in ("passes", "duels", "tackles", "shots", "dribbles", "fouls"):
        st[group] = {k: (v // 3 if isinstance(v, int) else v) for k, v in st[group].items()}
    with db.session() as s:
        load.load_players_response(s, {"league": 203, "season": 2024, "page": 1}, {"response": [first, second]})
        s.commit()
    derive.run(log=lambda *_: None)
    with db.engine().connect() as c:
        row = c.execute(text("select team_name, minutes, data_note from player_search "
                             "where player_name='A. Kanat'")).one()
    assert set(row.team_name.split(" / ")) == {"Takım A", "Yeni Takım"}
    assert row.minutes == 2430 + 900 and row.data_note is None


def test_run_lock_removes_lock_of_dead_process(tmp_path, monkeypatch):
    import fn.config
    from fn.__main__ import run_lock
    monkeypatch.setattr(fn.config, "ROOT", tmp_path)
    lock = tmp_path / "data" / "calisiyor.lock"
    lock.parent.mkdir()
    lock.write_text("")                 # eski sürümün boş kilidi / ölmüş işlem
    with run_lock() as ok:
        assert ok
    lock.write_text("999999999")        # var olmayan işlem numarası
    with run_lock() as ok:
        assert ok


def test_newer_season_finishes_before_older_one_starts(fresh_db, monkeypatch):
    """2023 sıraya önce eklense bile 2024'ün bütün işleri (çift kayıt kontrolü dahil) önce çekilir."""
    from fn.pipeline import fetch
    db = fresh_db
    calls = []

    class FakeClient:
        remaining_today = 99
        def __init__(self, key): pass
        def get(self, endpoint, **params):
            calls.append((endpoint, params.get("season"), params.get("player")))
            return {"response": [], "results": 0}

    monkeypatch.setattr(fetch, "ApiFootballClient", FakeClient)
    monkeypatch.setenv("API_FOOTBALL_KEY", "test")
    fetch.plan(2023, ["TUR1"])
    fetch.plan(2024, ["TUR1"])
    with db.session() as s:
        s.add(db.FetchJob(source="api_football", kind="transfers", league_code="TUR1",
                          season_year=2024, team_source_id="", page=1001))
        s.commit()
    fetch.run(log=lambda *_: None)
    assert calls == [("teams", 2024, None), ("transfers", None, 1001), ("teams", 2023, None)]


def test_plan_seasons_queues_every_configured_season(fresh_db):
    from sqlalchemy import func, select
    from fn.pipeline import fetch
    db = fresh_db
    assert fetch.plan_seasons(log=lambda *_: None) == 28 * len(fetch.SEASONS)
    assert fetch.plan_seasons(log=lambda *_: None) == 0
    with db.session() as s:
        years = set(s.scalars(select(db.FetchJob.season_year).distinct()))
    assert years == {2024, 2023}


def test_older_season_league_hidden_until_its_pages_are_done(fresh_db):
    from sqlalchemy import select, text
    from fn.pipeline import derive, load
    db = fresh_db
    body = json.loads(FIXTURE.read_text(encoding="utf-8"))
    with db.session() as s:
        load.load_players_response(s, {"league": 203, "season": 2024, "page": 1}, body)
        load.load_players_response(s, {"league": 203, "season": 2023, "page": 1}, body)
        s.add(db.FetchJob(source="api_football", kind="team_players", league_code="TUR1",
                          season_year=2023, team_source_id="10", page=2))
        s.add(db.FetchJob(source="api_football", kind="team_players", league_code="TUR1",
                          season_year=2024, team_source_id="10", page=2))
        s.commit()
    derive.run(log=lambda *_: None)
    with db.engine().connect() as c:
        years = {r[0] for r in c.execute(text("select distinct season_year from player_search"))}
    assert years == {2024}                      # 2024 yarım da olsa görünür, 2023 bekler
    with db.session() as s:
        for j in s.scalars(select(db.FetchJob).filter_by(season_year=2023)):
            j.status = "done"
        s.commit()
    derive.run(log=lambda *_: None)
    with db.engine().connect() as c:
        years = {r[0] for r in c.execute(text("select distinct season_year from player_search"))}
    assert years == {2024, 2023}


def _season_with_transfer(db):
    """A ve B takımları 38'er maç oynadı; biri devre arasında A'dan B'ye geçip her maçı oynadı."""
    from sqlalchemy import select
    with db.session() as s:
        league = s.scalar(select(db.League).filter_by(code="ENG1"))
        season = db.Season(league_id=league.id, year=2024, label="2024/25")
        a, b = db.Team(name="A"), db.Team(name="B")
        s.add_all([season, a, b])
        s.flush()
        for name, lines in (("Kalan A", [(a, 38, 900)]), ("Kalan B", [(b, 38, 950)]),
                            ("Transfer", [(a, 19, 400), (b, 19, 610)])):
            player = db.Player(name=name)
            s.add(player)
            s.flush()
            for team, games, passes in lines:
                ps = db.PlayerSeason(player_id=player.id, season_id=season.id, team_id=team.id, position="Defans")
                s.add(ps)
                s.flush()
                for key, value in dict(minutes=games * 90, appearances=games, passes=passes).items():
                    s.add(db.PlayerStat(player_season_id=ps.id, stat_key=key, value=value, source="api_football"))
        s.commit()


def test_minutes_share_of_same_league_transfer(fresh_db):
    from fn.pipeline import derive
    _season_with_transfer(fresh_db)
    row = next(r for r in derive.build_rows() if r["player_name"] == "Transfer")
    assert (row["minutes"], row["passes"]) == (3420, 1010)      # iki dönemin statları toplanır
    assert (row["team_matches"], row["minutes_share"]) == (38, 100.0)


def test_old_table_stays_until_new_one_is_ready(fresh_db, monkeypatch):
    from sqlalchemy import inspect, text
    from fn.pipeline import derive
    _season_with_transfer(fresh_db)
    engine = fresh_db.engine()
    quiet = dict(log=lambda *_: None)
    assert derive.run(**quiet) == 3
    before = {i["name"] for i in inspect(engine).get_indexes("player_search")}

    def count():
        with engine.connect() as c:
            return c.execute(text("SELECT COUNT(*) FROM player_search")).scalar()

    good = derive.build_rows
    # Yarıda kalan tur: ikinci satırda hata. Eski tablo olduğu gibi durmalı
    monkeypatch.setattr(derive, "_BATCH", 1)
    monkeypatch.setattr(derive, "build_rows", lambda: [good()[0], dict(good()[1], row_id=1)])
    with pytest.raises(Exception):
        derive.run(**quiet)
    assert count() == 3
    monkeypatch.setattr(derive, "build_rows", good)
    assert derive.run(**quiet) == 3 and count() == 3
    assert before and {i["name"] for i in inspect(engine).get_indexes("player_search")} == before
    assert not inspect(engine).has_table("player_search_new")
