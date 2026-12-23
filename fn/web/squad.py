"""Kadro kurucu: lig ve takıma göre oyuncu listesi, seçilen 11 oyuncunun güncel bilgileri ve (açılınca) uyum puanı."""
from sqlalchemy import bindparam, text

from fn import roles, uyum
from fn.features import FEATURES
from fn.positions import group_of
from fn.ranking import MIN_MINUTES
from fn.textnorm import fold
from fn.web import search as S


class SquadError(ValueError):
    """Geçersiz kadro isteği; mesaj kullanıcıya gösterilir."""


def _rows(conn, player_ids: list[int]) -> dict[int, list[dict]]:
    """Oyuncuların bütün sezon satırları, en yeni ve en çok oynadığı önce."""
    if not player_ids or not S.table_ready(conn):
        return {}
    out: dict[int, list[dict]] = {}
    q = text("SELECT * FROM player_search WHERE player_id IN :ids ORDER BY season_year DESC, minutes DESC"
             ).bindparams(bindparam("ids", expanding=True))
    for r in conn.execute(q, {"ids": player_ids}).mappings():
        out.setdefault(r["player_id"], []).append(dict(r))
    return out


_PUBLIC = ("row_id", "player_id", "player_name", "age", "position", "team_name", "league_name",
           "season_label", "minutes", "overall")


def squad(conn, formation: str, player_ids: list[int | None], basis: str = "season") -> dict:
    """player_ids: dizilişteki 11 yer (sıra fn/uyum.py FORMATIONS ile aynı), boş yer None.
    basis: uyum puanı oyuncuların hangi etiketiyle hesaplansın, "season" (son sezonu) ya da "career" (tüm kariyeri).

    fit.status: "soon" (uyum puanı henüz kapalı), "incomplete" (11 dolmadı), "no_role" (bazı oyuncuların
    rolü hesaplanamıyor) ya da "ok" (puan `fit.result` içinde).
    """
    if formation not in uyum.FORMATIONS:
        raise SquadError("Bu diziliş yok.")
    if basis not in uyum.BASES:
        raise SquadError("Etiket seçimi sezon ya da tüm kariyer olmalı.")
    if len(player_ids) != 11:
        raise SquadError("Kadroda 11 yer olmalı.")
    chosen = [p for p in player_ids if p is not None]
    if len(set(chosen)) != len(chosen):
        raise SquadError("Aynı oyuncu iki kez seçilemez.")
    rows = _rows(conn, chosen)
    players = [{k: rows[p][0].get(k) for k in _PUBLIC} if p in rows else None for p in player_ids]
    for p in players:
        if p:
            p["labels"] = roles.labels(rows[p["player_id"]][0], rows[p["player_id"]], FEATURES["roles"]["enabled"])
    out = dict(formation=formation, basis=basis, players=players, missing=[p for p in chosen if p not in rows],
               seasons=conn.execute(text("SELECT COUNT(DISTINCT season_year) FROM player_search")).scalar_one()
               if S.table_ready(conn) else 0)
    if not FEATURES["fit"]["enabled"]:
        out["fit"] = dict(status="soon")
    elif None in players:
        out["fit"] = dict(status="incomplete", count=sum(p is not None for p in players))
    else:
        team = [uyum.member(rows[p][0], rows[p], basis) for p in player_ids]
        no_role = [p["player_name"] for p, m in zip(players, team) if m is None]
        out["fit"] = dict(status="no_role", players=no_role) if no_role \
            else dict(status="ok", result=uyum.evaluate(formation, team))
    return out


def _latest(conn) -> list[dict]:
    """Her oyuncunun en son sezonundaki satırları (o sezon iki ligde oynadıysa iki satır)."""
    if not S.table_ready(conn):
        return []
    # Tabloyu kendisiyle birleştirmek (JOIN) SQLite'ta oyuncu sayısının karesiyle yavaşlıyordu
    return [dict(r) for r in conn.execute(text(
        f"SELECT * FROM (SELECT {', '.join(_PUBLIC)}, league_code, country, tier, season_year, "
        "MAX(season_year) OVER (PARTITION BY player_id) AS last_year FROM player_search) s "
        "WHERE season_year = last_year ORDER BY minutes DESC")).mappings()]


def _teams(row: dict) -> list[str]:
    return [t for t in (row["team_name"] or "").split(" / ") if t]    # sezon içinde takım değiştiren


def filters(conn) -> list[dict]:
    """Lig ve takım seçim kutuları: oyuncusu olan ligler ve takımları."""
    out: dict[str, dict] = {}
    for r in _latest(conn):
        lg = out.setdefault(r["league_code"], dict(code=r["league_code"], name=r["league_name"], country=r["country"],
                                                   tier=r["tier"], teams=set()))
        lg["teams"].update(_teams(r))
    return [dict(lg, teams=sorted(lg["teams"], key=fold))
            for lg in sorted(out.values(), key=lambda x: (x["tier"], fold(x["country"]), fold(x["name"])))]


LIST_LIMIT = 60


def candidates(conn, position: str | None = None, league: str | None = None, team: str | None = None) -> list[dict]:
    """Bir yere seçilebilecek oyuncular, overall'ı yüksek olan önce.

    Takım seçiliyse az oynayanlar da gelir, yoksa en az 900 dk oynayanlar. Ayrıntılı mevkisi bilinmeyen
    oyuncular (ör. sadece "Defans") grubundaki her mevkinin listesinde yer alır.
    """
    allowed = {position, group_of(position)} if position else None
    out: dict[int, dict] = {}
    for r in _latest(conn):
        if (allowed and r["position"] not in allowed) or (league and r["league_code"] != league):
            continue
        if team and team not in _teams(r) or not team and (r["minutes"] or 0) < MIN_MINUTES:
            continue
        out.setdefault(r["player_id"], {k: r[k] for k in _PUBLIC})
    return sorted(out.values(), key=lambda r: (-(r["overall"] or 0), -(r["minutes"] or 0)))[:LIST_LIMIT]
