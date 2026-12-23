"""fn/data/keepers.csv.gz dosyasını üretir (elle, bir kez çalıştırılır).

Kaynak: https://github.com/JaseZiv/worldfootballR_data sürümleri, "fb_big5_advanced_season_stats":
big5_player_keepers_adv.rds, big5_player_keepers.rds, big5_player_passing.rds (FBref, 5 büyük lig).
epl_gk_stats_2025.rda: CRAN'daki ISAR paketi (1.0.1, data klasörü); Premier Lig 2024/25'in tamamı, yarım satırların yerine geçer.
FBref gelişmiş statları Ocak 2026'da kaldırdı; bu dosyalar 2024/25'in başında durmuş.
Lisans notu: veri Opta kaynaklıdır, sadece yerel deneme içindir; herkese açık sitede kullanılmamalı.

Kullanım:  pip install pyreadr pandas
           python tools/kaleci_dosyasi.py <indirilen dosyaların klasörü>
"""
import csv
import gzip
import io
import sys
from pathlib import Path

import pandas as pd
import pyreadr

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fn.keepers import DATA_FILE, FIELDS  # noqa: E402

YARD = 0.9144
KEY = ["Season_End_Year", "Squad", "Comp", "Player", "Url"]


# ISAR sütunu -> keepers_adv sütunu
ISAR = dict(min_p90="n90", corner_kick_goals="CK_Goals", free_kick_goals="FK_Goals",
            post_shot_xG_minus_goals="PSxG+_per__minus__Expected", goal_kick_attempt="Att_Goal",
            gk_launch_percent="Launch_percent_Goal", crosses_faced="Opp_Crosses", crosses_stopped="Stp_Crosses",
            def_actions_out_pen_area="#OPA_Sweeper", avg_dist_def_actions="AvgDist_Sweeper")


def full_season(folder: Path, adv, basic):
    """Premier Lig 2024/25 satırlarını sezonun tamamıyla değiştirir."""
    full = next(iter(pyreadr.read_r(str(folder / "epl_gk_stats_2025.rda")).values()))
    keys = dict(season_end_year="Season_End_Year", squad="Squad", comp="Comp", player="Player", born="Born", url="Url")
    new = full[[*keys, *ISAR]].rename(columns={**keys, **ISAR})
    old = (adv["Season_End_Year"] == 2025) & (adv["Comp"] == "Premier League")
    # Kurtarış sayısı pakette yok: isabetli şut (PSxG / şut başına PSxG) - yenilen gol. Sitede zaten API'nin sayısı kullanılır.
    shots = (full["post_shot_xG"] / full["post_shot_xG_per_shot_on_target"]).round()
    conceded = full["goals"] - full["own_goals_against"]
    saves = new[KEY].assign(Saves=(shots - conceded).clip(lower=0), GA=conceded)
    basic = basic.merge(saves, on=KEY, how="outer", suffixes=("", "_full"))
    for c in ("Saves", "GA"):
        basic[c] = basic.pop(c + "_full").fillna(basic[c])
    return pd.concat([adv[~old], new], ignore_index=True), basic


def main(folder: Path) -> None:
    def read(name):
        return next(iter(pyreadr.read_r(str(folder / f"big5_player_{name}.rds")).values()))
    adv = read("keepers_adv").rename(columns={"Mins_Per_90": "n90"})
    basic = read("keepers")[KEY + ["Saves", "GA", "PKatt_Penalty", "PKsv_Penalty"]]
    passing = read("passing")[KEY + ["Mins_Per_90", "Cmp_Total", "Att_Total", "Cmp_Long", "Att_Long", "PrgP"]]
    adv, basic = full_season(folder, adv, basic)
    d = adv.merge(basic, on=KEY, how="left").merge(passing, on=KEY, how="left")
    dist = d["AvgDist_Sweeper"]
    out = dict(
        id=d["Url"].str.extract(r"/players/(\w+)/")[0], name=d["Player"], born=d["Born"].astype("Int64"),
        season=d["Season_End_Year"].astype(int) - 1, team=d["Squad"], n90=d["n90"], pass_n90=d["Mins_Per_90"],
        psxg_diff=d["PSxG+_per__minus__Expected"], saves=d["Saves"], conceded=d["GA"], sweeper=d["#OPA_Sweeper"],
        dist_sum=(dist * YARD * d["n90"]).round(2), dist_n90=d["n90"].where(dist.notna()),
        crosses=d["Opp_Crosses"], crosses_stopped=d["Stp_Crosses"],
        set_piece_goals=d["CK_Goals"].fillna(0) + d["FK_Goals"].fillna(0),
        goal_kicks=d["Att_Goal"], goal_kicks_long=(d["Att_Goal"] * d["Launch_percent_Goal"] / 100).round(1),
        passes=d["Att_Total"], passes_ok=d["Cmp_Total"], long=d["Att_Long"], long_ok=d["Cmp_Long"], progressive=d["PrgP"],
        penalties=d["PKatt_Penalty"], penalties_saved=d["PKsv_Penalty"])
    table = d.assign(**out)[list(FIELDS)].dropna(subset=["id", "born"]).sort_values(["id", "season", "team"])
    text = io.StringIO()
    w = csv.writer(text, lineterminator="\n")
    w.writerow(FIELDS)
    for row in table.itertuples(index=False):
        w.writerow(["" if v != v or v is None else f"{v:g}" if isinstance(v, float) else v for v in row])
    DATA_FILE.write_bytes(gzip.compress(text.getvalue().encode("utf-8"), mtime=0))
    print(len(table), "satır,", table["id"].nunique(), "kaleci")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
