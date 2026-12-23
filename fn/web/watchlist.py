"""İzleme listeleri ve scout notları. Her üyenin kendi listeleri; istediği kadar adlı liste açabilir.

- Not, 1-5 puan ve etiketler oyuncu başına tektir: `watchlist` tablosu (WatchItem, user_id + player_id).
- Listeler (`watch_lists`) sadece gruptur; bir oyuncu birden çok listede olabilir (`watch_list_items`).
- Oyuncu hiçbir listede kalmazsa notu da silinir (izlenmiyor demektir).
- Her üyenin en az bir listesi olur: ilk kez gerektiğinde "İzleme listem" açılır, listesiz kalan
  eski kayıtlar (çoklu listeden önce eklenenler) oraya konur.
Liste ekranında her oyuncunun arama tablosundaki en son sezon satırı (takım, lig, overall...) eklenir.
"""
from sqlalchemy import bindparam, delete, func, inspect, select, text

from fn import db

MAX_TAGS = 12
MAX_LISTS = 50
DEFAULT_LIST = "İzleme listem"


class ListError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def clean_tags(tags) -> list[str]:
    if isinstance(tags, str):
        tags = tags.split(",")
    out: list[str] = []
    for t in tags or []:
        t = " ".join(str(t).replace(",", " ").split())[:40]
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t)
    return out[:MAX_TAGS]


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())[:60]
    if not name:
        raise ListError("Listeye bir ad ver.")
    return name


# ---------------------------------------------------------------- listeler

def _ensure_default(s, user_id: int) -> None:
    """En az bir liste olsun; hiçbir listede olmayan notlu oyuncular ilk listeye girsin."""
    first = s.scalar(select(db.WatchList).where(db.WatchList.user_id == user_id).order_by(db.WatchList.id).limit(1))
    if first is None:
        first = db.WatchList(user_id=user_id, name=DEFAULT_LIST)
        s.add(first)
        s.flush()
    in_lists = select(db.WatchListItem.player_id).join(db.WatchList, db.WatchList.id == db.WatchListItem.list_id) \
        .where(db.WatchList.user_id == user_id)
    for pid in s.scalars(select(db.WatchItem.player_id).where(db.WatchItem.user_id == user_id,
                                                              db.WatchItem.player_id.not_in(in_lists))).all():
        s.add(db.WatchListItem(list_id=first.id, player_id=pid))
    s.flush()


def _own_list(s, user_id: int, list_id: int) -> db.WatchList:
    wl = s.get(db.WatchList, list_id)
    if wl is None or wl.user_id != user_id:
        raise ListError("Liste bulunamadı.", 404)
    return wl


def lists(user_id: int) -> list[dict]:
    with db.session() as s:
        _ensure_default(s, user_id)
        s.commit()
        counts = dict(s.execute(select(db.WatchListItem.list_id, func.count()).join(
            db.WatchList, db.WatchList.id == db.WatchListItem.list_id).where(db.WatchList.user_id == user_id)
            .group_by(db.WatchListItem.list_id)).all())
        rows = s.scalars(select(db.WatchList).where(db.WatchList.user_id == user_id).order_by(db.WatchList.id)).all()
        return [dict(id=w.id, name=w.name, count=counts.get(w.id, 0)) for w in rows]


def create_list(user_id: int, name: str) -> dict:
    name = _clean_name(name)
    with db.session() as s:
        _ensure_default(s, user_id)
        if s.scalar(select(db.WatchList.id).where(db.WatchList.user_id == user_id, db.WatchList.name == name)):
            raise ListError("Bu adla bir listen zaten var.", 409)
        if s.scalar(select(func.count()).select_from(db.WatchList).where(db.WatchList.user_id == user_id)) >= MAX_LISTS:
            raise ListError(f"En fazla {MAX_LISTS} liste açılabiliyor.")
        wl = db.WatchList(user_id=user_id, name=name)
        s.add(wl)
        s.commit()
        return dict(id=wl.id, name=wl.name, count=0)


def rename_list(user_id: int, list_id: int, name: str) -> dict:
    name = _clean_name(name)
    with db.session() as s:
        wl = _own_list(s, user_id, list_id)
        if s.scalar(select(db.WatchList.id).where(db.WatchList.user_id == user_id, db.WatchList.name == name,
                                                  db.WatchList.id != list_id)):
            raise ListError("Bu adla bir listen zaten var.", 409)
        wl.name = name
        s.commit()
        return dict(id=wl.id, name=wl.name)


def delete_list(user_id: int, list_id: int) -> dict:
    """Listeyi siler. Başka listede olmayan oyuncuların notları da silinir. Son liste silinemez."""
    with db.session() as s:
        _own_list(s, user_id, list_id)
        if s.scalar(select(func.count()).select_from(db.WatchList).where(db.WatchList.user_id == user_id)) <= 1:
            raise ListError("Son listeni silemezsin; adını değiştirebilirsin.")
        pids = s.scalars(select(db.WatchListItem.player_id).where(db.WatchListItem.list_id == list_id)).all()
        s.execute(delete(db.WatchListItem).where(db.WatchListItem.list_id == list_id))
        s.execute(delete(db.WatchList).where(db.WatchList.id == list_id))
        dropped = _drop_orphans(s, user_id, pids)
        s.commit()
        return dict(removed=True, players_dropped=dropped)


def _list_ids(s, user_id: int, player_id: int) -> list[int]:
    return s.scalars(select(db.WatchListItem.list_id).join(db.WatchList, db.WatchList.id == db.WatchListItem.list_id)
                     .where(db.WatchList.user_id == user_id, db.WatchListItem.player_id == player_id)
                     .order_by(db.WatchListItem.list_id)).all()


def _drop_orphans(s, user_id: int, pids) -> int:
    n = 0
    for pid in pids:
        if not _list_ids(s, user_id, pid):
            w = s.get(db.WatchItem, (user_id, pid))
            if w is not None:
                s.delete(w)
                n += 1
    return n


def add_to_list(user_id: int, list_id: int, player_id: int, name: str | None = None) -> dict:
    with db.session() as s:
        _own_list(s, user_id, list_id)
        if s.get(db.WatchItem, (user_id, player_id)) is None:
            s.add(db.WatchItem(user_id=user_id, player_id=player_id, note="", tags="", name=(name or None) and name[:120]))
        if s.get(db.WatchListItem, (list_id, player_id)) is None:
            s.add(db.WatchListItem(list_id=list_id, player_id=player_id))
        s.commit()
        return _item(s.get(db.WatchItem, (user_id, player_id)), _list_ids(s, user_id, player_id))


def remove_from_list(user_id: int, list_id: int, player_id: int) -> dict | None:
    """Oyuncuyu bir listeden çıkarır. Başka listede değilse notu da silinir (None döner)."""
    with db.session() as s:
        _own_list(s, user_id, list_id)
        s.execute(delete(db.WatchListItem).where(db.WatchListItem.list_id == list_id,
                                                 db.WatchListItem.player_id == player_id))
        _drop_orphans(s, user_id, [player_id])
        s.commit()
        w = s.get(db.WatchItem, (user_id, player_id))
        return _item(w, _list_ids(s, user_id, player_id)) if w else None


# ---------------------------------------------------------------- oyuncu notları

def _item(w: db.WatchItem, list_ids: list[int]) -> dict:
    return dict(player_id=w.player_id, note=w.note or "", rating=w.rating,
                tags=clean_tags(w.tags or ""), name=w.name, lists=list(list_ids),
                created_at=w.created_at.isoformat()[:16] if w.created_at else None,
                updated_at=w.updated_at.isoformat()[:16] if w.updated_at else None)


def get(user_id: int, player_id: int) -> dict | None:
    with db.session() as s:
        w = s.get(db.WatchItem, (user_id, player_id))
        return _item(w, _list_ids(s, user_id, player_id)) if w else None


def upsert(user_id: int, player_id: int, note: str | None = None, rating: int | None = None,
           tags=None, name: str | None = None, set_rating: bool = False, list_id: int | None = None) -> dict:
    """Not / puan / etiket kaydeder. Oyuncu hiçbir listede değilse list_id'ye (yoksa ilk listeye) eklenir."""
    with db.session() as s:
        _ensure_default(s, user_id)
        if list_id is not None:
            _own_list(s, user_id, list_id)
        w = s.get(db.WatchItem, (user_id, player_id))
        if w is None:
            w = db.WatchItem(user_id=user_id, player_id=player_id, note="", tags="")
            s.add(w)
        if note is not None:
            w.note = note[:4000]
        if set_rating:
            w.rating = None if rating is None else max(1, min(5, int(rating)))
        if tags is not None:
            w.tags = ",".join(clean_tags(tags))
        if name:
            w.name = name[:120]
        s.flush()
        if list_id is not None or not _list_ids(s, user_id, player_id):
            target = list_id if list_id is not None else s.scalar(
                select(db.WatchList.id).where(db.WatchList.user_id == user_id).order_by(db.WatchList.id).limit(1))
            if s.get(db.WatchListItem, (target, player_id)) is None:
                s.add(db.WatchListItem(list_id=target, player_id=player_id))
        s.commit()
        return _item(w, _list_ids(s, user_id, player_id))


def remove(user_id: int, player_id: int) -> bool:
    """Oyuncuyu bütün listelerinden çıkarır ve notunu siler."""
    with db.session() as s:
        w = s.get(db.WatchItem, (user_id, player_id))
        mine = select(db.WatchList.id).where(db.WatchList.user_id == user_id)
        s.execute(delete(db.WatchListItem).where(db.WatchListItem.player_id == player_id,
                                                 db.WatchListItem.list_id.in_(mine)))
        if w is not None:
            s.delete(w)
        s.commit()
        return w is not None


def ids(user_id: int) -> list[int]:
    with db.session() as s:
        return [r[0] for r in s.query(db.WatchItem.player_id).filter_by(user_id=user_id).all()]


def listing(conn, user_id: int, list_id: int | None = None) -> dict:
    """Liste ekranı: listeler + (seçili listedeki ya da tüm) oyuncuların notları ve en son sezon satırı."""
    all_lists = lists(user_id)
    with db.session() as s:
        if list_id is not None:
            _own_list(s, user_id, list_id)
        q = s.query(db.WatchItem).filter_by(user_id=user_id)
        if list_id is not None:
            q = q.filter(db.WatchItem.player_id.in_(
                select(db.WatchListItem.player_id).where(db.WatchListItem.list_id == list_id)))
        member: dict[int, list[int]] = {}
        for lid, pid in s.execute(select(db.WatchListItem.list_id, db.WatchListItem.player_id)
                                  .where(db.WatchListItem.list_id.in_([x["id"] for x in all_lists]))).all():
            member.setdefault(pid, []).append(lid)
        items = [_item(w, sorted(member.get(w.player_id, []))) for w in q.order_by(db.WatchItem.updated_at.desc()).all()]
    latest: dict[int, dict] = {}
    if items and inspect(conn).has_table("player_search"):
        q = text("SELECT row_id, player_id, player_name, age, position, team_name, league_name, season_label, "
                 "minutes, minutes_band, overall FROM player_search WHERE player_id IN :ids "
                 "ORDER BY season_year DESC, minutes DESC").bindparams(bindparam("ids", expanding=True))
        for r in conn.execute(q, {"ids": [i["player_id"] for i in items]}).mappings():
            latest.setdefault(r["player_id"], dict(r))
    tags: dict[str, int] = {}
    for i in items:
        i["player"] = latest.get(i["player_id"])
        for t in i["tags"]:
            tags[t] = tags.get(t, 0) + 1
    return dict(lists=all_lists, list_id=list_id, items=items,
                tags=sorted(tags.items(), key=lambda x: (-x[1], x[0].lower())))
