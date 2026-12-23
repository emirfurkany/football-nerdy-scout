"""1. ve 2. adım: Çek ve arşivle.

`fetch_jobs` tablosundaki bekleyen sayfaları sırayla çeker, her cevabı
`raw_responses` tablosuna olduğu gibi kaydeder. Günlük istek hakkı bitince durur;
ertesi gün kaldığı yerden devam eder.
"""
from datetime import datetime, time, timezone

from sqlalchemy import case, func, inspect, select, text

from fn import config, db
from fn.leagues import BY_CODE, LEAGUES
from fn.sources.api_football.client import ApiFootballClient, QuotaExhausted

SOURCE = "api_football"


def requests_used_today(s) -> int:
    """Bugün (UTC, API'nin sayacı UTC gece yarısı sıfırlanır) kaç istek harcadık."""
    start = datetime.combine(datetime.now(timezone.utc).date(), time.min, tzinfo=timezone.utc)
    return s.scalar(
        select(func.count()).select_from(db.RawResponse)
        .where(db.RawResponse.source == SOURCE, db.RawResponse.fetched_at >= start)
    ) or 0


MAX_PAGE = 3   # ücretsiz plan "page" parametresine en fazla 3 izin veriyor

# Çekilecek sezonlar, sırayla: bir sezonun bütün işleri (oyuncular, kadro tamamlama, çift kayıt,
# mevki kadroları) bitmeden sonrakine geçilmez. Ücretsiz plan 2022-2024'ü açıyor.
# 2024 bitince 2023; 2022 şimdilik yok.
SEASONS = (2024, 2023)

# Kadro tamamlama: kaynakta 3 sayfadan uzun kadrolarda (ör. Man City 4 sayfa) son sayfalar hiç gelmez.
# Bu takımlar için sezona yayılmış birkaç maçın kadrosu (ilk 11 + yedekler) çekilir; en az
# FILL_MIN_SQUADS maçta kadroda olup elimizde olmayan oyuncular tek tek (players?id=) çekilir.
# Bu işler sıranın en sonunda, takım sayfaları bittikten sonra çalışır.
# Not: işlerde "page" alanı maç kadrosu için maç numarasını, oyuncu için oyuncu numarasını tutar.
FILL_FIXTURES = 6
FILL_MIN_SQUADS = 2

# 7 mevki: ayrıntılı mevkisi bulunamayan oyuncusu çok olan liglerde (bkz. fn/positions.py) her takımın
# sezona yayılmış POSITION_FIXTURES maçının kadrosu çekilir. Bir kadro cevabı iki takımı da içerir.
# Sıradaki her şey bittikten sonra açılır, yani oyuncu verisini geciktirmez.
POSITION_FIXTURES = 4
POSITION_MIN_SHARE = 0.10     # 900+ dk oynayanların en az bu kadarının mevkisi bilinmiyorsa
LINEUP_KINDS = ("lineup", "pos_lineup")


def plan(season_year: int, league_codes: list[str] | None = None) -> int:
    """Seçilen liglerin takım listesi işlerini sıraya ekler.

    Ücretsiz plan bir sorguda en fazla 3 sayfa (60 oyuncu) verdiği için oyuncuları
    lig yerine takım takım çekeriz: önce ligin takım listesi, sonra her takımın oyuncuları.

    `season_year`: sezonun başladığı yıl (2024 = 2024/25). Takvim yılı ligleri
    (Güney Amerika, Norveç) için aynı yıl kullanılır (2024 = 2024 sezonu).
    Not: API-Football ücretsiz planı sadece 2022-2024 sezonlarını açıyor.
    """
    codes = league_codes or [lg.code for lg in LEAGUES]
    added = 0
    with db.session() as s:
        for code in codes:
            BY_CODE[code]  # bilinmeyen kod varsa burada hata verir
            exists = s.scalar(select(db.FetchJob).filter_by(
                source=SOURCE, kind="teams", league_code=code, season_year=season_year))
            if exists is None:
                s.add(db.FetchJob(source=SOURCE, kind="teams", league_code=code,
                                  season_year=season_year, team_source_id="", page=1))
                added += 1
        s.commit()
    return added


def _archive(s, endpoint: str, params: dict, body: dict) -> db.RawResponse:
    raw = db.RawResponse(source=SOURCE, endpoint=endpoint, params=params, body=body)
    s.add(raw)
    return raw


def _request_for(job: db.FetchJob) -> tuple[str, dict]:
    lg = BY_CODE[job.league_code]
    if job.kind == "teams":
        return "teams", {"league": lg.api_football_id, "season": job.season_year}
    if job.kind == "team_fixtures":
        return "fixtures", {"team": int(job.team_source_id), "league": lg.api_football_id,
                            "season": job.season_year, "status": "FT-AET-PEN"}
    if job.kind == "league_fixtures":
        return "fixtures", {"league": lg.api_football_id, "season": job.season_year, "status": "FT-AET-PEN"}
    if job.kind in LINEUP_KINDS:
        return "fixtures/lineups", {"fixture": job.page}
    if job.kind == "player_by_id":
        return "players", {"id": job.page, "league": lg.api_football_id, "season": job.season_year}
    if job.kind == "transfers":
        return "transfers", {"player": job.page}
    return "players", {"team": int(job.team_source_id), "league": lg.api_football_id,
                       "season": job.season_year, "page": job.page}


def _after_success(s, job: db.FetchJob, body: dict) -> str:
    """Başarılı cevaptan sonra yeni işleri sıraya ekler, log için kısa bir açıklama döndürür."""
    if job.kind == "teams":
        teams = body.get("response", [])
        for t in teams:
            s.add(db.FetchJob(source=SOURCE, kind="team_players", league_code=job.league_code,
                              season_year=job.season_year, team_source_id=str(t["team"]["id"]), page=1))
        return f"{len(teams)} takım sıraya eklendi"
    if job.kind == "team_fixtures":
        return _plan_lineups(s, job, body)
    if job.kind == "lineup":
        return _after_lineup(s, job)
    if job.kind == "league_fixtures":
        fixtures = pick_fixtures(body.get("response") or [])
        for fid in fixtures:
            _add_once(s, "pos_lineup", job.league_code, job.season_year, "", fid)
        return f"mevki için {len(fixtures)} maçın kadrosu sıraya eklendi"
    if job.kind == "pos_lineup":
        return f"mevki için maç {job.page} kadrosu alındı"
    if job.kind == "player_by_id":
        name = ((body.get("response") or [{}])[0].get("player") or {}).get("name", job.page)
        return f"kadro tamamlama: {name} eklendi"
    if job.kind == "transfers":
        name = ((body.get("response") or [{}])[0].get("player") or {}).get("name", job.page)
        return f"çift kayıt kontrolü: {name} transfer geçmişi alındı"
    total = (body.get("paging") or {}).get("total") or 1
    if job.page == 1:
        for page in range(2, min(total, MAX_PAGE) + 1):
            s.add(db.FetchJob(source=SOURCE, kind="team_players", league_code=job.league_code,
                              season_year=job.season_year, team_source_id=job.team_source_id, page=page))
        if total > MAX_PAGE:
            _add_once(s, "team_fixtures", job.league_code, job.season_year, job.team_source_id, 1)
    team = ((body.get("response") or [{}])[0].get("statistics") or [{}])[0].get("team", {}).get("name", job.team_source_id)
    return f"{team}: sayfa {job.page}/{total}, {body.get('results', 0)} oyuncu"


def _add_once(s, kind: str, league_code: str, season_year: int, team_source_id: str, page: int) -> bool:
    exists = s.scalar(select(db.FetchJob.id).filter_by(
        source=SOURCE, kind=kind, league_code=league_code, season_year=season_year,
        team_source_id=team_source_id, page=page))
    if exists is None:
        s.add(db.FetchJob(source=SOURCE, kind=kind, league_code=league_code, season_year=season_year,
                          team_source_id=team_source_id, page=page))
        s.flush()
        return True
    return False


def _raw_bodies(s, endpoint: str, match) -> list[dict]:
    """Arşivde, parametreleri `match` koşulunu sağlayan cevaplar."""
    out = []
    for rid, params in s.execute(select(db.RawResponse.id, db.RawResponse.params)
                                 .where(db.RawResponse.source == SOURCE, db.RawResponse.endpoint == endpoint)):
        if match(params or {}):
            out.append(s.scalar(select(db.RawResponse.body).where(db.RawResponse.id == rid)))
    return out


def _plan_lineups(s, job: db.FetchJob, body: dict) -> str:
    """Takımın oynanmış maçlarından sezona yayılmış FILL_FIXTURES tanesinin kadrosunu sıraya ekler."""
    games = sorted(body.get("response", []), key=lambda f: f["fixture"].get("timestamp") or 0)
    if not games:
        return "kadro tamamlama: maç bulunamadı"
    n = min(FILL_FIXTURES, len(games))
    picks = {games[round(i * (len(games) - 1) / max(n - 1, 1))]["fixture"]["id"] for i in range(n)}
    for fid in sorted(picks):
        _add_once(s, "lineup", job.league_code, job.season_year, job.team_source_id, int(fid))
    return f"kadro tamamlama: {len(picks)} maçın kadrosu sıraya eklendi"


def _after_lineup(s, job: db.FetchJob) -> str:
    """Takımın bütün maç kadroları geldiyse, eksik düzenli oyuncuları sıraya ekler."""
    jobs = s.scalars(select(db.FetchJob).filter_by(
        source=SOURCE, kind="lineup", league_code=job.league_code, season_year=job.season_year,
        team_source_id=job.team_source_id)).all()
    if any(j.status == "pending" and j.id != job.id for j in jobs):
        return f"kadro tamamlama: maç {job.page} kadrosu alındı"
    s.flush()
    team = int(job.team_source_id)
    fixture_ids = {j.page for j in jobs}
    counts: dict[int, int] = {}
    names: dict[int, str] = {}
    for b in _raw_bodies(s, "fixtures/lineups", lambda p: p.get("fixture") in fixture_ids):
        for side in b.get("response", []):
            if (side.get("team") or {}).get("id") != team:
                continue
            for entry in (side.get("startXI") or []) + (side.get("substitutes") or []):
                pl = entry.get("player") or {}
                if pl.get("id"):
                    counts[pl["id"]] = counts.get(pl["id"], 0) + 1
                    names[pl["id"]] = pl.get("name") or str(pl["id"])
    have = set()   # takım sayfalarında gelmiş oyuncular
    for b in _raw_bodies(s, "players", lambda p: p.get("team") == team and p.get("season") == job.season_year):
        have |= {(it.get("player") or {}).get("id") for it in b.get("response", [])}
    missing = [pid for pid, c in counts.items() if c >= FILL_MIN_SQUADS and pid not in have]
    added = sum(_add_once(s, "player_by_id", job.league_code, job.season_year, job.team_source_id, pid)
                for pid in missing)
    shown = ", ".join(names[p] for p in missing[:6]) + (" ..." if len(missing) > 6 else "")
    return f"kadro tamamlama: {added} eksik oyuncu sıraya eklendi ({shown})" if added else "kadro tamamlama: eksik düzenli oyuncu yok"


def pick_fixtures(games: list[dict]) -> list[int]:
    """Her takım sezonun her çeyreğinde en az bir kez geçecek şekilde az sayıda maç seçer."""
    games = sorted(games, key=lambda f: f["fixture"].get("timestamp") or 0)
    picks: list[int] = []
    for q in range(POSITION_FIXTURES):
        part = games[len(games) * q // POSITION_FIXTURES: len(games) * (q + 1) // POSITION_FIXTURES]
        seen: set[int] = set()
        for need in (2, 1):          # önce iki takımı da yeni olan maçlar
            for g in part:
                teams = {g["teams"]["home"]["id"], g["teams"]["away"]["id"]}
                if len(teams - seen) >= need:
                    seen |= teams
                    picks.append(int(g["fixture"]["id"]))
    return picks


def plan_position_lineups(s) -> int:
    """Mevkisi bilinmeyen oyuncusu çok olan lig-sezonlar için maç listesi işi açar."""
    if "position_source" not in {c["name"] for c in _search_columns(s)}:
        return 0
    rows = s.execute(text(
        "SELECT league_code, season_year, COUNT(*) AS n, "
        "SUM(CASE WHEN position_source = 'group' THEN 1 ELSE 0 END) AS unknown "
        "FROM player_search WHERE minutes >= 900 AND position <> 'Kaleci' GROUP BY league_code, season_year")).all()
    added = sum(_add_once(s, "league_fixtures", r.league_code, r.season_year, "", 1)
                for r in rows if r.unknown >= POSITION_MIN_SHARE * r.n)
    s.commit()
    return added


def _search_columns(s) -> list[dict]:
    insp = inspect(s.connection())
    return insp.get_columns("player_search") if insp.has_table("player_search") else []


def plan_transfer_checks(s) -> int:
    """Kaynağın iki takıma kopyaladığı oyuncular için transfer geçmişi işi açar (oyuncu başına bir kez).

    Hangi takımın asıl olduğu bu geçmişten bulunur (bkz. fn/transfers.py). En son çekilir."""
    from collections import defaultdict
    from fn.pipeline.derive import _same_stats
    stats: dict[int, dict[str, float]] = defaultdict(dict)
    for ps_id, key, value in s.execute(select(db.PlayerStat.player_season_id, db.PlayerStat.stat_key,
                                              db.PlayerStat.value)):
        stats[ps_id][key] = value
    groups: dict[tuple[int, int], list[int]] = defaultdict(list)
    for ps_id, pid, sid in s.execute(select(db.PlayerSeason.id, db.PlayerSeason.player_id,
                                            db.PlayerSeason.season_id)):
        groups[(pid, sid)].append(ps_id)
    seasons = {sid: (code, year) for sid, code, year in s.execute(
        select(db.Season.id, db.League.code, db.Season.year).join(db.League))}
    source = {int(pid): sid for pid, sid in s.execute(
        select(db.ExternalId.internal_id, db.ExternalId.source_id)
        .where(db.ExternalId.entity == "player", db.ExternalId.source == SOURCE))}
    asked = {p for (p,) in s.execute(select(db.FetchJob.page).filter_by(source=SOURCE, kind="transfers"))}
    added = 0
    for (pid, sid), ids in groups.items():
        if len(ids) < 2 or pid not in source or int(source[pid]) in asked:
            continue
        if any(_same_stats(stats[a], stats[b]) for i, a in enumerate(ids) for b in ids[i + 1:]):
            code, year = seasons[sid]
            s.add(db.FetchJob(source=SOURCE, kind="transfers", league_code=code, season_year=year,
                              team_source_id="", page=int(source[pid])))
            asked.add(int(source[pid]))
            added += 1
    s.commit()
    return added


def backfill_fill_jobs(s) -> int:
    """Bu özellik gelmeden önce 1. sayfası çekilmiş uzun kadrolu takımlar için kadro tamamlama işi açar."""
    if s.scalar(select(db.FetchJob.id).filter_by(source=SOURCE, kind="team_fixtures").limit(1)):
        return 0
    added = 0
    for job in s.scalars(select(db.FetchJob).filter_by(source=SOURCE, kind="team_players", page=1, status="done")):
        team, lg = int(job.team_source_id), BY_CODE[job.league_code]
        for b in _raw_bodies(s, "players", lambda p: p.get("team") == team and p.get("season") == job.season_year
                             and p.get("league") == lg.api_football_id and p.get("page") == 1)[-1:]:
            if ((b.get("paging") or {}).get("total") or 1) > MAX_PAGE:
                added += _add_once(s, "team_fixtures", job.league_code, job.season_year, job.team_source_id, 1)
    s.commit()
    return added


def plan_seasons(log=print) -> int:
    """SEASONS'daki her sezonun 28 ligini sıraya koyar (zaten varsa bir şey yapmaz)."""
    total = 0
    for year in SEASONS:
        if (n := plan(year)):
            log(f"{year} sezonu: {n} lig sıraya eklendi (önceki sezon bitince başlar).")
            total += n
    return total


def run(max_requests: int | None = None, log=print) -> int:
    """Bekleyen işleri çeker. Kaç istek harcandığını döndürür."""
    client = ApiFootballClient(config.api_football_key())
    budget = config.daily_request_budget()
    spent = 0
    # Önce takım listeleri (yeni işleri onlar doğurur), sonra takımların oyuncuları,
    # sonra kadro tamamlama (maç listesi -> maç kadroları -> eksik oyuncular), en son mevki kadroları
    kind_order = case((db.FetchJob.kind == "teams", 0), (db.FetchJob.kind == "team_players", 1),
                      (db.FetchJob.kind == "team_fixtures", 2), (db.FetchJob.kind == "lineup", 3),
                      (db.FetchJob.kind == "player_by_id", 4), (db.FetchJob.kind == "transfers", 6),
                      else_=5)
    with db.session() as s:
        n = backfill_fill_jobs(s)
        if n:
            log(f"Kadro tamamlama: 3 sayfadan uzun {n} takım için iş açıldı.")
        n = plan_transfer_checks(s)
        if n:
            log(f"Çift kayıt kontrolü: {n} oyuncunun transfer geçmişi sıraya eklendi.")
        left = budget - requests_used_today(s)
        if max_requests is not None:
            left = min(left, max_requests)
        if left <= 0:
            log("Bugünkü istek hakkı dolmuş. Yarın devam edilecek.")
            return 0

        tried: set[int] = set()   # bu çalışmada denenen işler (hatalılar tekrar denenmesin)
        planned_positions = False
        # Sıra: SEASONS'daki sıraya göre sezon, sonra iş türü. Listede olmayan sezon en sona.
        season_order = case(*((db.FetchJob.season_year == y, i) for i, y in enumerate(SEASONS)),
                            else_=len(SEASONS))
        newest = s.scalar(select(db.FetchJob.season_year).where(
            db.FetchJob.source == SOURCE, db.FetchJob.status == "pending")
            .order_by(season_order).limit(1))
        while spent < left:
            q = select(db.FetchJob).where(
                db.FetchJob.source == SOURCE, db.FetchJob.status == "pending")
            if tried:
                q = q.where(db.FetchJob.id.not_in(tried))
            job = s.scalars(q.order_by(season_order, kind_order, db.FetchJob.id).limit(1)).first()
            # Mevki kadroları bir sezonun oyuncuları bitince açılır: sıra bir sonraki (daha eski)
            # sezona geçmeden önce bir kez bakılır, sıra tamamen boşalınca da.
            if (job is None or job.season_year != newest) and not planned_positions:
                planned_positions = True
                if (n := plan_position_lineups(s)):
                    log(f"7 mevki: {n} lig için maç kadroları sıraya eklendi.")
                    continue
            if job is None:
                log("Sırada bekleyen iş kalmadı.")
                break
            tried.add(job.id)
            lg = BY_CODE[job.league_code]
            endpoint, params = _request_for(job)
            job.attempts += 1
            try:
                body = client.get(endpoint, **params)
            except QuotaExhausted as e:
                log(f"Günlük istek sınırına gelindi: {e}")
                s.commit()
                break
            except Exception as e:  # plan kısıtı, ağ hatası vb.
                job.last_error = str(e)[:300]
                # Hatalı cevap da günlük haktan düşer: sayaç doğru kalsın diye arşive not düş
                _archive(s, endpoint, params, {"error": str(e)[:300]}).processed = True
                if job.attempts >= 3 or "plan" in str(e).lower():
                    job.status = "failed"   # plan izin vermiyorsa tekrar denemenin anlamı yok
                spent += 1
                s.commit()
                log(f"Hata ({lg.name} {job.season_year} {endpoint} {params}): {e}")
                continue

            spent += 1
            _archive(s, endpoint, params, body)
            job.status = "done"
            job.last_error = None
            note = _after_success(s, job, body)
            s.commit()
            log(f"{lg.country} / {lg.name} {job.season_year}: {note}. API'de kalan hak: {client.remaining_today}")
    return spent


def verify_leagues(log=print) -> list[str]:
    """Tek istekle tüm ligleri çeker, bizim listedeki id'lerin doğru lige denk geldiğini gösterir."""
    client = ApiFootballClient(config.api_football_key())
    body = client.get("leagues")
    with db.session() as s:
        _archive(s, "leagues", {}, body)
        s.commit()
    by_id = {item["league"]["id"]: item for item in body.get("response", [])}
    problems = []
    for lg in LEAGUES:
        item = by_id.get(lg.api_football_id)
        if item is None:
            problems.append(f"{lg.code}: id {lg.api_football_id} bulunamadı")
            continue
        name, country = item["league"]["name"], item["country"]["name"]
        seasons = [x["year"] for x in item.get("seasons", [])]
        log(f"{lg.code:5} {lg.name:22} -> API: {name} ({country}), sezonlar: {seasons[-3:]}")
    for p in problems:
        log("SORUN: " + p)
    return problems
