"""Yaklaşık roller (fn/approx.py)."""
from collections import Counter

import pytest

from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)
from fn import approx as A
from fn import roles as R


def _row(position="Kanat", **extra):
    """API-Football'un verdiği statlarla bir sezon satırı (kimliği eşleşmeyen oyuncu)."""
    p90 = dict(passes=35, duels=12, duels_won=6, tackles=1, dribbles_attempted=4, dribbles_completed=2, fouls_drawn=1.5,
               fouls_committed=1, key_passes=1.5, shots=2, shots_on_target=0.8, np_goals=0.3, assists=0.2,
               interceptions=0.5, blocks=0.2)
    return dict(position=position, minutes=2000, season_year=2024, league_code="ENG1", height_cm=180,
                **{f"{k}_p90": v for k, v in p90.items()}) | extra


def test_aerials_are_calculated_and_missing_stats_estimated():
    out = A.estimate(_row(), "Kanat")
    assert out["aerials_won_p90"] == pytest.approx(6 - 1 - 2 - 1.5)
    assert out["xa_p90"] > 0 and "xa_p90" not in _row()
    # Bir girdi yoksa o mevkinin ortalaması kullanılır, hesap durmaz
    assert A.estimate(_row(key_passes_p90=None), "Kanat")["xa_p90"] is not None


def test_role_is_marked_approx_and_real_stats_win():
    res = R.assign(_row())
    assert res["approx"] and res["role"]["detail"] == "Kanat"
    lab = R.labels(_row(), [_row()], True)
    assert lab["season"]["approx"] and "Sprinter" not in lab["season"]["label"]
    # Gerçek stat gelmişse tahmine dönülmez
    assert not A.usable(_row(xa_p90=0.3))
    real = R.assign(_row(xa_p90=0.3))
    assert real["role"] is None and not real["approx"]


def test_no_role_for_unknown_keepers_or_positions():
    for position in ("Kaleci", "Defans"):
        res = R.assign(_row(position))
        assert res["role"] is None and res["status"] == "veri_yok" and not res["approx"]
    assert not {r.detail for r in A._roles().values()} & {"Kaleci"} and not set(A._roles()) & set(A.OFF_ROLES)


def test_candidates_follow_real_spots():
    main, groups = A._candidates("Merkez OS", Counter(AM=20, RW=8, CM=2))
    assert main == "Merkez OS" and set(groups["Merkez OS"]) == {"cm_attacking8", "cm_ten"}   # 10 numara: box-to-box yok
    assert "Kanat" in groups
    assert "cb_wide" not in A._candidates("Stoper", Counter(CB=20))[1]["Stoper"]
    assert "cb_wide" in A._candidates("Stoper", Counter(CB3=20))[1]["Stoper"]
    assert A.spot_code("Left Midfield", "3-4-2-1") == "LWB" and A.spot_code("Left Midfield", "4-4-2") == "LM"


def test_main_role_comes_from_most_played_position(monkeypatch):
    points = {}
    monkeypatch.setattr(R, "score", lambda _row, items: dict(score=points[items], coverage=1, parts=[]))
    monkeypatch.setattr(A, "spots", lambda _row: spots)
    every = A._roles()

    def main(best, value):
        points.update({r.items: 50 for r in every.values()})
        points[every[best].items] = value
        return A.ranked(_row())[0]["detail"]
    spots = Counter(CB=20, RB=10)
    assert main("fb_overlap", 90) == "Stoper"           # stoper ile bek arasında puan farkı geçemez
    spots = Counter(AM=20, RW=10)
    assert main("w_sprinter", 59) == "Merkez OS" and main("w_sprinter", 61) == "Kanat"
    for spots in (Counter(LW=12, CF=8), Counter(CF=6, RW=6)):       # kanatçıya puan farkıyla forvet rolü verilmez
        assert main("st_false9", 90) == "Kanat"
    spots = Counter(CF=12, LW=8)
    assert main("w_sprinter", 90) == "Kanat" and main("st_false9", 90) == "Santrafor"


def test_winger_who_also_starts_up_front_gets_inside_forward_as_second_role(monkeypatch):
    points = {}
    monkeypatch.setattr(R, "score", lambda _row, items: dict(score=points[items], coverage=1, parts=[]))
    monkeypatch.setattr(A, "spots", lambda _row: spots)
    every = A._roles()

    def top(sprinter, inside):
        points.update({r.items: 50 for r in every.values()})
        points.update({every[k].items: v for k, v in dict(w_sprinter=sprinter, w_inside_forward=inside, st_false9=95).items()})
        return [x["key"] for x in A.ranked(_row())[:2]]
    spots = Counter(LW=14, CF=8)
    assert top(69, 61) == ["w_sprinter", "w_inside_forward"]
    assert top(76, 62) == ["w_sprinter", "st_false9"]               # fark 10 ve üstü: değişmez
    assert top(61, 69) == ["w_inside_forward", "st_false9"]         # zaten Forvetleşen
    spots = Counter(CF=14, LW=8)
    assert top(69, 61)[0] == "st_false9"


def test_career_uses_all_seasons():
    def season(year):
        r = _row()
        return r | {"season_year": year} | {k.removesuffix("_p90"): v * 2000 / 90 for k, v in r.items() if k.endswith("_p90")}
    car = R.career([season(2023), season(2024)], "Kanat")
    assert car["approx"] and car["role"]["key"] == R.assign(_row(dribble_success=50, shot_accuracy=40))["role"]["key"]


def test_about_lists_every_formula(client):  # noqa: F811
    x = client.get("/api/about").json()["roles"]["approx"]
    assert len(x["positions"]) == 6 and len(x["off"]) == 3
    for q in x["positions"]:
        for s in q["stats"]:
            assert (s["kind"] == "tahmin") == ("terms" in s)
            assert s["kind"] != "tahmin" or 1 <= len(s["terms"]) <= 4
    kinds = {s["name"]: s["kind"] for q in x["positions"] for s in q["stats"]}
    assert kinds[R.BY_KEY["hi_sprints"].name_tr] == "yok" and kinds[R.BY_KEY["aerials_won"].name_tr] == "hesap"
