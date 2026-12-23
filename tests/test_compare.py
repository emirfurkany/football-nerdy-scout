from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)


def _rows(client, pos="Forvet", n=3, leagues=None):  # noqa: F811
    body = {"season": 2024, "positions": [pos], "include_low": False, "sort": "minutes"}
    if leagues:
        body["leagues"] = leagues
    return client.post("/api/search", json=body).json()["rows"][:n]


def test_compare_basic(client):  # noqa: F811
    rows = _rows(client)
    ids = [r["row_id"] for r in rows]
    d = client.post("/api/compare", json={"row_ids": ids + [ids[0]]}).json()   # tekrar eden atılır
    assert [p["row_id"] for p in d["players"]] == ids and d["pool"] == "own"
    assert d["categories"] and d["radar"]
    for cat in d["categories"]:
        for s in cat["stats"]:
            assert len(s["cells"]) == 3
            assert s["leader"] in (None, 0, 1, 2)
            for c in s["cells"]:
                assert c["pct"] is None or 0 <= c["pct"] <= 100
    # Kendi ligi havuzu: profil ekranındaki "en iyi %" ile aynı
    prof = client.get(f"/api/player/{ids[0]}").json()
    top = {s["key"]: s["top"] for c in prof["categories"] for s in c["stats"]}
    for cat in d["categories"]:
        for s in cat["stats"]:
            if s["ranked"] and top.get(s["key"]) is not None:
                assert abs(s["cells"][0]["pct"] - (100 - top[s["key"]])) < 0.11
    assert sum(p["leads"] for p in d["players"]) <= sum(len(c["stats"]) for c in d["categories"])


def test_compare_all_leagues_pool(client):  # noqa: F811
    a = _rows(client, n=1, leagues=["BEL1"])[0]
    b = _rows(client, n=1, leagues=["NED1"])[0]
    own = client.post("/api/compare", json={"row_ids": [a["row_id"], b["row_id"]]}).json()
    assert any("Tüm ligler" in n for n in own["notes"])
    d = client.post("/api/compare", json={"row_ids": [a["row_id"], b["row_id"]], "pool": "all"}).json()
    assert d["pool"] == "all"
    sizes = {c["pool"] for cat in d["categories"] for s in cat["stats"] for c in s["cells"] if c["pool"]}
    own_sizes = {c["pool"] for cat in own["categories"] for s in cat["stats"] for c in s["cells"] if c["pool"]}
    assert max(sizes) > max(own_sizes)      # tüm ligler havuzu daha büyük


def test_compare_mixed_and_missing(client):  # noqa: F811
    f = _rows(client, "Forvet", 1)[0]
    g = _rows(client, "Kaleci", 1)[0]
    d = client.post("/api/compare", json={"row_ids": [f["row_id"], g["row_id"], 999999]}).json()
    assert len(d["players"]) == 2 and d["missing"] == [999999]
    assert any("farklı mevkilerde" in n for n in d["notes"])
    names = {s["key"] for c in d["categories"] for s in c["stats"]}
    assert "saves" in names or "save_pct" in names        # kaleci statları da görünür
    d = client.post("/api/compare", json={"row_ids": [1, 2, 3, 4, 5]}).json()
    assert len(d["players"]) <= 3
