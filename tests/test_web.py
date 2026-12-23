import pytest

from tests import demo_data


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'web.db'}")
    from fn import db
    from fn.web import search
    db._engine = None
    search._availability_cache.clear()
    search._name_index_cache.clear()
    db.init_db()
    demo_data.write(db.engine(), demo_data.make_rows())
    from fastapi.testclient import TestClient
    from fn.web.app import app
    yield TestClient(app)
    db._engine = None


def test_meta_lists_catalog_and_data_availability(client):
    m = client.get("/api/meta").json()
    assert m["ready"] and m["seasons"][0]["label"] == "2024/25"
    stats = {s["key"]: s for s in m["stats"]}
    assert stats["key_passes"]["has_data"] and stats["key_passes"]["kinds"] == ["value", "p90", "top", "rank"]
    assert not stats["progressive_passes"]["has_data"]          # ücretli kaynak: veri yok
    assert stats["dribble_success"]["kinds"] == ["value", "top", "rank"]   # oran: 90 dk hali yok
    assert stats["key_passes"]["group"] == "Orta saha" and stats["yellow_cards"]["group"] == "Savunma"
    info = {f["key"]: f for f in m["info"]}
    assert info["height_cm"]["has_data"] and not info["preferred_foot"]["has_data"]   # ayak: kaynakta yok
    assert m["column_groups"][0] == "Kişisel bilgi"


def test_list_and_sort(client):
    r = client.post("/api/search", json={"season": 2024, "columns": ["goals"], "sort": "minutes"}).json()
    assert r["total"] == 240 and len(r["rows"]) == 50
    mins = [x["minutes"] for x in r["rows"]]
    assert mins == sorted(mins, reverse=True)
    r = client.post("/api/search", json={"season": 2024, "sort": "height_cm", "desc": False}).json()
    hs = [x["height_cm"] for x in r["rows"]]
    assert hs == sorted(hs) and "weight_kg" in r["rows"][0]


def test_filters_by_p90_and_top(client):
    body = {"season": 2024, "leagues": ["BEL1"], "positions": ["Orta saha"],
            "filters": [{"stat": "key_passes", "kind": "top", "max": 25},
                        {"stat": "tackles", "kind": "p90", "min": 0.5}]}
    r = client.post("/api/search", json=body).json()
    assert r["total"] > 0
    for row in r["rows"]:
        assert row["league_code"] == "BEL1" and row["position"] == "Orta saha"
        assert row["cells"]["key_passes"]["top"] <= 25
        assert row["cells"]["tackles"]["value"] >= 0.5


def test_no_data_filter_does_not_eliminate(client):
    base = {"season": 2024, "leagues": ["NED1"]}
    n = client.post("/api/search", json=base).json()["total"]
    r = client.post("/api/search", json={**base, "filters": [
        {"stat": "progressive_passes", "kind": "p90", "min": 3}]}).json()
    assert r["total"] == n and r["warnings"]
    assert r["rows"][0]["cells"]["progressive_passes"]["value"] is None


def test_cross_league_pool_is_bigger(client):
    q = {"season": 2024, "leagues": ["BEL1", "NED1"], "positions": ["Forvet"], "columns": ["goals"],
         "include_low": False}
    own = client.post("/api/search", json=q).json()
    sel = client.post("/api/search", json={**q, "pool": "selected"}).json()
    assert own["rows"][0]["cells"]["goals"]["pool"] < sel["rows"][0]["cells"]["goals"]["pool"]
    grp = client.post("/api/search", json={**q, "pool": "group", "pool_leagues": ["POR1", "TUR1"]}).json()
    assert grp["pool_leagues"] == ["POR1", "TUR1"] and grp["rows"][0]["cells"]["goals"]["pool"]


def test_low_minutes_hidden_and_csv_and_profile(client):
    r = client.post("/api/search", json={"season": 2024, "include_low": False}).json()
    assert all(x["minutes_band"] is None for x in r["rows"])
    csv = client.post("/api/search.csv", json={"season": 2024, "columns": ["goals"]})
    assert csv.status_code == 200 and "Gol / 90 dk" in csv.text
    p = client.get(f"/api/player/{r['rows'][0]['row_id']}").json()
    assert p["info"]["player_name"].startswith("Örnek") and p["categories"][0]["name"] == "Oyun süresi"
    assert client.get("/").status_code == 200


def test_old_search_table_is_rebuilt(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'old.db'}")
    from sqlalchemy import inspect, text
    from fn import db
    from fn.web import app
    db._engine = None
    db.init_db()
    with db.engine().begin() as c:
        c.execute(text("CREATE TABLE player_search (row_id INTEGER PRIMARY KEY, player_name TEXT)"))
    app._refresh_search_table()
    cols = {c["name"] for c in inspect(db.engine()).get_columns("player_search")}
    assert {"weight_kg", "preferred_foot"} <= cols
    db._engine = None


def test_mostly_zero_stat_gets_tie_share(client):
    r = client.post("/api/search", json={"season": 2024, "leagues": ["BEL1"], "positions": ["Forvet"],
                                         "columns": ["penalties_scored"], "include_low": False}).json()
    c = r["rows"][0]["cells"]["penalties_scored"]
    assert c["value"] == 0 and c["tie"] == 100 and c["rank"] > 1   # herkes 0: 1. değil, ortada
    assert client.get("/api/meta").json()["tie_warn_pct"] == 50


def test_combo_sort_averages_percentiles(client):
    q = {"season": 2024, "leagues": ["BEL1"], "positions": ["Forvet"], "include_low": False,
         "columns": ["goals", "shot_accuracy", "duel_success"],
         "combo": ["goals", "shot_accuracy", "duel_success", "minutes"],   # dakika sıralanmaz: atlanır
         "sort": "combo", "desc": True}
    r = client.post("/api/search", json=q).json()
    assert r["combo"] == ["goals", "shot_accuracy", "duel_success"]
    scores = [x["combo"] for x in r["rows"] if x["combo"] is not None]
    assert scores and scores == sorted(scores, reverse=True)
    top = r["rows"][0]
    tops = [top["cells"][k]["top"] for k in r["combo"]]
    assert top["combo"] == pytest.approx(100 - sum(tops) / 3, abs=0.1)
    csv = client.post("/api/search.csv", json=q).text
    assert csv.lstrip("\ufeff").startswith("Birleşik puan;")


def test_compare_absolute_vs_within_position(client):
    base = {"season": 2024, "leagues": ["BEL1"], "columns": ["goals"], "include_low": False}
    pos = client.post("/api/search", json=base).json()                       # varsayılan: mevkisinde
    absolute = client.post("/api/search", json={**base, "compare": "all"}).json()
    assert pos["pool_by_position"] and not absolute["pool_by_position"]
    n_all = absolute["rows"][0]["cells"]["goals"]["pool"]
    assert n_all == absolute["total"] and pos["rows"][0]["cells"]["goals"]["pool"] < n_all
    best = max(absolute["rows"], key=lambda r: r["cells"]["goals"]["value"] or 0)
    assert best["cells"]["goals"]["rank"] == 1
    # Mevki seçiliyken de "mutlak": defansçılar herkesle kıyaslanır
    d = client.post("/api/search", json={**base, "positions": ["Defans"], "compare": "all"}).json()
    assert d["rows"][0]["cells"]["goals"]["pool"] == n_all


def test_home_has_status_and_top_lists(client):
    d = client.get("/api/home").json()
    assert d["ready"] and d["players"] > 0 and d["leagues"] > 0
    young, old, u19 = d["lists"]
    assert u19["title"].startswith("19 yaş altı") and all(r["age"] <= 19 for r in u19["rows"])
    assert young["title"].startswith("23 yaş altı") and old["title"].startswith("34 yaş üstü")
    for lst, ok in ((young, lambda a: a <= 23), (old, lambda a: a >= 34)):
        assert 0 < len(lst["rows"]) <= 10
        assert all(ok(r["age"]) and r["minutes"] >= 900 for r in lst["rows"])
        scores = [r["overall"] for r in lst["rows"]]
        assert scores == sorted(scores, reverse=True)


def test_name_search_ignores_accents_and_turkish_letters(client):
    def names(q):
        return [r["player_name"] for r in client.post("/api/search", json={"name": q}).json()["rows"]]
    assert names("mbappe") == ["K. Mbappé"]
    assert names("MBAPPÉ") == ["K. Mbappé"]
    assert names("kylian mbappe") == ["K. Mbappé"]
    assert names("sukru gunes") == ["Ş. Güneş"]
    assert names("ilkay yilmaz") == ["İ. Yılmaz"]
    assert names("İLKAY") == ["İ. Yılmaz"]


def test_suggest_while_typing(client):
    s = client.get("/api/suggest", params={"q": "mbap"}).json()
    assert [x["player_name"] for x in s] == ["K. Mbappé"] and s[0]["row_id"]
    assert client.get("/api/suggest", params={"q": "m"}).json() == []
    many = client.get("/api/suggest", params={"q": "ornek"}).json()
    assert len(many) == 8 and len({x["player_id"] for x in many}) == 8


def test_typo_tolerant_suggest_and_search(client):
    s = client.get("/api/suggest", params={"q": "mbape"}).json()
    assert s[0]["player_name"] == "K. Mbappé" and s[0]["similar"] is True
    assert client.get("/api/suggest", params={"q": "mbap"}).json()[0]["similar"] is False
    assert [x["player_name"] for x in client.get("/api/suggest", params={"q": "kilian mbabbe"}).json()] == ["K. Mbappé"]
    res = client.post("/api/search", json={"name": "sukru gunesh"}).json()
    assert [r["player_name"] for r in res["rows"]] == ["Ş. Güneş"] and res["similar_names"]
    res = client.post("/api/search", json={"name": "mbappe"}).json()
    assert res["similar_names"] is False
    assert client.post("/api/search", json={"name": "zzzzzz"}).json()["total"] == 0


def test_overall_sort_and_profile_breakdown(client):
    r = client.post("/api/search", json={"season": 2024, "sort": "overall", "desc": True}).json()
    scores = [x["overall"] for x in r["rows"]]
    assert scores == sorted(scores, reverse=True) and 0 < scores[0] <= 100
    top = r["rows"][0]
    d = client.get(f"/api/player/{top['row_id']}").json()
    o = d["overall"]
    assert o["overall"] == top["overall"] and o["model"] == "Temel"
    assert sum(p["weight"] for p in o["parts"]) == 100 and all(p["name"] for p in o["parts"])
    assert o["mult"] == round(0.6 + 0.4 * o["coef"], 4)


def test_overall_in_csv(client):
    res = client.post("/api/search.csv", json={"season": 2024, "sort": "overall"})
    head = res.content.decode("utf-8-sig").splitlines()[0].split(";")
    assert head[0] == "Overall"


def test_daily_quiz_rotates_and_is_well_formed(client):
    from fn.web.quiz import QUESTIONS
    a = client.get("/api/quiz", params={"day": "2026-12-20"}).json()
    b = client.get("/api/quiz", params={"day": "2026-12-21"}).json()
    assert a["q"] != b["q"] and a == client.get("/api/quiz", params={"day": "2026-12-20"}).json()
    assert client.get("/api/quiz", params={"day": "bozuk"}).status_code == 200
    for x in (a, b):
        assert len(x["options"]) == 3 and 0 <= x["answer"] < 3 and x["why"]
        src = next(q for q in QUESTIONS if q["q"] == x["q"])
        assert x["options"][x["answer"]] == src["options"][src["answer"]]
    assert len({q["q"] for q in QUESTIONS}) == len(QUESTIONS)


def test_screen_files_are_not_served_stale(client):
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"


def test_tactics_board_files(client):
    page = client.get("/").text
    assert 'id="nav-tactics"' in page and 'id="tactics"' in page
    assert "/static/taktik.js" in page and "/static/taktik.css" in page
    js = client.get("/static/taktik.js")
    assert js.status_code == 200 and "FNTactics" in js.text
    assert client.get("/static/taktik.css").status_code == 200


def test_tactics_real_teams_and_squad(client):
    assert client.get("/api/tactics/teams").json()["leagues"] == []     # henüz kadro yok
    demo_data.write_squads()
    t = client.get("/api/tactics/teams").json()
    assert t["season"] == 2024 and t["seasons"][0]["label"] == "2024/25"
    lg = t["leagues"][0]
    assert lg["code"] == "TUR1" and [x["name"] for x in lg["teams"]] == ["Deneme FK", "Örnek Spor"]
    assert lg["teams"][0]["players"] == 26
    sq = client.get("/api/tactics/squad", params={"team_id": lg["teams"][0]["id"], "season": 2024}).json()
    assert sq["team"] == "Deneme FK" and len(sq["players"]) == 26
    starts = [p["starts"] for p in sq["players"]]
    assert starts == sorted(starts, reverse=True)
    assert sq["fetch"] is None and all("squad" in p for p in sq["players"])   # demo veride çekme kaydı yok
    assert client.get("/api/tactics/squad", params={"team_id": 999, "season": 2024}).status_code == 404


def test_about_reads_numbers_from_code(client):
    from fn import overall as OV
    a = client.get("/api/about").json()
    assert len(a["leagues"]) == 28 and a["leagues"][0]["code"] == "ENG1" and a["leagues"][0]["mult"] == 1.0
    tur = next(x for x in a["leagues"] if x["code"] == "TUR1")
    assert tur["coef"] == OV.LEAGUE_COEF["TUR1"] and tur["mult"] == OV.league_multiplier("TUR1")
    names = {d["key"]: d for d in a["stats"]["derived"]}
    assert names["shot_accuracy"]["formula"] == "(İsabetli şut) / (Şut) × 100"
    assert names["shot_accuracy"]["min_den"] == 10
    assert sum(x["weight"] for x in a["overall"]["basic"]["Santrafor"]) == 100
    assert a["percentile"]["min_minutes"] == 900 and a["percentile"]["tie_warn"] == 50
    assert a["fetch"]["seasons"] and a["fetch"]["max_players"] == 60
    assert a["fetch"]["plan"][0] == 2024
    assert set(a["similar"]["weights"]) == set(a["positions"]["names"]) and a["similar"]["min_coverage"] == 0.6
    assert set(a["overall"]["groups"]) == {"Defans", "Orta saha", "Forvet"}
    assert len(a["home"]) == 3 and a["fit"]["swap_min_gain"] == 2


def test_page_has_side_menu(client):
    html = client.get("/").text
    for id_ in ("sidenav", "menu-btn", "nav-players", "nav-tactics", "nav-games", "nav-about", "nav-settings"):
        assert f'id="{id_}"' in html
    assert 'class="mainnav"' not in html


def test_side_menu_players_submenu(client):
    html = client.get("/").text
    for id_ in ("players-toggle", "players-sub", "nav-sub-list", "nav-sub-filter", "nav-sub-similar"):
        assert f'id="{id_}"' in html


def test_label_column_and_filter(client, monkeypatch):
    # Demo oyuncuların ayrıntılı mevkisi yok, rol alamazlar: rolü mevki grubuna göre biz veriyoruz
    from fn import roles
    from fn.web import labels
    real = roles.assign

    def fake(row, detail=None):
        out = real(row, detail)
        if row["position"] == "Forvet":
            out.update(status="ok", approx=True, role=dict(key="st_poacher", name="Bitirici"), hybrid=dict(key="st_target", name="Hedef forvet"))
        return out
    monkeypatch.setattr(roles, "assign", fake)
    labels._cache.clear()
    m = client.get("/api/meta").json()
    assert {"role_label", "badge_label"} <= {i["key"] for i in m["info"] if i["has_data"]}
    assert "role_label" in m["default_columns"]
    assert {"st_poacher", "st_target"} <= {x["key"] for x in m["labels"]} and "gk_line" not in {x["key"] for x in m["labels"]}
    body = {"season": 2024, "sort": "role_label", "desc": False, "page_size": 500}
    rows = client.post("/api/search", json=body).json()["rows"]
    assert rows[0]["role_label"] == "Bitirici / Hedef forvet" and rows[0]["role_approx"]
    assert rows[-1]["role_label"] is None                                  # boşlar sonda
    for key in ("st_poacher", "st_target"):                                # ana ya da ikinci rol
        got = client.post("/api/search", json={**body, "label": key}).json()["rows"]
        assert got and len(got) == sum(r["position"] == "Forvet" for r in rows)
    badge = next(x for x in m["labels"] if x["group"] == "Rozetler")
    got = client.post("/api/search", json={**body, "label": badge["key"]}).json()["rows"]
    assert got and all(badge["name"] in r["badge_label"] for r in got)
    assert client.post("/api/search", json={**body, "label": "yok"}).json()["total"] == 0
    assert "Bitirici / Hedef forvet" in client.post("/api/search.csv", json=body).text


def test_labels_refresh_when_table_changes(client):
    from sqlalchemy import text
    from fn import db
    from fn.web import labels
    with db.engine().begin() as conn:
        first = labels.by_row(conn)
        assert labels.by_row(conn) is first
        conn.execute(text("UPDATE player_search SET shots = shots + 1 WHERE row_id = (SELECT MIN(row_id) FROM player_search WHERE shots IS NOT NULL)"))
        assert labels.by_row(conn) is not first
