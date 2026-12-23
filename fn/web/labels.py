"""Oyuncular tablosundaki "Rol etiketi" ve "Rozetler": her satırın sezon etiketi (fn/roles.py).

Etiketler tabloda saklanmaz, istendiğinde bütün satırlar için bir kez hesaplanıp bellekte tutulur.
player_search yenilenince (saatlik görev) kendiliğinden yeniden hesaplanır.
"""
from threading import Lock

from sqlalchemy import text

from fn import approx, roles
from fn.features import FEATURES
from fn.stats_catalog import STATS

# Tablo sütunları (Kişisel bilgi grubunda); hesaplanırlar, player_search'te yoklar
FIELDS = [("role_label", "Rol etiketi"), ("badge_label", "Rozetler")]
KEYS = [k for k, _ in FIELDS]
EMPTY = dict(role_label=None, badge_label=None, role_approx=False, role_note=None, label_keys=frozenset())

_cache: dict[str, tuple[tuple, dict[int, dict]]] = {}
_lock = Lock()


def _version(conn) -> tuple:
    """Tablo yeniden kurulunca değişen özet."""
    return tuple(conn.execute(text(
        "SELECT COUNT(*), SUM(minutes), SUM(passes), SUM(duels_won), SUM(dribbles_attempted), SUM(shots), "
        "SUM(1.0 * row_id * player_id), SUM(1.0 * row_id * LENGTH(position)) FROM player_search")).one())


def _one(row: dict) -> dict:
    season = roles.assign(row)
    role, hybrid = season["role"], season["hybrid"]
    badges = roles.badges(row, None, role["key"] if role else None)
    return dict(role_label=roles.label(season), badge_label=", ".join(b["name"] for b in badges) or None,
                role_approx=bool(role and season["approx"]), role_note=season["note"],
                label_keys=frozenset([x["key"] for x in (role, hybrid) if x] + [b["key"] for b in badges]))


def _columns(conn) -> str:
    """Etiket hesabının okuduğu sütunlar: yüzdelikler, overall ve hiç verisi olmayan statlar okunmaz
    (800'den fazla sütunun çoğu boş, hepsini okumak hesabı iki kat uzatıyordu)."""
    counts = conn.execute(text("SELECT " + ", ".join(f'COUNT("{s.key}")' for s in STATS) + " FROM player_search")).one()
    cols = ["row_id", "player_name", "name_key", "birth_date", "height_cm", "league_code", "season_year", "position"]
    for st, n in zip(STATS, counts):
        if n:
            cols += [st.key, f"{st.key}_p90"] if st.per90 else [st.key]
    return ", ".join(f'"{c}"' for c in cols)


def by_row(conn) -> dict[int, dict]:
    """{row_id: etiketler}; roller kapalıysa boş."""
    if not FEATURES["roles"]["enabled"]:
        return {}
    url = str(conn.engine.url)
    with _lock:
        version = _version(conn)
        if url not in _cache or _cache[url][0] != version:
            _cache[url] = version, {r["row_id"]: _one(dict(r))
                                    for r in conn.execute(text(f"SELECT {_columns(conn)} FROM player_search")).mappings()}
        return _cache[url][1]


def options(conn) -> list[dict]:
    """Etiket filtresinin seçenekleri: en az bir oyuncunun aldığı roller (mevki mevki) ve rozetler."""
    used = set().union(*(x["label_keys"] for x in by_row(conn).values()))
    return ([dict(key=r.key, name=approx.NAMES.get(r.key, r.name), group=r.detail) for r in roles.ROLES if r.key in used]
            + [dict(key=b.key, name=b.name, group="Rozetler") for b in roles.BADGES if b.key in used])
