"""Lig katsayısı ve overall puan (0-100).

Hesap:

  1. Mevki puanı: oyuncunun kendi ligi + sezonu + mevkisindeki yüzdelik puanlarının mevki
     tablosundaki ağırlıklarla ortalaması. Boş stat varsa ağırlığı diğerlerine dağılır.
     Yüzdelik puanı = 100 × (havuz − sıra + 0,5) / havuz (bkz. balanced_pct).
  2. Güçlü yan bonusu: tablodaki her stat için en iyi %10'daysa +1, en fazla +5.
  3. Süre güveni: g = min(1, dakika / 900). Puan ortalamaya (50) doğru çekilir:
     50 + (mevki puanı + bonus − 50) × g
  4. Lig çarpanı: 0,6 + 0,4 × lig katsayısı (Premier Lig = 1,00).
  5. İki sezon: önceki sezon da varsa overall = (2/3 × g × bu sezon + 1/3 × g' × önceki sezon)
     / (2/3 × g + 1/3 × g'). Az oynanan sezonun sözü azdır.

Mevki tabloları 7 mevkiye göredir. "Defans", "Orta saha" ve "Forvet" tabloları sadece ayrıntılı
mevkisi henüz bilinmeyen oyuncular içindir (fn/positions.py).

Mevki tablosu: "temel" (bugün API-Football'dan gelen statlar) ve "tam" (ücretli statlar
dolunca). Bir lig-sezon-mevkide tam tablonun ağırlığının en az %80'i dolu statlardan oluşuyorsa
(stat oyuncuların en az %80'inde doluysa "dolu" sayılır) tam tablo kullanılır.
"""
from fn.leagues import LEAGUES
from fn.positions import DETAILS, GROUPS
from fn.ranking import MIN_MINUTES

# ---------------------------------------------------------------- lig katsayısı

# Premier Lig = 1,00. Avrupa 1. ligleri: UEFA ülke katsayısı, son 5 yıl (17 Aralık 2026).
# Diğerleri: Global Football Rankings lig puanından UEFA ölçeğine çevrilen tahmin (19 Aralık 2026).
# Brezilya veride 0,63 çıktı, elle 0,56'ya çekildi.
# Değerler buradan elle değiştirilebilir.
LEAGUE_COEF: dict[str, float] = {
    "ENG1": 1.00, "ITA1": 0.87, "ESP1": 0.82, "GER1": 0.80, "FRA1": 0.69,
    "POR1": 0.65, "BEL1": 0.62, "BRA1": 0.56, "NED1": 0.54, "TUR1": 0.51,
    "ARG1": 0.48, "ENG2": 0.46, "DEN1": 0.43, "COL1": 0.40, "NOR1": 0.39,
    "ECU1": 0.39, "GER2": 0.36, "RUS1": 0.36, "ESP2": 0.35, "URU1": 0.33,
    "SUI1": 0.31, "AUT1": 0.28, "FRA2": 0.27, "CRO1": 0.26, "ITA2": 0.26,
    "ROU1": 0.25, "SRB1": 0.19, "TUR2": 0.15,
}

LEAGUE_EFFECT = 0.4     # "lig etkisi gücü": 0 = lig önemsiz, 1 = katsayı doğrudan çarpılır
FULL_COVERAGE = 0.8     # tam tabloya geçiş eşiği
MIN_WEIGHT_SHARE = 0.5  # tablonun ağırlığının en az yarısı dolu değilse puan verilmez
BONUS_TOP = 10          # en iyi %10
BONUS_MAX = 5
SEASON_WEIGHTS = (2 / 3, 1 / 3)   # bu sezon, önceki sezon


def league_multiplier(code: str) -> float | None:
    coef = LEAGUE_COEF.get(code)
    if coef is None:
        return None
    return round(1 - LEAGUE_EFFECT + LEAGUE_EFFECT * coef, 4)


def minutes_confidence(minutes: float | None) -> float:
    return round(min(1.0, (minutes or 0) / MIN_MINUTES), 4)


# ---------------------------------------------------------------- mevki ağırlıkları

WEIGHTS_BASIC: dict[str, dict[str, int]] = {
    "Stoper": {
        "interceptions": 20, "duel_success": 20, "duels_won": 15, "blocks": 15, "tackles": 10,
        "passes": 10, "fouls_committed": 5, "yellow_cards": 5,
    },
    "Bek": {
        "tackles": 15, "duel_success": 15, "key_passes": 15, "interceptions": 10, "duels_won": 10,
        "assists": 10, "dribbles_completed": 10, "passes": 5, "fouls_committed": 5, "yellow_cards": 5,
    },
    "Defansif OS": {
        "tackles_interceptions": 25, "passes": 20, "duels_won": 15, "duel_success": 15,
        "key_passes": 5, "assists": 5, "blocks": 5, "fouls_committed": 5, "yellow_cards": 5,
    },
    "Merkez OS": {
        "key_passes": 20, "assists": 15, "passes": 15, "np_goals": 10, "dribbles_completed": 10,
        "tackles_interceptions": 10, "duels_won": 5, "duel_success": 5, "shots": 5, "fouls_drawn": 5,
    },
    "Kanat": {
        "dribbles_completed": 20, "key_passes": 20, "assists": 15, "np_goals": 15, "duels_won": 10,
        "shots": 5, "shots_on_target": 5, "fouls_drawn": 5, "tackles_interceptions": 5,
    },
    "Santrafor": {
        "np_goals": 30, "shots_on_target": 15, "shots": 10, "goals_per_shot": 10, "assists": 10,
        "duels_won": 10, "key_passes": 5, "dribbles_completed": 5, "fouls_drawn": 5,
    },
    "Forvet": {
        "np_goals": 25, "shots": 10, "shots_on_target": 10, "goals_per_shot": 10, "assists": 10,
        "key_passes": 10, "dribbles_completed": 10, "duels_won": 10, "fouls_drawn": 5,
    },
    "Orta saha": {
        "key_passes": 15, "tackles_interceptions": 15, "assists": 10, "passes": 10, "duels_won": 10,
        "dribbles_completed": 10, "np_goals": 10, "shots": 5, "fouls_drawn": 5, "duel_success": 5,
        "fouls_committed": 5,
    },
    "Defans": {
        "tackles": 15, "interceptions": 15, "duels_won": 15, "duel_success": 15, "blocks": 10,
        "passes": 10, "key_passes": 5, "goals": 5, "fouls_committed": 5, "yellow_cards": 5,
    },
    "Kaleci": {
        "save_pct": 45, "goals_conceded": 25, "saves": 15, "passes": 10, "penalties_saved": 5,
    },
}

WEIGHTS_FULL: dict[str, dict[str, int]] = {
    "Stoper": {
        "aerial_win_pct": 15, "aerials_won": 10, "tackles_interceptions": 10, "duel_success": 10,
        "blocks": 10, "dribbled_past_rate": 10, "progressive_passes": 10,
        "pass_accuracy_under_pressure": 10, "clearances": 5, "errors_lead_to_goal": 5, "pass_accuracy": 5,
    },
    "Bek": {
        "tackles_interceptions": 15, "duel_success": 10, "dribbled_past_rate": 10,
        "progressive_carries": 10, "progressive_passes": 10, "accurate_crosses": 10, "xa": 10, "sca": 5,
        "aerial_win_pct": 5, "pass_accuracy_under_pressure": 5, "high_recoveries": 5,
        "errors_lead_to_goal": 5,
    },
    "Defansif OS": {
        "tackles_interceptions": 20, "progressive_passes": 15, "pass_accuracy_under_pressure": 10,
        "line_breaking_passes": 10, "duel_success": 10, "pass_accuracy": 10, "high_recoveries": 5,
        "counterpress_recoveries": 5, "aerial_win_pct": 5, "ball_losses": 5, "errors_lead_to_goal": 5,
    },
    "Merkez OS": {
        "xa": 15, "sca": 15, "progressive_passes": 15, "progressive_carries": 10, "npxg": 10,
        "pass_accuracy_under_pressure": 5, "line_breaking_passes": 5, "dribbles_completed": 5,
        "tackles_interceptions": 5, "high_recoveries": 5, "pass_accuracy": 5, "ball_losses": 5,
    },
    "Kanat": {
        "xa": 15, "dribbles_completed": 15, "npxg": 10, "np_goals": 10, "sca": 10,
        "progressive_carries": 10, "touches_in_box": 10, "accurate_crosses": 5, "high_recoveries": 5,
        "progressive_passes_received": 5, "ball_losses": 5,
    },
    "Santrafor": {
        "npxg": 20, "np_goals": 20, "touches_in_box": 10, "goals_minus_xg": 10, "aerials_won": 10,
        "xg_per_shot": 5, "xa": 5, "sca": 5, "big_chances_created": 5,
        "progressive_passes_received": 5, "high_recoveries": 5,
    },
    "Forvet": {
        "npxg": 15, "np_goals": 15, "xa": 10, "touches_in_box": 10, "goals_minus_xg": 5,
        "xg_per_shot": 5, "sca": 5, "big_chances_created": 5, "dribbles_completed": 5,
        "progressive_passes_received": 5, "aerials_won": 5, "high_recoveries": 5,
        "penalties_won": 5, "ball_losses": 5,
    },
    "Orta saha": {
        "progressive_passes": 15, "xa": 10, "sca": 10, "progressive_carries": 10,
        "pass_accuracy_under_pressure": 10, "tackles_interceptions": 10, "line_breaking_passes": 5,
        "high_recoveries": 5, "counterpress_recoveries": 5, "dribbles_completed": 5, "npxg": 5,
        "pass_accuracy": 5, "ball_losses": 5,
    },
    "Defans": {
        "tackles_interceptions": 15, "duel_success": 10, "aerial_win_pct": 10,
        "dribbled_past_rate": 10, "progressive_passes": 10, "aerials_won": 5, "clearances": 5,
        "blocks": 5, "errors_lead_to_goal": 5, "pass_accuracy_under_pressure": 5,
        "pass_accuracy": 5, "progressive_carries": 5, "accurate_crosses": 5,
        "post_recovery_pass_accuracy": 5,
    },
    "Kaleci": {
        "psxg_minus_conceded": 40, "save_pct": 15, "saves_inside_box": 10, "sweeper_actions": 10,
        "long_ball_accuracy": 10, "pass_accuracy": 5, "errors_lead_to_goal": 5,
        "penalties_saved": 5,
    },
}

MODEL_NAMES = {"basic": "Temel", "full": "Tam veri"}


def _check() -> None:
    from fn.stats_catalog import BY_KEY
    for table in (WEIGHTS_BASIC, WEIGHTS_FULL):
        assert set(table) == {*DETAILS, *GROUPS}, "her mevkinin ağırlık tablosu olmalı"
        for pos, w in table.items():
            assert sum(w.values()) == 100, f"{pos} ağırlıkları 100 etmiyor: {sum(w.values())}"
            for k in w:
                assert k in BY_KEY and BY_KEY[k].ranked, f"{pos}: {k} katalogda yok ya da sıralanmıyor"
    assert set(LEAGUE_COEF) == {lg.code for lg in LEAGUES}, "her ligin katsayısı olmalı"


_check()


# ---------------------------------------------------------------- hesap

def choose_model(position: str | None, rows: list[dict]) -> str:
    """Bir lig-sezon-mevki grubu için hangi tablo kullanılacak: "full" ya da "basic"."""
    full = WEIGHTS_FULL.get(position or "")
    if not full or not rows:
        return "basic"
    n = len(rows)
    covered = sum(w for k, w in full.items()
                  if sum(1 for r in rows if r.get(f"{k}_top") is not None) >= FULL_COVERAGE * n)
    return "full" if covered >= FULL_COVERAGE * 100 else "basic"


def balanced_pct(row: dict, stat: str) -> float | None:
    """Statın 0-100 yüzdelik puanı: havuzda geçtiği oyuncular + kendisi için yarım kişi.

    Yarım pay olmadan (100 − "en iyi %X") küçük havuzlar cezalanıyordu: tek kişilik havuzda 0,
    8 kişilikte birinci en çok 87,5 alıyordu. Böylece havuz ne kadar küçük olursa olsun ortalama 50'dir.
    """
    top = row.get(f"{stat}_top")
    if top is None:
        return None
    rank, n = row.get(f"{stat}_rank"), row.get(f"{stat}_pool")
    if not rank or not n:
        return 100 - top
    # Çift sayıda eşit oyuncuda sıra (fn/ranking.py) zaten tam ortaya denk gelir, yarım pay eklenmez
    ties = round((row.get(f"{stat}_tie") or 0) * n / 100)
    half = 0 if ties and ties % 2 == 0 else 0.5
    return min(100.0, 100 * (n - rank + half) / n)


def season_score(row: dict, model: str) -> dict | None:
    """Tek sezonluk overall ve dökümü. Mevki tablosu yoksa ya da veri yetersizse None."""
    weights = (WEIGHTS_FULL if model == "full" else WEIGHTS_BASIC).get(row.get("position") or "")
    mult = league_multiplier(row.get("league_code") or "")
    if not weights or mult is None:
        return None
    parts = []
    for k, w in weights.items():
        parts.append((k, w, balanced_pct(row, k)))
    have = [(k, w, p) for k, w, p in parts if p is not None]
    used = sum(w for _, w, _ in have)
    if used < MIN_WEIGHT_SHARE * 100:
        return None
    base = sum(w * p for _, w, p in have) / used
    bonus = min(BONUS_MAX, sum(1 for k, _, p in have if p is not None and row[f"{k}_top"] <= BONUS_TOP))
    conf = minutes_confidence(row.get("minutes"))
    shrunk = 50 + (base + bonus - 50) * conf
    score = max(0.0, min(100.0, shrunk * mult))
    return dict(
        model=model, base=round(base, 1), bonus=bonus, conf=conf, mult=mult,
        coef=LEAGUE_COEF[row["league_code"]], score=round(score, 1),
        parts=[dict(stat=k, weight=w, pct=None if p is None else round(p, 1),
                    share=None if p is None else round(w / used * 100, 1),
                    points=None if p is None else round(w / used * p, 1)) for k, w, p in parts],
    )


def blend(current: dict, previous: dict | None) -> float:
    """Bu sezon ve önceki sezonun overall'ını süre güveniyle ağırlıklı birleştirir."""
    if previous is None:
        return current["score"]
    wc = SEASON_WEIGHTS[0] * current["conf"]
    wp = SEASON_WEIGHTS[1] * previous["conf"]
    if wc + wp == 0:
        return current["score"]
    return round((wc * current["score"] + wp * previous["score"]) / (wc + wp), 1)
