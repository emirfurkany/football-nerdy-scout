"""Yüzdelik dilim ve sıralama.

Gösterim "en iyi %X" ve "N oyuncu içinde K." biçimindedir:
  rank  havuzda kendisinden daha iyi olan oyuncu sayısı + 1. Aynı değerdeki oyuncular
        eşitliğin ortasındaki sırayı paylaşır: 12 kişilik havuzda 11 kişi 0 (biri 1) ise 0 olanlar
        2. değil 7. olur. Böylece çoğunluğun 0 olduğu statlarda 0 değeri "en iyi %17" görünmez.
  pool  havuzdaki oyuncu sayısı
  top   rank / pool × 100  ("en iyi %1" = havuzun en iyi yüzde birinde)
  tie   havuzun yüzde kaçı bu oyuncuyla aynı değerde (ekranda TIE_WARN_PCT ve üstü uyarı olur:
        "havuzun %80'i 0")

Havuz: aynı lig + sezon + mevkide (7 mevki, fn/positions.py) en az MIN_MINUTES oynayan oyuncular.
Ayrıntılı mevkisi bilinmeyen oyuncu grubunun tamamıyla (ör. bütün defanslar) kıyaslanır. Bu süreyi
doldurmayan oyuncular havuzu bozmaz ama yine de havuza göre sıralanır; yanlarında süre
sınıfı (0-300, 300-600, 600-900 dk) uyarısı görünür.
"""
from bisect import bisect_left, bisect_right

MIN_MINUTES = 900
TIE_WARN_PCT = 50   # havuzun en az yarısı aynı değerdeyse yüzdelik "çoğunluk 0 değerinde" uyarısıyla gösterilir
MINUTE_BANDS = [(0, 300, "0-300"), (300, 600, "300-600"), (600, MIN_MINUTES, "600-900")]


def minutes_band(minutes: float | None) -> str | None:
    """Havuz eşiğinin altındaki oyuncular için süre sınıfı; eşiği geçenler için None."""
    m = minutes or 0
    if m >= MIN_MINUTES:
        return None
    for low, high, label in MINUTE_BANDS:
        if low <= m < high:
            return label
    return MINUTE_BANDS[-1][2]


def rank_against_pool(values: list[float | None], pool: list[float],
                      higher_is_better: bool) -> list[tuple[float, int, int, int] | None]:
    """Her değer için (top, rank, pool, tie) döndürür. Değer boşsa ya da havuz boşsa None."""
    n = len(pool)
    if n == 0:
        return [None for _ in values]
    ordered = sorted(pool)
    out = []
    for v in values:
        if v is None:
            out.append(None)
            continue
        lo, hi = bisect_left(ordered, v), bisect_right(ordered, v)
        ties = hi - lo
        better = n - hi if higher_is_better else lo
        rank = min(n, better + max(1, (ties + 1) // 2))   # havuz dışındaki (az süreli) oyuncu hepsinden kötüyse sonuncu
        top = round(min(100.0, 100 * rank / n), 1)
        out.append((top, rank, n, round(100 * ties / n)))
    return out


def cross_league(conn, stat_key: str, league_codes: list[str], season_year: int,
                 position: str) -> dict[int, tuple[float, int, int, int]]:
    """Seçilen liglerin ortak havuzunda yüzdelik ve sıralama (filtre ekranında anlık hesap).

    `player_search` tablosundaki satır numarası -> (top, rank, pool, tie) döndürür.
    Lig gücü şimdilik hesaba katılmaz (ileride lig katsayısı eklenecek).
    """
    from sqlalchemy import bindparam, text

    from fn.positions import pool_key
    from fn.stats_catalog import BY_KEY
    st = BY_KEY[stat_key]
    col = st.rank_column
    if col is None:
        raise ValueError(f"{stat_key} için sıralama hesaplanmıyor")
    q = text(f'SELECT row_id, minutes, "{col}" AS v FROM player_search '
             "WHERE league_code IN :leagues AND season_year = :season AND position IN :pos "
             f'AND "{col}" IS NOT NULL').bindparams(bindparam("leagues", expanding=True),
                                                         bindparam("pos", expanding=True))
    rows = conn.execute(q, {"leagues": list(league_codes), "season": season_year, "pos": pool_key(position)}).all()
    pool = [r.v for r in rows if (r.minutes or 0) >= MIN_MINUTES]
    ranked = rank_against_pool([r.v for r in rows], pool, st.higher_is_better)
    return {r.row_id: res for r, res in zip(rows, ranked) if res is not None}
