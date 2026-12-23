"""Kaleci rolleri (fn/keepers.py)."""
import pytest

from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)
from fn import keepers as K
from fn import roles as R

needs_data = pytest.mark.skipif(not K.DATA_FILE.exists(), reason="keepers.csv.gz depoda yok (bkz. fn/data/README.md)")


def _row(name="David Raya", born="1995-09-15", league="ENG1", year=2024, **extra):
    return dict(position="Kaleci", player_name=name, name_key=name.lower(), birth_date=born, league_code=league,
                season_year=year, minutes=3000) | extra


def _role(row):
    res = R.assign(row)
    return res["role"]["key"] if res["role"] else None


@needs_data
@pytest.mark.parametrize("name,born,league,expected", [
    ("David Raya", "1995-09-15", "ENG1", "gk_sweeper"),
    ("Emiliano Martínez", "1992-09-02", "ENG1", "gk_box_commander"), ("Manuel Neuer", "1986-03-27", "GER1", "gk_sweeper"),
    ("Marc-André ter Stegen", "1992-04-30", "ESP1", "gk_playmaker"), ("Mile Svilar", "1999-08-27", "ITA1", "gk_line")])
def test_known_keepers(name, born, league, expected):
    assert _role(_row(name, born, league)) == expected


@needs_data
def test_role_is_approx_and_only_for_measured_seasons():
    assert R.assign(_row())["approx"]
    assert _role(_row(league="ENG2")) is None and _role(_row(year=2025)) is None    # ölçüm yok
    assert _role(_row(born="1990-09-15")) is None and _role(_row(birth_date=None)) is None


@needs_data
def test_points_and_weights():
    assert K.point(59.5, "save_pct", False) == 0 and K.point(90, "save_pct", False) == 100
    assert K.point(0.07, "set_piece_goals_conceded", True) == 100
    keeper = [r for r in R.ROLES if r.detail == "Kaleci"]
    for r in keeper:                       # ölçülen statlar her rolün ağırlığının en az %70'i
        assert sum(i.weight for i in r.items if i.stat in K.ALL_POINTS) >= 70
    assert len(K.ranked(_row())) == len(keeper)


def test_sweeper_needs_a_high_score_to_be_main_role(monkeypatch):
    value = {}
    monkeypatch.setattr(K, "stats", lambda _row: dict.fromkeys(K.ALL_POINTS, 1))
    monkeypatch.setattr(K, "point", lambda _v, stat, _inv: value.get(stat, 50))
    for score, main in ((75, False), (76, True)):
        value.update(sweeper_actions=score, gk_action_distance=score)
        assert (K.ranked(_row())[0]["key"] == "gk_sweeper") is main


def test_previous_team_counts_half():
    rows = [dict(season=2024, team="B"), dict(season=2023, team="A"), dict(season=2022, team="B"), dict(season=2021, team="B")]
    assert [w for w, _ in K._weighted(_row(), rows)] == pytest.approx([1, 0.35, 0.4])
    career = {"season_rows": [_row(year=2023), _row(year=2024, league="ENG2")]}
    assert [s["season"] for _, s in K._weighted(career, rows)] == [2023]


def test_about(client):  # noqa: F811
    k = client.get("/api/about").json()["roles"]["approx"]["keepers"]
    assert {s["name"] for s in k["stats"]} and len(k["missing"]) == 4
    assert next(s for s in k["stats"] if s["inverse"])["zero"] > next(s for s in k["stats"] if s["inverse"])["ref"]
