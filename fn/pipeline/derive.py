"""5. adım: Hesapla.

Her oyuncu + lig + sezon için tek satırlık `player_search` tablosunu yeniden üretir.
Filtre ekranı bu tabloyu okur. Katalogdaki her istatistik için sütunlar:
  <kod>        sezon değeri (toplam ya da oran)
  <kod>_p90    90 dakika başına (katalogda per90 olanlar)
  <kod>_top    "en iyi %X" (küçük olan iyi)          } sadece 90 dk değerleri ve
  <kod>_rank   havuzdaki sırası (1 = en iyi)          } oranlar için
  <kod>_pool   havuzdaki oyuncu sayısı                }
  <kod>_tie    havuzun yüzde kaçı aynı değerde         }
Havuz kuralları için bkz. fn/ranking.py.

Kurallar:
- Mevki 7 mevkiden biridir (bkz. fn/positions.py); `position_source` nereden bulunduğunu yazar.
- Aynı ligde sezon içinde takım değiştiren oyuncunun satırları toplanır (tek oyuncu sayılır).
  Kaynak aynı istatistikleri iki takım satırında tekrar verirse en çok dakikalı satır alınır,
  diğeri sayılmaz ve `data_note` sütununa not düşülür.
- Oyuncu oynadıysa kaynağın boş bıraktığı güvenilir sayım istatistikleri 0 sayılır
  (o ligde bu istatistik hiç gelmiyorsa boş kalır).
- Verisi hatalı (broken) ya da henüz gelmeyen istatistiklerin hücreleri boş kalır.
"""
import json
from collections import defaultdict

from sqlalchemy import Column, Float, Integer, MetaData, String, Table, Text, select

from fn import db, overall, positions, transfers
from fn.leagues import BY_CODE
from fn.ranking import MIN_MINUTES, minutes_band, rank_against_pool
from fn.stats_catalog import STATS
from fn.textnorm import fold

# Eski adı kullanan yerler için
MIN_MINUTES_FOR_PCT = MIN_MINUTES

_WEIGHTED_UNITS = ("rating", "pct")   # sezon içinde dakikaya göre ağırlıklı ortalaması alınır


def _stat_columns() -> list[str]:
    cols = []
    for st in STATS:
        cols.append(st.key)
        if st.per90:
            cols.append(f"{st.key}_p90")
        if st.ranked:
            cols += [f"{st.key}_top", f"{st.key}_rank", f"{st.key}_pool", f"{st.key}_tie"]
    return cols


def _search_table(md: MetaData) -> Table:
    base = [
        Column("row_id", Integer, primary_key=True),
        Column("player_id", Integer, index=True),
        Column("player_name", String(120)),
        Column("name_key", String(400), index=True),  # aksansız, küçük harf: ad + ad soyad (arama için)
        Column("birth_date", String(10)),
        Column("age", Integer),
        Column("nationality", String(60)),
        Column("height_cm", Integer),
        Column("weight_kg", Integer),
        Column("preferred_foot", String(10)),   # mevki veri setinden (fn/positions.py)
        Column("team_name", String(250)),
        Column("team_count", Integer),
        Column("league_code", String(8), index=True),
        Column("league_name", String(100)),
        Column("country", String(60)),
        Column("tier", Integer),
        Column("season_year", Integer, index=True),
        Column("season_label", String(10)),
        Column("position", String(20), index=True),
        Column("position_source", String(10)),  # season / lineup / profile / group (bkz. fn/positions.py)
        Column("position_detail", String(200)),  # döküm: "Bek 21, Kanat 6" (ilk 11 maçları)
        Column("minutes_band", String(10)),     # boş = havuz eşiğini geçti
        Column("team_matches", Integer),
        Column("data_note", String(250)),       # veri uyarısı (ör. kaynaktaki çift kayıt)
        # Overall puan (bkz. fn/overall.py)
        Column("overall", Float, index=True),          # son puan (iki sezon birleşik)
        Column("overall_season", Float),               # sadece bu sezon
        Column("overall_prev", Float),                 # önceki sezon (varsa)
        Column("overall_prev_label", String(40)),      # önceki sezon: "2023/24 · Süper Lig"
        Column("overall_model", String(10)),           # basic / full
        Column("overall_base", Float),                 # mevki puanı
        Column("overall_bonus", Integer),              # güçlü yan bonusu
        Column("overall_conf", Float),                 # süre güveni
        Column("overall_mult", Float),                 # lig çarpanı
        Column("overall_detail", Text),                # stat dökümü (JSON)
    ]
    types = {"_rank": Integer, "_pool": Integer, "_tie": Integer}
    stat_cols = [Column(c, types.get(c[c.rfind("_"):], Float)) for c in _stat_columns()]
    return Table("player_search", md, *base, *stat_cols)


# Kaynak bazen oyuncunun istatistiklerini iki takım satırına kopyalıyor; kopyada maç, dakika,
# hatta gol ve kart sayısı farklı olabiliyor. Hacim istatistikleri birebir aynıysa satır tekrardır:
# iki ayrı takımda bu sayıların hepsinin tesadüfen aynı çıkması pratikte imkânsız.
_FINGERPRINT = ("passes", "duels", "duels_won", "tackles", "interceptions", "shots",
                "key_passes", "dribbles_attempted", "fouls_drawn", "fouls_committed")


def _same_stats(a: dict[str, float], b: dict[str, float]) -> bool:
    common = [k for k in _FINGERPRINT if a.get(k) is not None and b.get(k) is not None]
    return (len(common) >= 4 and all(a[k] == b[k] for k in common)
            and sum(a[k] for k in common) >= 20)


def _aggregate(lines: list[dict[str, float]]) -> dict[str, float]:
    """Bir oyuncunun aynı lig-sezondaki takım satırlarını birleştirir."""
    unique = lines
    if len(unique) == 1:
        return dict(unique[0])
    out: dict[str, float] = {}
    for st in STATS:
        vals = [(r.get(st.key), r.get("minutes") or 0) for r in unique if r.get(st.key) is not None]
        if not vals:
            continue
        if st.unit in _WEIGHTED_UNITS:
            w = sum(m for _, m in vals)
            out[st.key] = (sum(v * m for v, m in vals) / w) if w else vals[0][0]
        else:
            out[st.key] = sum(v for v, _ in vals)
    return out


def _lineups(s) -> dict[tuple[int, int], dict]:
    """Arşivdeki API-Football maç kadroları: (lig no, sezon) -> oyuncu -> {mevki: maç}.

    Kadro cevabında lig yazmaz; hangi lig-sezonun maçı olduğu iş sırasından bulunur."""
    from fn.pipeline.fetch import LINEUP_KINDS
    where = {j.page: (j.league_code, j.season_year) for j in s.execute(
        select(db.FetchJob.page, db.FetchJob.league_code, db.FetchJob.season_year)
        .where(db.FetchJob.kind.in_(LINEUP_KINDS)))}
    if not where:
        return {}
    bodies: dict[tuple, dict[int, dict]] = defaultdict(dict)
    for params, body in s.execute(select(db.RawResponse.params, db.RawResponse.body)
                                  .where(db.RawResponse.endpoint == "fixtures/lineups")):
        fid = params.get("fixture")
        if fid in where:
            bodies[where[fid]][fid] = body   # aynı maç iki kez çekildiyse bir kez say
    return {k: positions.lineup_counts(v.values()) for k, v in bodies.items()}


def _load_rows() -> list[dict]:
    with db.session() as s:
        lineups = _lineups(s)
        source_ids: dict[int, list[str]] = defaultdict(list)
        for pid, sid in s.execute(select(db.ExternalId.internal_id, db.ExternalId.source_id)
                                  .where(db.ExternalId.entity == "player", db.ExternalId.source == "api_football")):
            source_ids[pid].append(sid)
        team_source = {tid: sid for tid, sid in s.execute(
            select(db.ExternalId.internal_id, db.ExternalId.source_id)
            .where(db.ExternalId.entity == "team", db.ExternalId.source == "api_football"))}
        transfer_bodies = {str(params.get("player")): body for params, body in s.execute(
            select(db.RawResponse.params, db.RawResponse.body)
            .where(db.RawResponse.endpoint == "transfers").order_by(db.RawResponse.id))}
        known: dict[int, positions.Known | None] = {}
        stats_by_ps: dict[int, dict[str, float]] = defaultdict(dict)
        for ps_id, key, value in s.execute(
            select(db.PlayerStat.player_season_id, db.PlayerStat.stat_key, db.PlayerStat.value)
        ):
            stats_by_ps[ps_id][key] = value

        q = (
            select(db.PlayerSeason, db.Player, db.Team, db.Season, db.League)
            .join(db.Player, db.PlayerSeason.player_id == db.Player.id)
            .join(db.Team, db.PlayerSeason.team_id == db.Team.id)
            .join(db.Season, db.PlayerSeason.season_id == db.Season.id)
            .join(db.League, db.Season.league_id == db.League.id)
            .order_by(db.PlayerSeason.id)
        )
        team_matches: dict[tuple[int, int], float] = defaultdict(float)
        groups: dict[tuple[int, int], list] = defaultdict(list)
        for ps, player, team, season, league in s.execute(q):
            raw = stats_by_ps.get(ps.id, {})
            key = (team.id, season.id)
            team_matches[key] = max(team_matches[key], raw.get("appearances") or 0)
            groups[(player.id, season.id)].append((ps, player, team, season, league, raw))

        # Eski sezonlar (ör. 2023) lig lig, oyuncu sayfaları tamamlanınca siteye girer. Yarım bir lig
        # yüzdelikleri bozar ve iki sezonluk overall / kariyer etiketlerine yanlış karışır.
        # En yeni sezon (fetch.SEASONS[0]) eskisi gibi yüklendikçe görünür.
        from fn.pipeline.fetch import SEASONS
        loading = set(s.execute(
            select(db.FetchJob.league_code, db.FetchJob.season_year).distinct()
            .where(db.FetchJob.status == "pending", db.FetchJob.kind.in_(("teams", "team_players")),
                   db.FetchJob.season_year != SEASONS[0])).all())
        rows = []
        for members in groups.values():
            if (members[0][4].code, members[0][3].year) in loading:
                continue
            # Kopya satırlardan hangisinin kalacağı: transfer geçmişine göre oyuncunun o sezonki
            # kulübü (bkz. fn/transfers.py); geçmiş henüz yoksa en çok dakikalı satır.
            p0, s0 = members[0][1], members[0][3]
            club = next((transfers.club_on(transfer_bodies[i], transfers.reference_date(
                s0.year, BY_CODE[members[0][4].code].calendar_year))
                for i in source_ids[p0.id] if i in transfer_bodies), None) if len(members) > 1 else None
            members.sort(key=lambda m: (team_source.get(m[2].id) != club, -(m[5].get("minutes") or 0)))
            ps, player, _, season, league, _ = members[0]
            # Kaynağın tekrarladığı satırı at (bkz. _same_stats); yukarıdaki sıradaki ilk satır kalır
            unique: list = []
            duplicate_of: list[str] = []
            for m in members:
                twin = next((u for u in unique if _same_stats(m[5], u[5])), None)
                if twin is None:
                    unique.append(m)
                else:
                    duplicate_of.append(m[2].name)
            played = [m for m in unique if (m[5].get("minutes") or 0) > 0] or unique[:1]
            teams = list(dict.fromkeys(m[2].name for m in played))
            raw = _aggregate([m[5] for m in unique])
            group = next((m[0].position for m in members if m[0].position), None)
            if player.id not in known:
                known[player.id] = positions.match(
                    player.name, player.first_name, player.last_name,
                    player.birth_date.isoformat() if player.birth_date else None, group)
            counts = lineups.get((league.code, season.year), {})
            mine = next((counts[i] for i in source_ids[player.id] if i in counts), None)
            pos, pos_source, pos_detail = positions.resolve(
                known[player.id], mine, group, season.year, BY_CODE[league.code].calendar_year)
            # Aynı ligde takım değiştiren de sezonda en çok bir takımın maçı kadar oynayabilir: toplanmaz
            matches = max(team_matches[(m[2].id, season.id)] for m in played)
            rows.append({
                "player_id": player.id, "player_name": player.name,
                "name_key": fold(" ".join(filter(None, [player.name, player.first_name, player.last_name]))),
                "birth_date": player.birth_date.isoformat() if player.birth_date else None,
                "age": max((m[0].age for m in members if m[0].age is not None), default=None),
                "nationality": player.nationality, "height_cm": player.height_cm,
                "weight_kg": player.weight_kg, "preferred_foot": known[player.id].foot if known[player.id] else None,
                "team_name": " / ".join(teams), "team_count": len(teams),
                "league_code": league.code, "league_name": league.name,
                "country": league.country, "tier": league.tier, "season_year": season.year,
                "season_label": season.label, "position": pos,
                "position_source": pos_source, "position_detail": pos_detail,
                "team_matches": int(matches) or None,
                "data_note": (f"Kaynakta çift kayıt: {', '.join(duplicate_of)} satırı "
                              f"{unique[0][2].name} ile aynı, sayılmadı"
                              + ("" if club else " (takım transfer geçmişiyle henüz doğrulanmadı)"))
                             if duplicate_of else None,
                "_raw": raw,
            })
    return rows


def _fill_values(rows: list[dict]) -> None:
    # Bir istatistik bir lig-sezonda hiç gelmiyorsa (kaynak o ligde vermiyor) 0 ile doldurulmaz.
    present: dict[tuple[str, int], set[str]] = defaultdict(set)
    for r in rows:
        present[(r["league_code"], r["season_year"])].update(r["_raw"].keys())

    for r in rows:
        raw = r.pop("_raw")
        minutes = raw.get("minutes") or 0
        r["minutes_band"] = minutes_band(minutes)
        have = present[(r["league_code"], r["season_year"])]
        vals: dict[str, float | None] = {}
        for st in STATS:
            if st.positions and r["position"] not in st.positions:
                v = None
            elif st.broken:
                v = None
            elif st.formula is not None:
                v = st.formula.evaluate(vals)
            elif st.key == "minutes_share":
                tm = r["team_matches"]
                v = min(100.0, 100 * minutes / (tm * 90)) if tm else None
            else:
                v = raw.get(st.key)
                if v is None and st.zero_fill and minutes > 0 and st.key in have:
                    v = 0.0
            vals[st.key] = v
            r[st.key] = round(v, 3) if v is not None else None
            if st.per90:
                r[f"{st.key}_p90"] = round(v * 90 / minutes, 3) if v is not None and minutes > 0 else None


def _position_groups(rows: list[dict]):
    """Lig + sezon + mevki başına (mevki, oyuncular, kıyas havuzu)."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["league_code"], r["season_year"], r["position"])].append(r)
    for (league, season, pos), members in groups.items():
        pool = [r for p in positions.pool_key(pos) for r in groups.get((league, season, p), [])
                if r["minutes_band"] is None]
        yield pos, members, pool


def _fill_ranks(rows: list[dict]) -> None:
    for _, members, qualified in _position_groups(rows):
        for st in STATS:
            col = st.rank_column
            if col is None:
                continue
            pool = [r[col] for r in qualified if r.get(col) is not None]
            results = rank_against_pool([r.get(col) for r in members], pool, st.higher_is_better)
            for r, res in zip(members, results):
                top, rank, n, tie = res if res else (None, None, None, None)
                r[f"{st.key}_top"], r[f"{st.key}_rank"], r[f"{st.key}_pool"] = top, rank, n
                r[f"{st.key}_tie"] = tie


def _fill_overall(rows: list[dict]) -> None:
    for pos, members, qualified in _position_groups(rows):
        model = overall.choose_model(pos, qualified)
        for r in members:
            r["_ov"] = overall.season_score(r, model)

    # Önceki sezon: aynı oyuncunun bir önceki yıldaki en çok dakikalı satırı (lig fark etmez)
    by_player: dict[tuple[int, int], dict] = {}
    for r in rows:
        k = (r["player_id"], r["season_year"])
        if r["_ov"] and (k not in by_player or (r.get("minutes") or 0) > (by_player[k].get("minutes") or 0)):
            by_player[k] = r
    for r in rows:
        cur = r.get("_ov")
        if not cur:
            continue
        prev_row = by_player.get((r["player_id"], r["season_year"] - 1))
        prev = prev_row["_ov"] if prev_row else None
        r.update(
            overall=overall.blend(cur, prev), overall_season=cur["score"],
            overall_prev=prev["score"] if prev else None,
            overall_prev_label=f"{prev_row['season_label']} · {prev_row['league_name']}" if prev else None,
            overall_model=cur["model"], overall_base=cur["base"], overall_bonus=cur["bonus"],
            overall_conf=cur["conf"], overall_mult=cur["mult"],
            overall_detail=json.dumps(cur["parts"], ensure_ascii=False),
        )
    for r in rows:
        r.pop("_ov", None)


def build_rows() -> list[dict]:
    rows = _load_rows()
    _fill_values(rows)
    _fill_ranks(rows)
    _fill_overall(rows)
    for i, r in enumerate(rows, start=1):
        r["row_id"] = i
    return rows


_BATCH = 500


def run(log=print) -> int:
    """Tabloyu yeniden üretir. Yenisi `player_search_new` adıyla doldurulur, en son tek işlemde eskisinin
    yerine geçer; site bu sırada eski tabloyu göstermeye devam eder."""
    rows = build_rows()
    engine = db.engine()
    table = _search_table(MetaData())
    names = table.columns.keys()
    new = Table("player_search_new", MetaData(), *(Column(c.name, c.type, primary_key=c.primary_key)
                                                   for c in table.columns))
    new.drop(engine, checkfirst=True)      # yarıda kalmış bir turdan kalmış olabilir
    new.create(engine)
    for i in range(0, len(rows), _BATCH):  # küçük parçalar: veritabanı uzun süre kilitli kalmaz
        with engine.begin() as conn:
            conn.execute(new.insert(), [{c: r.get(c) for c in names} for r in rows[i:i + _BATCH]])
    with engine.begin() as conn:
        if engine.dialect.name == "sqlite":
            conn.exec_driver_sql("BEGIN IMMEDIATE")   # SQLite'ta tablo değişiklikleri kendiliğinden işleme girmez
        table.drop(conn, checkfirst=True)
        conn.exec_driver_sql("ALTER TABLE player_search_new RENAME TO player_search")
        for index in table.indexes:
            index.create(conn)
    log(f"Arama tablosu hazır: {len(rows)} oyuncu satırı, {len(names)} sütun.")
    return len(rows)
