import pytest

from fn import overall as OV


def _row(pos="Forvet", league="TUR1", minutes=2000, top=None, **tops):
    r = {"position": pos, "league_code": league, "minutes": minutes}
    for k in OV.WEIGHTS_BASIC[pos]:
        r[f"{k}_top"] = top
    r.update({f"{k}_top": v for k, v in tops.items()})
    return r


def test_league_multiplier():
    assert OV.league_multiplier("ENG1") == 1.0
    assert OV.league_multiplier("TUR1") == pytest.approx(0.804)
    assert OV.league_multiplier("ECU1") == pytest.approx(0.756)
    assert OV.league_multiplier("BRA1") == pytest.approx(0.824)   # elle 0,56
    assert OV.league_multiplier("XXX") is None


def test_average_player_in_premier_league_is_50():
    s = OV.season_score(_row(league="ENG1", top=50), "basic")
    assert s["base"] == 50 and s["bonus"] == 0 and s["score"] == 50


def test_bonus_counts_top10_stats_and_is_capped():
    s = OV.season_score(_row(league="ENG1", top=50, np_goals=5, shots=8), "basic")
    assert s["bonus"] == 2
    s = OV.season_score(_row(league="ENG1", top=5), "basic")
    assert s["bonus"] == OV.BONUS_MAX and s["score"] == 100      # 95 + 5, üst sınır 100


def test_low_minutes_pulled_towards_50():
    full = OV.season_score(_row(league="ENG1", top=10, minutes=2000), "basic")
    low = OV.season_score(_row(league="ENG1", top=10, minutes=300), "basic")
    assert low["conf"] == pytest.approx(1 / 3, abs=1e-3)
    assert 50 < low["score"] < full["score"]


def test_missing_stat_weight_is_redistributed():
    r = _row(league="ENG1", top=20)
    r["goals_per_shot_top"] = None
    s = OV.season_score(r, "basic")
    assert s["base"] == 80                                    # eksik stat puanı düşürmez
    part = next(p for p in s["parts"] if p["stat"] == "goals_per_shot")
    assert part["pct"] is None and part["points"] is None


def test_too_little_data_gives_no_score():
    assert OV.season_score(_row(top=None, np_goals=20), "basic") is None


def test_full_model_only_when_paid_stats_are_filled():
    rows = [_row(top=50) for _ in range(10)]
    assert OV.choose_model("Forvet", rows) == "basic"
    for r in rows:
        for k in OV.WEIGHTS_FULL["Forvet"]:
            r[f"{k}_top"] = 40
        r["penalties_won_top"] = None                        # kaynakta bozuk: %5 eksik yine yeter
    assert OV.choose_model("Forvet", rows) == "full"


def test_blend_two_seasons():
    cur = {"score": 80, "conf": 1.0}
    assert OV.blend(cur, None) == 80
    assert OV.blend(cur, {"score": 50, "conf": 1.0}) == 70
    assert OV.blend(cur, {"score": 50, "conf": 0.1}) > 78     # az oynanan önceki sezonun etkisi az


def test_previous_season_is_blended_in_search_table():
    from fn.pipeline import derive

    def row(pid, year, league, top, minutes=2000):
        r = _row(league=league, top=top, minutes=minutes)
        r.update(player_id=pid, season_year=year, season_label=str(year), league_name=league,
                 minutes_band=None)
        return r

    rows = [row(1, 2024, "ENG1", 20), row(1, 2023, "TUR1", 50), row(2, 2024, "ENG1", 20)]
    derive._fill_overall(rows)
    cur, prev, alone = rows
    assert alone["overall"] == alone["overall_season"] and alone["overall_prev"] is None
    assert cur["overall_prev"] == prev["overall_season"] and cur["overall_prev_label"] == "2023 · TUR1"
    assert prev["overall_season"] < cur["overall"] < cur["overall_season"]


def test_small_pools_are_not_penalised():
    from fn.ranking import rank_against_pool

    def pcts(values):
        out = []
        for top, rank, pool, tie in rank_against_pool(values, values, True):
            out.append(OV.balanced_pct(dict(x_top=top, x_rank=rank, x_pool=pool, x_tie=tie), "x"))
        return out

    assert pcts([3.0]) == [50]                                 # tek kişilik havuz: 0 değil 50
    assert max(pcts([float(i) for i in range(8)])) == 93.75
    # Havuz büyüklüğü ve eşitlik ne olursa olsun ortalama 50
    for values in ([float(i) for i in range(n)] for n in (2, 5, 8, 60)):
        assert sum(pcts(values)) / len(values) == pytest.approx(50)
    for values in ([0.0] * 4, [0.0] * 5, [0.0, 0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 0.0, 2.0, 3.0, 3.0]):
        assert sum(pcts(values)) / len(values) == pytest.approx(50)
