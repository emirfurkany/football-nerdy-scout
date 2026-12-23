"""3. ve 4. adım: Çevir ve yükle.

Arşivdeki işlenmemiş ham cevapları çevirmenden geçirir ve tablolara yazar.
Aynı oyuncu tekrar gelirse yeni kayıt açmaz, mevcut kaydı günceller.
"""
from sqlalchemy import select

from fn import db
from fn.leagues import LEAGUES
from fn.sources.api_football import mapping

SOURCE = mapping.SOURCE
_LEAGUE_BY_SOURCE_ID = {lg.api_football_id: lg for lg in LEAGUES}


def _internal_id(s, entity: str, source_id: str) -> int | None:
    return s.scalar(select(db.ExternalId.internal_id).filter_by(
        entity=entity, source=SOURCE, source_id=source_id))


def _link(s, entity: str, source_id: str, internal_id: int) -> None:
    s.add(db.ExternalId(entity=entity, source=SOURCE, source_id=source_id, internal_id=internal_id))


def _season(s, league_code: str, year: int, calendar_year: bool) -> db.Season:
    league = s.scalar(select(db.League).filter_by(code=league_code))
    season = s.scalar(select(db.Season).filter_by(league_id=league.id, year=year))
    if season is None:
        label = str(year) if calendar_year else f"{year}/{str(year + 1)[-2:]}"
        season = db.Season(league_id=league.id, year=year, label=label)
        s.add(season)
        s.flush()
    return season


def _upsert_team(s, line: mapping.SeasonLine) -> db.Team:
    tid = _internal_id(s, "team", line.team_source_id)
    team = s.get(db.Team, tid) if tid else None
    if team is None:
        team = db.Team(name=line.team_name, logo_url=line.team_logo)
        s.add(team)
        s.flush()
        _link(s, "team", line.team_source_id, team.id)
    else:
        team.name, team.logo_url = line.team_name, line.team_logo
    return team


def _upsert_player(s, rec: mapping.PlayerRecord) -> db.Player:
    pid = _internal_id(s, "player", rec.source_id)
    player = s.get(db.Player, pid) if pid else None
    if player is None:
        player = db.Player(name=rec.name)
        s.add(player)
        s.flush()
        _link(s, "player", rec.source_id, player.id)
    for attr in ("name", "first_name", "last_name", "birth_date", "nationality",
                 "height_cm", "weight_kg", "photo_url"):
        value = getattr(rec, attr)
        if value is not None:
            setattr(player, attr, value)
    return player


def load_players_response(s, params: dict, body: dict) -> int:
    lg = _LEAGUE_BY_SOURCE_ID[int(params["league"])]
    season = _season(s, lg.code, int(params["season"]), lg.calendar_year)
    count = 0
    for item in body.get("response", []):
        rec, lines = mapping.parse_player(item, lg.api_football_id)
        if not lines:
            continue
        player = _upsert_player(s, rec)
        for line in lines:
            team = _upsert_team(s, line)
            ps = s.scalar(select(db.PlayerSeason).filter_by(
                player_id=player.id, season_id=season.id, team_id=team.id))
            if ps is None:
                ps = db.PlayerSeason(player_id=player.id, season_id=season.id, team_id=team.id)
                s.add(ps)
                s.flush()
            ps.position, ps.age = line.position, rec.age
            existing = {st.stat_key: st for st in s.scalars(
                select(db.PlayerStat).filter_by(player_season_id=ps.id, source=SOURCE))}
            for key, value in line.stats.items():
                if key in existing:
                    existing[key].value = value
                else:
                    s.add(db.PlayerStat(player_season_id=ps.id, stat_key=key, value=value, source=SOURCE))
        count += 1
    return count


def run(reprocess: bool = False, log=print) -> int:
    """İşlenmemiş ham cevapları yükler. `reprocess=True` ise tüm arşivi baştan işler."""
    total = 0
    with db.session() as s:
        q = select(db.RawResponse).filter_by(source=SOURCE, endpoint="players")
        if not reprocess:
            q = q.filter_by(processed=False)
        for raw in s.scalars(q.order_by(db.RawResponse.id)).all():
            total += load_players_response(s, raw.params, raw.body)
            raw.processed = True
            s.commit()
    log(f"{total} oyuncu kaydı işlendi.")
    return total
