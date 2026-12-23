"""Kadro kurucu ve uyum puanı (fn/uyum.py, /api/squad)."""
import itertools
import random
import re
from pathlib import Path

import pytest

from fn import roles as R
from fn import uyum as U
from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)

TEAM = ("gk_playmaker fb_overlap cb_playmaker cb_aerial fb_tucked dm_deep_playmaker cm_box_to_box "
        "cm_attacking8 w_inside_forward st_target w_sprinter")       # 4-3-3 sırasıyla


def _team(keys=TEAM, badges=None):
    badges = badges or {}
    return [U.Member(f"O{i}", R.BY_ROLE[k].detail, (k,), frozenset(badges.get(i, ()))) for i, k in enumerate(keys.split())]


def test_tables_are_complete():
    outfield = {r.key for r in R.ROLES if r.detail != "Kaleci"}
    keepers = {r.key for r in R.ROLES if r.detail == "Kaleci"}
    assert set(U.FIT_IN) == set(U.FIT_OUT) == outfield and set(U.GK_IN) == set(U.GK_OUT) == keepers
    for places, fits in ((U.PLACES_IN, U.FIT_IN), (U.PLACES_OUT, U.FIT_OUT)):
        assert all(len(v) == len(places) and set(v) <= set(U.LEVELS) for v in fits.values())
    assert len(U.SCHEMES_IN) == len(U.SCHEMES_OUT) == 10
    keys = {p.key for p in U.PLACES_IN + U.PLACES_OUT}
    for s in U.SCHEMES_IN + U.SCHEMES_OUT:
        assert len(s.slots) == 10 and {p for p, _ in s.slots} <= keys
    assert sum(U.SHARES.values()) == 100


def test_formations_match_tactic_board():
    js = (Path(U.__file__).parent / "web/static/taktik.js").read_text(encoding="utf-8")
    slot = r'\[([\d.]+), ([\d.]+), "(\w+)"\]'
    back4 = re.findall(slot, re.search(r"const back4 = (.*);", js)[1])
    body = js[js.index("const FORMATIONS = {"):js.index("const MODES")]
    board = {}
    for name, line in re.findall(r'^\s*"([^"]+)": \[GK, (.*)\],$', body, re.M):
        board[name] = [("0", "0.5", "KL")] + (back4 if "...back4" in line else []) + re.findall(slot, line)
    assert list(board) == list(U.FORMATIONS)
    for name, slots in board.items():
        # Ortadaki yerlerin ve santraforların tarafı yok, diğerlerinin tarafı sahadaki yerinden
        want = [(lab, None if lab == "SNT" or float(w) == 0.5 else "l" if float(w) < 0.5 else "r") for _, w, lab in slots]
        assert want == U.FORMATIONS[name], name


def test_penalty_is_applied_once_per_threshold():
    assert U.penalties([50] * 3 + [20] * 3 + [0]) == []
    assert [(c["level"], c["points"]) for c in U.penalties([50] * 6)] == [(50, 5)]
    assert [(c["level"], c["points"]) for c in U.penalties([20] * 4 + [0] * 3)] == [(20, 10), (0, 15)]


def test_position_points():
    p = U.position_point
    assert p("Bek", "SLB", "4-3-3") == 100 and p("Kanat", "SLB", "4-3-3") == 50 and p("Kanat", "SLKB", "3-5-2") == 75
    assert p("Merkez OS", "DOS", "4-3-3") == 75 and p("Merkez OS", "DOS", "4-2-3-1") == 100
    assert p("Defansif OS", "OOS", "4-2-3-1") == 75
    assert p("Merkez OS", "SNT", "4-3-3") == 25 and p("Santrafor", "KL", "4-3-3") == 0


def test_evaluate_known_team():
    e = U.evaluate("4-3-3", _team())
    assert e["toplu"]["name"] == "3-2-5" and round(e["toplu"]["score"]) == 93
    assert e["mevki"]["score"] == 100 and e["rozet"]["score"] == 4      # hava hakimi + hedef forvet
    assert round(e["raw"]) == 78 and e["score"] == round((e["raw"] - 65) / 30 * 100) and e["swap"] is None
    # Bekler ters tarafta: hücum kanadı kapalı kalır, yer değiştirme önerilir
    keys = TEAM.split()
    keys[1], keys[4] = keys[4], keys[1]
    worse = U.evaluate("4-3-3", _team(" ".join(keys)))
    assert worse["score"] < e["score"] and worse["swap"]["slots"] == [1, 4]
    assert worse["swap"]["players"] == ["O1", "O4"]


def test_warnings_use_player_names():
    e = U.evaluate("4-3-3", _team())
    weak = {n for w in e["warnings"] for n in w["players"]}
    assert "O8" in weak                                    # forvetleşen kanat topsuz kenar dönüşte zayıf
    assert any(w["kind"] == "clash" and set(w["players"]) == {"O9", "O10"} for w in e["warnings"])


def test_badges_and_hybrid():
    assert [U.step_up(v) for v in (0, 20, 50, 75, 100)] == [0, 50, 75, 100, 100]
    m = U.Member("X", "Merkez OS", ("cm_box_to_box", "cm_ten"), frozenset({"press_resistant"}))
    vals = U._place_values(m, U.PLACES_IN, U.FIT_IN)
    assert vals["ID"] == 100 and vals["HA"] == 100 and vals["PV"] == 75 and vals["ST"] == 0
    full = {1: {"set_piece", "penalty_taker"}, 2: {"long_shot", "two_footed"}}
    assert U.team_badges(_team(badges=full))["score"] == 15
    risky = {**full, 3: {"card_risk"}, 4: {"card_risk"}, 5: {"card_risk"}}
    assert U.team_badges(_team(badges=risky))["score"] == 11


def test_squad_api(client, monkeypatch):  # noqa: F811
    rows = client.post("/api/search", json={"season": 2024, "page_size": 11}).json()["rows"]
    ids = [r["player_id"] for r in rows]
    d = client.post("/api/squad", json={"formation": "4-3-3", "players": ids[:3] + [None] * 7 + [999999]}).json()
    assert d["fit"] == {"status": "incomplete", "count": 3}
    assert d["players"][0]["player_name"] == rows[0]["player_name"] and d["players"][3] is None
    assert d["missing"] == [999999] and d["seasons"] == 1
    lab = d["players"][0]["labels"]                        # veri gelene kadar iki etiket de boş, nedeni belli
    assert lab["season"] is None and lab["career"] is None and lab["progress"]["seasons"] == 1
    for bad in ({"formation": "9-9-9", "players": ids}, {"formation": "4-3-3", "players": ids[:5]},
                {"formation": "4-3-3", "players": [ids[0]] * 11}, {"formation": "4-3-3", "players": ids, "basis": "x"}):
        assert client.post("/api/squad", json=bad).status_code == 422

    # Anahtar kapanırsa ekranda "çok yakında" yazar; rolü olmayan oyuncu varsa adı yazılır
    from fn.features import FEATURES
    with monkeypatch.context() as m:
        m.setitem(FEATURES["fit"], "enabled", False)
        assert client.post("/api/squad", json={"formation": "4-3-3", "players": ids}).json()["fit"] == {"status": "soon"}
    full = {"formation": "4-3-3", "players": ids}
    assert client.post("/api/squad", json={**full, "players": [None] + ids[1:]}).json()["fit"] == {"status": "incomplete", "count": 10}
    assert client.post("/api/squad", json=full).json()["fit"]["status"] == "no_role"
    team = dict(zip([r["player_name"] for r in rows], _team()))
    seen = []
    monkeypatch.setattr(U, "member", lambda row, _rows, basis: seen.append(basis) or team[row["player_name"]])
    fit = client.post("/api/squad", json=full).json()["fit"]
    assert fit["status"] == "ok" and fit["result"]["raw"] == pytest.approx(78, abs=0.5)
    client.post("/api/squad", json={**full, "basis": "career"})
    assert seen == ["season"] * 11 + ["career"] * 11       # seçim, puanın hangi etiketle hesaplanacağını belirler


def test_page_and_about(client):  # noqa: F811
    html = client.get("/").text
    for id_ in ("nav-squad", "squad", "sq-pitch", "sq-formation", "sq-fit"):
        assert f'id="{id_}"' in html
    f = client.get("/api/about").json()["fit"]
    assert f["enabled"] and f["shares"]["toplu"] == 30
    assert [(x["level"], x["least"], x["points"]) for x in f["penalties"]] == [(50, 4, 5), (20, 4, 10), (0, 2, 15)]
    assert len(f["toplu"]["rows"]) == 24 and len(f["topsuz"]["schemes"]) == 10


def test_player_list_by_league_and_team(client):  # noqa: F811
    leagues = client.get("/api/squad/filters").json()["leagues"]
    assert {x["code"] for x in leagues} == {"BEL1", "NED1", "POR1", "TUR1"}
    tur = next(x for x in leagues if x["code"] == "TUR1")
    assert len(tur["teams"]) == 12 and all(t.startswith("Türkiye") for t in tur["teams"])

    def get(**q):
        return client.get("/api/squad/players", params=q).json()["rows"]
    rows = get(position="Stoper", league="TUR1")           # demo veride sadece "Defans" grubu var
    assert rows and {(r["position"], r["league_name"]) for r in rows} == {("Defans", "Süper Lig")}
    assert all(r["minutes"] >= 900 for r in rows)
    assert [r["overall"] for r in rows] == sorted((r["overall"] for r in rows), reverse=True)
    team = get(league="TUR1", team=tur["teams"][0])        # takımda az oynayanlar da listelenir
    assert len(team) == 5 and {r["team_name"] for r in team} == {tur["teams"][0]}
    assert get(position="Kaleci", league="YOK") == []


def test_player_who_changed_team_is_listed_under_both(client):  # noqa: F811
    from sqlalchemy import text

    from fn import db
    with db.engine().begin() as conn:
        conn.execute(text("UPDATE player_search SET team_name = 'Eski SK / Yeni SK' WHERE player_id = 5"))
    for t in ("Eski SK", "Yeni SK"):
        assert [r["player_id"] for r in client.get("/api/squad/players", params={"team": t}).json()["rows"]] == [5]


def test_scale_spreads_raw_total():
    assert [U.scaled(v) for v in (50, 65, 80, 95, 99)] == [0, 0, 50, 100, 100]


def test_nobody_is_placed_where_they_cannot_play():
    # puanı yükseltmek için santrafor topsuz oyunda stopere yazılıyordu
    keys = ("gk_sweeper fb_overlap cb_playmaker cb_aggressive fb_wingback dm_destroyer cm_box_to_box cm_attacking8 "
            "w_sprinter st_poacher w_inside_forward")
    e = U.evaluate("4-3-3", _team(keys))
    assert all(p["value"] > 0 for k in ("toplu", "topsuz") for p in e[k]["places"])
    # Mevkisine göre dizilen her dizilişte de 0'lık görev kalmaz
    by_detail = R.by_detail()
    for name, slots in U.FORMATIONS.items():
        for n in range(3):
            team = [U.Member(str(i), U.SLOT_DETAIL[lab], (by_detail[U.SLOT_DETAIL[lab]][(i + n) % len(by_detail[U.SLOT_DETAIL[lab]])].key,))
                    for i, (lab, _) in enumerate(slots)]
            phases = U._phases(name, team)
            assert phases["toplu"][0]["cannot"] == phases["topsuz"][0]["cannot"] == 0, (name, n)


def test_best_places_finds_the_true_best():
    # Bütün dağıtımları tek tek deneyen kaba hesapla aynı sonuç: önce en az 0, sonra kesintili puan
    def rank(values):
        return -values.count(0), sum(values) / 11 - sum(c["points"] for c in U.penalties(values))

    rnd = random.Random(5)
    for _ in range(40):
        raw = [[rnd.choice((0, 20, 20, 50, 50, 75, 100)) for _ in range(6)] for _ in range(6)]
        zeros, score = rank([raw[i][j] for i, j in enumerate(U._best_places(raw))])
        want = max(rank([raw[i][j] for i, j in enumerate(o)]) for o in itertools.permutations(range(6)))
        assert (zeros, round(score, 6)) == (want[0], round(want[1], 6))


def test_no_fitting_scheme_still_scores_and_names_the_player():
    # Santrafor stopere dizilmiş, topsuz hiçbir şema uymuyor: puan verilir, sorun çıkaran oyuncu en üstte yazar
    keys = ("gk_playmaker fb_tucked st_target cb_aerial fb_inverted w_inside_forward cm_playmaker cm_attacking8 "
            "w_inside_forward st_target st_poacher")
    e = U.evaluate("4-4-2", _team(keys))
    assert isinstance(e["score"], int) and e["raw"] > 0
    first = e["warnings"][0]
    assert (first["kind"], first["phase"], first["players"]) == ("nofit", "topsuz", ["O2"])
    assert not any(w["kind"] == "nofit" for w in U.evaluate("4-3-3", _team())["warnings"])
