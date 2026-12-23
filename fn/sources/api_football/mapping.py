"""API-Football cevabını bizim kaynaktan bağımsız biçimimize çeviren "çevirmen".

Kaynak değişirse (ör. Sportmonks) sadece bu dosyanın bir benzeri yazılır.
"""
from dataclasses import dataclass, field
from datetime import date

SOURCE = "api_football"

# Bizim istatistik kodumuz -> API-Football'daki yol (statistics[] içindeki alan)
STAT_PATHS: dict[str, tuple[str, str]] = {
    "appearances": ("games", "appearences"),   # API'deki yazım hatası bilerek böyle
    "starts": ("games", "lineups"),
    "minutes": ("games", "minutes"),
    "subs_in": ("substitutes", "in"),
    "subs_out": ("substitutes", "out"),
    "bench": ("substitutes", "bench"),
    "rating": ("games", "rating"),
    "goals": ("goals", "total"),
    "assists": ("goals", "assists"),
    "shots": ("shots", "total"),
    "shots_on_target": ("shots", "on"),
    "penalties_scored": ("penalty", "scored"),
    "penalties_missed": ("penalty", "missed"),
    "penalties_won": ("penalty", "won"),
    "passes": ("passes", "total"),
    "key_passes": ("passes", "key"),
    "pass_accuracy": ("passes", "accuracy"),
    "dribbles_attempted": ("dribbles", "attempts"),
    "dribbles_completed": ("dribbles", "success"),
    "fouls_drawn": ("fouls", "drawn"),
    "tackles": ("tackles", "total"),
    "blocks": ("tackles", "blocks"),
    "interceptions": ("tackles", "interceptions"),
    "duels": ("duels", "total"),
    "duels_won": ("duels", "won"),
    "dribbled_past": ("dribbles", "past"),
    "fouls_committed": ("fouls", "committed"),
    "yellow_cards": ("cards", "yellow"),
    "second_yellows": ("cards", "yellowred"),
    "red_cards": ("cards", "red"),
    "saves": ("goals", "saves"),
    "goals_conceded": ("goals", "conceded"),
    "penalties_saved": ("penalty", "saved"),
}

POSITIONS = {
    "Goalkeeper": "Kaleci",
    "Defender": "Defans",
    "Midfielder": "Orta saha",
    "Attacker": "Forvet",
}


@dataclass
class PlayerRecord:
    source_id: str
    name: str
    first_name: str | None
    last_name: str | None
    birth_date: date | None
    nationality: str | None
    height_cm: int | None
    weight_kg: int | None
    photo_url: str | None
    age: int | None


@dataclass
class SeasonLine:
    """Bir oyuncunun bir takımdaki sezon satırı ve istatistikleri."""
    team_source_id: str
    team_name: str
    team_logo: str | None
    position: str | None
    stats: dict[str, float] = field(default_factory=dict)


def _num(value) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        value = value.strip().rstrip("%").split(" ")[0]
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value) -> int | None:
    n = _num(value)
    return int(n) if n is not None else None


def _date(value) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def parse_player(item: dict, league_id: int) -> tuple[PlayerRecord, list[SeasonLine]]:
    """`/players` cevabındaki tek bir öğeyi çevirir. Sadece istenen ligin satırlarını alır."""
    p = item["player"]
    birth = p.get("birth") or {}
    player = PlayerRecord(
        source_id=str(p["id"]),
        name=p.get("name") or "",
        first_name=p.get("firstname"),
        last_name=p.get("lastname"),
        birth_date=_date(birth.get("date")),
        nationality=p.get("nationality"),
        height_cm=_int(p.get("height")),
        weight_kg=_int(p.get("weight")),
        photo_url=p.get("photo"),
        age=_int(p.get("age")),
    )

    lines = []
    for st in item.get("statistics") or []:
        if (st.get("league") or {}).get("id") != league_id:
            continue
        team = st.get("team") or {}
        stats = {}
        for key, (group, name) in STAT_PATHS.items():
            v = _num((st.get(group) or {}).get(name))
            if v is not None:
                stats[key] = v
        lines.append(SeasonLine(
            team_source_id=str(team.get("id")),
            team_name=team.get("name") or "",
            team_logo=team.get("logo"),
            position=POSITIONS.get((st.get("games") or {}).get("position")),
            stats=stats,
        ))
    return player, lines
