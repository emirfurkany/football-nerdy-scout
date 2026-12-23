from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)


def _row(client, pos="Forvet"):  # noqa: F811
    r = client.post("/api/search", json={"season": 2024, "positions": [pos], "include_low": False,
                                         "sort": "minutes"}).json()
    return r["rows"][0]


def test_similar_players(client):  # noqa: F811
    me = _row(client)
    d = client.post(f"/api/similar/{me['row_id']}", json={}).json()
    assert d["target"]["row_id"] == me["row_id"] and d["features"]
    rows = d["rows"]
    assert rows and all(r["position"] == "Forvet" for r in rows)
    assert all(r["player_id"] != me["player_id"] for r in rows)
    assert all((r["minutes"] or 0) >= 900 for r in rows)
    sims = [r["similarity"] for r in rows]
    assert sims == sorted(sims, reverse=True) and all(0 <= s <= 100 for s in sims)
    assert len({r["player_id"] for r in rows}) == len(rows)


def test_similar_filters(client):  # noqa: F811
    me = _row(client)
    own = me["league_code"]
    d = client.post(f"/api/similar/{me['row_id']}", json={"other_leagues": True, "age_max": 25, "min_minutes": 0}).json()
    assert all(r["league_code"] != own and r["age"] <= 25 for r in d["rows"])
    d = client.post(f"/api/similar/{me['row_id']}", json={"leagues": ["BEL1"]}).json()
    assert all(r["league_code"] == "BEL1" for r in d["rows"])
    d = client.post(f"/api/similar/{me['row_id']}", json={"cheaper": True}).json()
    from fn.overall import LEAGUE_COEF
    assert all(LEAGUE_COEF[r["league_code"]] < LEAGUE_COEF[own] for r in d["rows"])
    assert client.post("/api/similar/999999", json={}).status_code == 404


def test_watchlist_roundtrip(client):  # noqa: F811
    from tests.test_accounts import signup
    signup(client)
    me = _row(client, "Defans")
    pid = me["player_id"]
    assert client.get(f"/api/watchlist/{pid}").json()["item"] is None
    it = client.put(f"/api/watchlist/{pid}", json={"name": me["player_name"]}).json()["item"]
    assert it["note"] == "" and it["rating"] is None and it["tags"] == []
    it = client.put(f"/api/watchlist/{pid}", json={"note": "Sol ayak zayıf", "rating": 9, "set_rating": True,
                                                    "tags": ["Kiralık aday", "kiralık aday", " Yaz takibi "]}).json()["item"]
    assert it["rating"] == 5 and it["tags"] == ["Kiralık aday", "Yaz takibi"] and it["note"] == "Sol ayak zayıf"
    # Sadece not değişince puan ve etiketler korunur
    it = client.put(f"/api/watchlist/{pid}", json={"note": "güncel"}).json()["item"]
    assert it["rating"] == 5 and it["tags"] == ["Kiralık aday", "Yaz takibi"]
    lst = client.get("/api/watchlist").json()
    assert lst["items"][0]["player"]["row_id"] == me["row_id"]
    assert dict(lst["tags"]) == {"Kiralık aday": 1, "Yaz takibi": 1}
    assert client.delete(f"/api/watchlist/{pid}").json()["removed"]
    assert client.get("/api/watchlist").json()["items"] == []


def test_coming_soon_infrastructure(client):  # noqa: F811
    feats = client.get("/api/meta").json()["features"]
    assert set(feats) == {"roles", "fit", "templates", "teams", "progression"}
    assert [k for k, f in feats.items() if f["enabled"]] == ["roles", "fit"]
    roles = client.get("/api/roles").json()["roles"]
    assert roles and not all(r["ready"] for r in roles)          # ücretli statlar yok
    me = _row(client)
    got = client.get(f"/api/roles?row_id={me['row_id']}").json()
    assert got["badges"] and got["method"]["min_minutes"] == 900
    season = got["player"]["season"]
    assert season["approx"] == bool(season["role"])              # rolü ayıran statlar yok: rol ancak yaklaşık
    tpl = client.get("/api/templates").json()["templates"]
    assert tpl and all(t["missing"] or t["ready"] for t in tpl)
    team = client.get("/api/team", params={"team": me["team_name"], "league": me["league_code"], "season": 2024}).json()
    assert team["positions"] and all("weaknesses" in p for p in team["positions"])
    prog = client.get(f"/api/player/{me['player_id']}/progression").json()
    assert prog["seasons"] and not prog["ready"]                 # tek sezon
    assert client.get("/api/rising").json()["rows"] == []
