"""Rol ve rozet puanlaması (fn/roles.py)."""
from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)
from fn import roles as R


def _row(position="Forvet", minutes=2000, **p90):
    row = dict(position=position, minutes=minutes, season_year=2024)
    for k, v in p90.items():
        row[k if k.endswith(("_pct", "_success", "_accuracy")) or k in R.BY_KEY and not R.BY_KEY[k].per90
            else f"{k}_p90"] = v
    return row


def test_definitions():
    assert len(R.ROLES) == 28 and len(R.BADGES) == 11
    per_detail = {d: len(rs) for d, rs in R.by_detail().items()}
    assert per_detail == {"Kaleci": 4, "Stoper": 5, "Bek": 5, "Defansif OS": 3, "Merkez OS": 4,
                          "Kanat": 3, "Santrafor": 4}


def test_point():
    assert R.point(3, 3) == 100 and R.point(1.5, 3) == 50 and R.point(6, 3) == 100
    assert R.point(-0.1, 0.2) == 0                       # eksi değer 0 puan
    assert R.point(0.2, 0.3, inverse=True) == 100        # az olması iyi: referans altı tam puan
    assert round(R.point(0.45, 0.3, inverse=True), 6) == 50 and R.point(0.7, 0.3, inverse=True) == 0
    assert R.point(None, 3) is None and R.point(3, None) is None


def _sprinter_row(**extra):
    return _row(hi_sprints=30, progressive_carries=6, dribbles_completed=3, carries_penalty_area=2.5,
                progressive_passes_received=10, dribble_success=60, fouls_drawn=2.5, **extra)


def test_assign_highest_role_and_hybrid():
    res = R.assign(_sprinter_row(), detail="Kanat")
    assert res["role"]["key"] == "w_sprinter" and res["role"]["score"] == 100
    assert res["hybrid"] is None and res["status"] == "ok"
    # Oyun kurucu kanat statları da güçlüyse hibrit
    res = R.assign(_sprinter_row(key_passes=3, line_breaking_passes=6, ground_assists=0.35, accurate_passes=45,
                                 xa=0.3, passes_final_third=5, through_balls_won=0.4), detail="Kanat")
    assert res["hybrid"] and R.label(res) == "Sprinter kanat / Oyun kurucu kanat"


def test_group_mode_and_minutes():
    # 7 mevki yokken Forvet grubundaki bütün roller (kanat + santrafor) yarışır
    res = R.assign(_sprinter_row())
    assert {s["detail"] for s in res["scores"]} == {"Kanat", "Santrafor"}
    assert res["role"]["key"] == "w_sprinter"
    assert R.assign(_sprinter_row() | {"minutes": 450}, detail="Kanat")["status"] == "az_sure"
    low = R.assign(_sprinter_row() | {"minutes": 449}, detail="Kanat")
    assert low["status"] == "yetersiz_sure" and low["role"] is None


def test_coverage_needed():
    # Sprinter ağırlığının sadece %28'i dolu: rol puanı verilmez
    res = R.assign(_row(hi_sprints=30), detail="Kanat")
    assert res["role"] is None and res["status"] == "veri_yok"


def test_badges():
    row = _sprinter_row(pressures=20, high_recoveries=2, pressure_success=30, counterpress_recoveries=1.5,
                        yellow_cards=0.4, fouls_committed=3, red_cards=1)
    got = {b["key"]: b for b in R.badges(row, role_key="w_sprinter")}
    assert got["presser"]["score"] == 100 and got["card_risk"]["warning"]
    assert list(got)[-1] == "card_risk"                  # uyarı rozeti sonda
    # Penaltıcı: sezonda en az 3 penaltı şartı
    pen = _row(penalty_success=100, penalties_taken=2)
    pen["penalties_taken_p90"] = 0.2
    assert "penalty_taker" not in {b["key"] for b in R.badges(pen, role_key="w_sprinter")}
    pen["penalties_taken"] = 4
    assert "penalty_taker" in {b["key"] for b in R.badges(pen, role_key="w_sprinter")}
    # Hava gücü hedef forvete verilmez
    air = _row(aerials_won=5, aerial_win_pct=70)
    assert "aerial" in {b["key"] for b in R.badges(air, role_key="st_poacher")}
    assert "aerial" not in {b["key"] for b in R.badges(air, role_key="st_target")}


def test_career_role_differs():
    def season(year, mins, **tot):
        r = dict(position="Forvet", minutes=mins, season_year=year)
        r.update(tot)
        return r
    sprinter = dict(hi_sprints=30, progressive_carries=6, dribbles_completed=3, carries_penalty_area=2.5,
                    progressive_passes_received=10, fouls_drawn=2.5, dribbles_attempted=5)
    # sayımlar sezon toplamı: 90 dk başına değer × dakika / 90
    seasons = [season(y, 1800, **{k: v * 20 for k, v in sprinter.items()}) for y in (2022, 2023)]
    car = R.career(seasons, "Forvet", "Kanat")
    assert car["role"]["key"] == "w_sprinter" and car["seasons"] == 2 and car["minutes"] == 3600
    # tek sezon ya da az dakika: kariyer rolü yok
    assert R.career(seasons[:1], "Forvet", "Kanat") is None
    finisher = _row(touches_in_box=9, np_goals=0.6, shots_on_target=1.5, npxg=0.5, xg_per_shot=0.15, shots=3.5)
    finisher["season_year"] = 2024
    out = R.player(finisher, seasons, detail="Kanat")
    assert out["season_label"] == "Forvetleşen kanat" and out["career_label"] == "Sprinter kanat"
    assert out["differs"]


def _seasons():
    """İki sezon sprinter, son sezon forvetleşen kanat; kariyerde sezon başına 1 kırmızı kart."""
    sprinter = dict(hi_sprints=30, progressive_carries=6, dribbles_completed=3, carries_penalty_area=2.5,
                    progressive_passes_received=10, fouls_drawn=2.5, dribbles_attempted=5)
    old = [dict(player_name="X", position="Kanat", minutes=2700, season_year=y, red_cards=1, yellow_cards=12,
                fouls_committed=75, **{k: v * 30 for k, v in sprinter.items()}) for y in (2022, 2023)]
    last = _row("Kanat", 1000, touches_in_box=9, np_goals=0.6, shots_on_target=1.5, npxg=0.5, xg_per_shot=0.15, shots=3.5)
    return [last | dict(player_name="X", season_year=2024)] + old


def test_two_labels_and_basis():
    from fn import uyum
    rows = _seasons()
    lab = R.labels(rows[0], rows, True)
    assert lab["season"]["label"] == "Forvetleşen kanat" and lab["career"]["label"].startswith("Sprinter kanat")
    assert lab["differs"] and lab["progress"] == dict(seasons=3, minutes=6400, ok=True)
    assert uyum.member(rows[0], rows).roles[0] == "w_inside_forward"
    career = uyum.member(rows[0], rows, "career")
    assert career.roles[0] == "w_sprinter"
    # Tek sezon: kariyer etiketi yok, uydurulmaz
    one = R.labels(rows[0], rows[:1], True)
    assert one["season"] and one["career"] is None and not one["progress"]["ok"]
    assert uyum.member(rows[0], rows[:1], "career") is None
    # Roller kapalıyken ikisi de boş ama kaç sezon olduğu bilinir
    off = R.labels(rows[0], rows, False)
    assert off["season"] is None and off["career"] is None and off["progress"]["seasons"] == 3


def test_career_badges_use_season_average_for_totals():
    car = R.career(_seasons()[1:], "Kanat")
    red = next(i for b in R.BADGES if b.key == "card_risk" for i in b.items if i.total)
    assert R.stat_value(R.career_row(_seasons()[1:]), red) == 1      # iki sezonda 2 kart: sezon başına 1
    assert "card_risk" in {b["key"] for b in car["badges"]}


def test_about_lists_roles(client):  # noqa: F811
    r = client.get("/api/about").json()["roles"]
    assert sum(len(p["roles"]) for p in r["positions"]) == 28 and len(r["badges"]) == 11
    assert r["method"]["badge_min"] == 70
