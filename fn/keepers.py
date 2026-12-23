"""Yaklaşık kaleci rolleri: 5 büyük ligde kaleciler için ölçülmüş statlardan.

Kaleci rollerini ayıran statlar (kesilen orta, ceza sahası dışı müdahale, kısa kale vuruşu...) API-Football'da
yok ve oradaki statlardan tahmin de edilemiyor (denendi: ana rol doğruluğu, herkese en sık rolü vermekten iyi
değil). Bu yüzden fn/approx.py'deki gibi formül kullanılmaz; ölçülmüş değerler fn/data/keepers.csv.gz'den okunur
(tools/kaleci_dosyasi.py üretir). Dosya 2017/18'den 2024/25'in ilk 5-9 haftasına kadar; 2024/25'in tamamı
sadece Premier Lig'de var (öteki 4 ligde yalnız pas sayıları tam). Rollerin tanımı ve ağırlıkları fn/roles.py'dedir, burada değişmez.

  * O sezonun yanına önceki 2 sezon da katılır (SEASON_WEIGHTS); başka takımdaki sezonun ağırlığı yarıya iner,
    çünkü kalecinin tarzı takımla değişiyor. Kariyer etiketinde ölçümü olan bütün sezonlar eşit sayılır.
  * Kurtarış % ve kurtarış sayısı varsa API-Football'dan, sezonun tamamından gelir.
  * Puan: ALL_POINTS'teki "taban" 0, "yüz" 100 puan (en zayıf ve en iyi %10'un sınırı, 2022/23 ve sonrası,
    en az 10 maçlık kaleciler). Taban olmasa kurtarış yüzdesi gibi dar aralıklı statlar herkese 85+ puan veriyordu.
  * Ölçümü olmayan kaleciye (diğer ligler, o sezon kaydı olmayanlar) rol verilmez.

Veri FBref/Opta kaynaklıdır, sadece yerel denemede kullanılır: site herkese açılmadan lisanslı kaynakla değişmeli.
"""
import csv
import gzip
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from fn.stats_catalog import BY_KEY
from fn.textnorm import fold

DATA_FILE = Path(__file__).resolve().parent / "data" / "keepers.csv.gz"
LEAGUES = ("ENG1", "ESP1", "GER1", "ITA1", "FRA1")
SEASON_WEIGHTS = (1.0, 0.7, 0.4)     # bu sezon, bir önceki, iki önceki
OTHER_TEAM = 0.5
MIN_NINETIES = 450 / 90              # ölçülmüş süre en az 450 dk (roles.LOW_MINUTES)
MIN_COVERAGE = 0.7
INSIDE_BOX_SHARE = 0.60              # kurtarışların ceza sahası içinden olan payı (StatsBomb 2015/16)
MIN_PENALTIES = 5
# "Libero kalecisi"nin 4 statından 2'si ölçülüyor, puanı kolay yükseliyor. Web araştırmasında 76'nın altındaki
# 6 kalecinin hiçbirinde bu etiket tam uymadı; altındaysa ana rol sıradaki roldür (örnek küçük, yeni veride bak).
MIN_SWEEPER = 76

# stat: (0 puan, 100 puan). Az olması iyi olan kalemlerde ikisi yer değiştirir (roles.I.inverse).
ALL_POINTS: dict[str, tuple[float, float]] = {
    "psxg_minus_conceded": (-0.28, 0.19), "save_pct": (59.5, 75.0), "saves_inside_box": (1.33, 2.27),
    "gk_action_distance": (10.5, 15.9), "penalty_save_pct": (0, 39), "crosses_stopped_pct": (2.8, 8.8),
    "sweeper_actions": (0.53, 1.76), "crosses_stopped": (0.40, 1.27), "set_piece_goals_conceded": (0.07, 0.32),
    "passes": (28.8, 42.6), "progressive_passes": (0, 0.10), "long_ball_accuracy": (38.3, 58.1),
    "accurate_passes": (18.9, 33.5), "short_goal_kick_pct": (27.0, 72.5),
}
# Dosyadaki sayımlar; n90 ve pass_n90 90 dakika sayısı, dist_sum metre × müdahale süresi (n90)
COUNTS = ("n90", "pass_n90", "psxg_diff", "saves", "conceded", "sweeper", "dist_sum", "dist_n90", "crosses", "crosses_stopped",
          "set_piece_goals", "goal_kicks", "goal_kicks_long", "passes", "passes_ok", "long", "long_ok", "progressive",
          "penalties", "penalties_saved")
FIELDS = ("id", "name", "born", "season", "team", *COUNTS)


def _words(text: str | None) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z]+", fold(text or "")))


@lru_cache(maxsize=1)
def _data() -> tuple[dict[int, dict[str, tuple]], dict[str, list[dict]]]:
    """({doğum yılı: {kimlik: (ad kelimeleri, soyad)}}, {kimlik: sezon satırları})"""
    by_born: dict[int, dict[str, tuple]] = defaultdict(dict)
    seasons: dict[str, list[dict]] = defaultdict(list)
    if DATA_FILE.exists():
        with gzip.open(DATA_FILE, "rt", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                last = re.findall(r"[a-z]+", fold(r["name"]))[-1]
                by_born[int(r["born"])][r["id"]] = (_words(r["name"]), last)
                seasons[r["id"]].append(dict(season=int(r["season"]), team=r["team"],
                                             **{k: float(r[k] or 0) for k in COUNTS}))
    return dict(by_born), dict(seasons)


def find(row: dict) -> str | None:
    """Kalecinin veri dosyasındaki kimliği: doğum yılı ve isim; birden çok aday varsa None."""
    born = str(row.get("birth_date") or "")[:4]
    if not born.isdigit():
        return None
    words = _words(row.get("name_key")) | _words(row.get("player_name"))
    people = _data()[0].get(int(born), {})
    full = [k for k, (w, _) in people.items() if w <= words]
    hits = full or [k for k, (w, last) in people.items() if last in words and len(last) > 3]
    return hits[0] if len(hits) == 1 else None


def _weighted(row: dict, seasons: list[dict]) -> list[tuple[float, dict]]:
    """Etikete katılan sezonlar ve ağırlıkları; o sezonun ölçümü yoksa boş."""
    rows = row.get("season_rows")
    if rows:                                                       # tüm kariyer (roles.career_row)
        years = {r.get("season_year") for r in rows if r.get("league_code") in LEAGUES}
        return [(1.0, s) for s in seasons if s["season"] in years]
    year = row.get("season_year")
    now = [s for s in seasons if s["season"] == year]
    if row.get("league_code") not in LEAGUES or not now:
        return []
    teams = {s["team"] for s in now}
    return [(SEASON_WEIGHTS[year - s["season"]] * (1 if s["team"] in teams else OTHER_TEAM), s)
            for s in seasons if 0 <= year - s["season"] < len(SEASON_WEIGHTS)]


def stats(row: dict) -> dict[str, float | None] | None:
    """Kalecinin rol statları (90 dk başına ya da oran); ölçümü yoksa None."""
    key = find(row)
    used = _weighted(row, _data()[1][key]) if key else []
    if sum(s["n90"] for _, s in used) < MIN_NINETIES:
        return None
    t = {k: sum(w * s[k] for w, s in used) for k in COUNTS}

    def per(k, n="n90", scale=1.0):
        return scale * t[k] / t[n] if t[n] else None
    faced = t["saves"] + t["conceded"]
    saves = row.get("saves_p90") or per("saves")                   # 0: API o kalecinin statını hiç vermemiş
    short = per("goal_kicks_long", "goal_kicks", 100)
    return dict(
        psxg_minus_conceded=per("psxg_diff"),
        save_pct=row.get("save_pct") or (100 * t["saves"] / faced if faced else None),
        saves_inside_box=None if saves is None else saves * INSIDE_BOX_SHARE,
        gk_action_distance=per("dist_sum", "dist_n90"),
        penalty_save_pct=per("penalties_saved", "penalties", 100)
        if sum(s["penalties"] for _, s in used) >= MIN_PENALTIES else None,
        crosses_stopped_pct=per("crosses_stopped", "crosses", 100), crosses_stopped=per("crosses_stopped"),
        sweeper_actions=per("sweeper"), set_piece_goals_conceded=per("set_piece_goals"),
        passes=per("passes", "pass_n90"), accurate_passes=per("passes_ok", "pass_n90"),
        progressive_passes=per("progressive", "pass_n90"), long_ball_accuracy=per("long_ok", "long", 100),
        short_goal_kick_pct=None if short is None else 100 - short)


def point(value: float, stat: str, inverse: bool) -> float:
    low, high = ALL_POINTS[stat]
    p = min(100.0, max(0.0, (value - low) / (high - low) * 100))
    return 100 - p if inverse else p


def ranked(row: dict) -> list[dict]:
    """Kalecinin rol puanları, ana rol başta (boş: ölçümü yok). Biçimi fn/approx.py ranked ile aynı."""
    from fn import roles
    values = stats(row)
    if values is None:
        return []
    out = []
    for r in roles.ROLES:
        if r.detail != "Kaleci":
            continue
        parts, weight, total = [], 0, 0.0
        for i in r.items:
            v = values.get(i.stat)
            pt = None if v is None else point(v, i.stat, i.inverse)
            ref = ALL_POINTS[i.stat][0 if i.inverse else 1] if i.stat in ALL_POINTS else None
            parts.append(dict(stat=i.stat, name=BY_KEY[i.stat].name_tr, weight=i.weight, ref=ref, inverse=i.inverse,
                              value=v, point=None if pt is None else round(pt, 1)))
            if pt is not None:
                weight += i.weight
                total += i.weight * pt
        if weight >= MIN_COVERAGE * 100:
            out.append(dict(key=r.key, name=r.name, detail=r.detail, score=round(total / weight, 1),
                            coverage=round(weight / 100, 2), parts=parts))
    out.sort(key=lambda x: -x["score"])
    if len(out) > 1 and out[0]["key"] == "gk_sweeper" and out[0]["score"] < MIN_SWEEPER:
        out[0], out[1] = out[1], out[0]
    return out


# Önceki 2 sezonun ölçümü, sonraki sezonun rolünü ne kadar tutturuyor (2022/23 ve 2023/24, en az 15 maç, aynı takım):
# (ana rol aynı, ana rollerden biri ötekinin iki etiketi arasında, rastgele tutma), yüzde
REPEAT = (47, 70, 28)


def about() -> dict:
    """Hakkında sayfası için: kaleci statları, 0 ve 100 puan değerleri."""
    from fn import roles
    rows: dict[tuple, dict] = {}
    missing = []
    for r in (r for r in roles.ROLES if r.detail == "Kaleci"):
        for i in r.items:
            st = BY_KEY[i.stat]
            if i.stat not in ALL_POINTS:
                missing.append(st.name_tr)
                continue
            low, high = ALL_POINTS[i.stat]
            x = rows.setdefault((i.stat, i.inverse), dict(
                name=st.name_tr, unit=st.unit, per90=st.per90, inverse=i.inverse,
                zero=high if i.inverse else low, ref=low if i.inverse else high, roles=[]))
            x["roles"].append(f"{r.name} %{i.weight}")
    return dict(min_sweeper=MIN_SWEEPER, stats=list(rows.values()), missing=list(dict.fromkeys(missing)), weights=list(SEASON_WEIGHTS),
                other_team=OTHER_TEAM, min_minutes=round(MIN_NINETIES * 90),
                repeat=dict(zip(("same", "either", "chance"), REPEAT)))
