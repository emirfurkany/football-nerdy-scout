"""Site: `python -m fn site` ile açılır (Windows'ta site.bat).

Adresler:
  /                     ekran (fn/web/static/index.html)
  /api/home             ana sayfa: veri durumu, en iyi 10 listeleri
  /api/quiz?day=        ana sayfadaki günün sorusu
  /api/suggest?q=       yazarken çıkan oyuncu önerileri
  /api/meta             ligler, sezonlar, mevkiler, stat kataloğu
  /api/about            Hakkında sayfası: hesaplamaların açıklaması (statlar, overall, lig katsayısı)
  /api/search           arama (POST, gövde: Query alanları)
  /api/search.csv       aynı arama, Excel'de açılan CSV olarak
  /api/player/{row_id}  oyuncu profili
  /api/tactics/teams    taktik tahtası: sezonlar, lig lig takımlar
  /api/tactics/squad    taktik tahtası: bir takımın kadrosu
  /api/similar/{row_id} benzer oyuncular (POST, gövde: SimilarIn)
  /api/auth/...         üyelik: register (e-posta + şifre), login (e-posta ya da kullanıcı adı), logout,
                        me (GET/PUT/DELETE), password, username (PUT; isteğe bağlı), username-check
                        e-posta: verify/send, verify; şifremi unuttum: forgot, reset/check, reset
  /api/watchlist        üyenin izlediği oyuncular (?list_id= ile tek liste); /api/watchlist/{player_id} not (GET/PUT/DELETE)
  /api/lists            üyenin izleme listeleri (GET/POST); /api/lists/{id} (PUT ad / DELETE);
                        /api/lists/{id}/players/{player_id} listeye ekle / çıkar (PUT/DELETE)
  /api/history          üyenin arama geçmişi (GET/POST/DELETE); /api/history/{id} tek satırı sil
  /api/saved            üyenin kayıtlı aramaları (GET/PUT); /api/saved/{id} sil
  İzleme listesi, geçmiş ve kayıtlı aramalar giriş ister (girişsiz 401).
  /api/compare          oyuncu karşılaştırma (POST, gövde: CompareIn)
  /api/squad            kadro kurucu: 11 oyuncunun bilgileri ve uyum puanı (POST, gövde: SquadIn)
  /api/squad/filters    kadro kurucu: ligler ve takımları
  /api/squad/players    kadro kurucu: ?position=&league=&team= seçilebilecek oyuncular
  Çok yakında (altyapı hazır, ekranda kapalı; bkz. fn/features.py):
  /api/roles, /api/templates, /api/team, /api/player/{player_id}/progression, /api/rising
"""
import csv
from contextlib import asynccontextmanager
import io
from pathlib import Path
from threading import Thread

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from fn import db
from fn.web import search as S

STATIC = Path(__file__).parent / "static"


def _warm_labels() -> None:
    """Rol etiketleri ilk sayfa açılışını bekletmesin diye arka planda hesaplanır (birkaç saniye)."""
    from fn.web import labels
    with db.engine().connect() as conn:
        if S.table_ready(conn):
            labels.by_row(conn)


@asynccontextmanager
async def _lifespan(_app):
    # Site kendini yeniden başlattığında da (kod güncellenince) arama tablosu yeni sütunlara uysun
    _refresh_search_table()
    db.ensure_account_tables()
    Thread(target=_warm_labels, daemon=True).start()
    yield


app = FastAPI(title="Football Nerdy", docs_url=None, redoc_url=None, lifespan=_lifespan)




@app.middleware("http")
async def _no_stale_files(request, call_next):
    # Tarayıcı ekran dosyalarını (html/js/css) eski kopyadan göstermesin: her açılışta
    # sunucuya sorar, dosya değişmediyse yine önbellekten hızlıca gelir.
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    # E-postadaki tek kullanımlık bağlantı adresi başka sitelere "nereden geldin" bilgisiyle sızmasın
    response.headers["Referrer-Policy"] = "same-origin"
    return response


app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---- Üyelik (fn/web/accounts.py)
from fn.web import accounts as A  # noqa: E402
from fn.web import mailer  # noqa: E402


from fn.web import watchlist as W  # noqa: E402


@app.exception_handler(A.AccountError)
@app.exception_handler(W.ListError)
async def _account_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


def current_user(request: Request) -> dict | None:
    return A.user_for_token(request.cookies.get(A.COOKIE))


def require_user(user: dict | None = Depends(current_user)) -> dict:
    if user is None:
        raise HTTPException(401, "Bunun için giriş yapmalısın.")
    return user


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(A.COOKIE, token, max_age=A.SESSION_DAYS * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/")


class RegisterIn(BaseModel):
    email: str
    password: str
    display_name: str = ""


class LoginIn(BaseModel):
    login: str          # e-posta ya da kullanıcı adı
    password: str


class UsernameIn(BaseModel):
    username: str | None = None


class ProfileIn(BaseModel):
    display_name: str | None = None
    email: str | None = None


class PasswordIn(BaseModel):
    current: str
    new: str


class DeleteAccountIn(BaseModel):
    password: str


class TokenIn(BaseModel):
    token: str


class ForgotIn(BaseModel):
    login: str


class ResetIn(BaseModel):
    token: str
    password: str


def _send_verification(user_id: int) -> dict:
    """Doğrulama e-postası; hata kaydı/girişi bozmasın diye sonuç mesaj olarak döner."""
    try:
        how = A.request_verification(user_id)
    except A.AccountError as e:
        return {"sent": False, "message": str(e)}
    return {"sent": True, "mode": how}


@app.post("/api/auth/register")
def api_register(body: RegisterIn, request: Request, response: Response):
    A.register(body.email, body.password, body.display_name)
    user, token = A.login(body.email, body.password)
    _set_cookie(request, response, token)
    return {"user": user, "verification": _send_verification(user["id"])}


@app.put("/api/auth/username")
def api_username(body: UsernameIn, user: dict = Depends(require_user)):
    return {"user": A.set_username(user["id"], body.username)}


@app.get("/api/auth/username-check")
def api_username_check(username: str, user: dict | None = Depends(current_user)):
    return A.username_free(username, user["id"] if user else None)


@app.post("/api/auth/verify/send")
def api_verify_send(user: dict = Depends(require_user)):
    how = A.request_verification(user["id"])
    return {"ok": True, "mode": how}


@app.post("/api/auth/verify")
def api_verify(body: TokenIn):
    return {"user": A.verify_email(body.token)}


@app.post("/api/auth/forgot")
def api_forgot(body: ForgotIn, background: BackgroundTasks):
    # Cevap her zaman aynı: böyle bir hesabın olup olmadığı belli olmaz. E-posta arka planda gider.
    A.request_reset(body.login, send=lambda *a: background.add_task(_safe_reset_mail, *a))
    return {"ok": True, "mode": "smtp" if mailer.configured() else "outbox"}


def _safe_reset_mail(*args) -> None:
    try:
        mailer.send_reset(*args)
    except mailer.MailError:
        pass   # hata konsola yazıldı (mailer); kullanıcıya hesabın varlığını belli etmemek için sessiz


@app.post("/api/auth/reset/check")
def api_reset_check(body: TokenIn):
    return A.check_reset(body.token)


@app.post("/api/auth/reset")
def api_reset(body: ResetIn, request: Request, response: Response):
    user, token = A.reset_password(body.token, body.password)
    _set_cookie(request, response, token)
    return {"user": user}


@app.post("/api/auth/login")
def api_login(body: LoginIn, request: Request, response: Response):
    user, token = A.login(body.login, body.password)
    _set_cookie(request, response, token)
    return {"user": user}


@app.post("/api/auth/logout")
def api_logout(request: Request, response: Response):
    A.logout(request.cookies.get(A.COOKIE))
    response.delete_cookie(A.COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def api_me(user: dict | None = Depends(current_user)):
    return {"user": user, "counts": A.counts(user["id"]) if user else None}


@app.put("/api/auth/me")
def api_me_update(body: ProfileIn, user: dict = Depends(require_user)):
    new = A.update_profile(user["id"], body.display_name, body.email)
    out = {"user": new}
    if new["email"] and not new["email_verified"] and (new["email"] or "").lower() != (user["email"] or "").lower():
        out["verification"] = _send_verification(new["id"])   # yeni adrese doğrulama bağlantısı
    return out


@app.post("/api/auth/password")
def api_password(body: PasswordIn, request: Request, user: dict = Depends(require_user)):
    A.change_password(user["id"], body.current, body.new, request.cookies.get(A.COOKIE))
    return {"ok": True}


@app.delete("/api/auth/me")
def api_me_delete(body: DeleteAccountIn, response: Response, user: dict = Depends(require_user)):
    A.delete_account(user["id"], body.password)
    response.delete_cookie(A.COOKIE, path="/")
    return {"ok": True}


class HistoryIn(BaseModel):
    state: dict
    summary: str = ""
    result_count: int | None = None


@app.get("/api/history")
def api_history(limit: int = 100, user: dict = Depends(require_user)):
    return {"items": A.history(user["id"], limit)}


@app.post("/api/history")
def api_history_add(body: HistoryIn, user: dict = Depends(require_user)):
    return {"item": A.add_history(user["id"], body.state, body.summary, body.result_count)}


@app.delete("/api/history")
def api_history_clear(user: dict = Depends(require_user)):
    return {"removed": A.delete_history(user["id"])}


@app.delete("/api/history/{item_id}")
def api_history_delete(item_id: int, user: dict = Depends(require_user)):
    return {"removed": A.delete_history(user["id"], item_id)}


class SavedIn(BaseModel):
    name: str
    state: dict


@app.get("/api/saved")
def api_saved(user: dict = Depends(require_user)):
    return {"items": A.saved(user["id"])}


@app.put("/api/saved")
def api_saved_put(body: SavedIn, user: dict = Depends(require_user)):
    return {"item": A.save_search(user["id"], body.name, body.state)}


@app.delete("/api/saved/{item_id}")
def api_saved_delete(item_id: int, user: dict = Depends(require_user)):
    return {"removed": A.delete_saved(user["id"], item_id)}


class FilterIn(BaseModel):
    stat: str
    kind: str = "p90"
    min: float | None = None
    max: float | None = None


class QueryIn(BaseModel):
    season: int | None = None
    leagues: list[str] = Field(default_factory=list)
    positions: list[str] = Field(default_factory=list)
    age_min: int | None = None
    age_max: int | None = None
    min_minutes: int | None = None
    include_low: bool = True
    label: str = ""
    name: str = ""
    pool: str = "own"
    compare: str = "position"
    pool_leagues: list[str] = Field(default_factory=list)
    filters: list[FilterIn] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    combo: list[str] = Field(default_factory=list)
    sort: str | None = None
    desc: bool = True
    page: int = 1
    page_size: int = 50

    def to_query(self) -> S.Query:
        d = self.model_dump()
        d["filters"] = [S.StatFilter(**f) for f in d["filters"]]
        return S.Query(**d)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/home")
def api_home():
    with db.engine().connect() as conn:
        return S.home(conn)


@app.get("/api/quiz")
def api_quiz(day: str | None = None):
    """Günün sorusu. day: kullanıcının kendi tarihi (YYYY-AA-GG); yoksa sunucunun tarihi."""
    from datetime import date

    from fn.web import quiz
    try:
        d = date.fromisoformat(day) if day else date.today()
    except ValueError:
        d = date.today()
    return quiz.for_day(d)


@app.get("/api/tactics/teams")
def api_tactics_teams(season: int | None = None):
    from fn.web import tactics
    with db.engine().connect() as conn:
        return tactics.teams(conn, season)


@app.get("/api/tactics/squad")
def api_tactics_squad(team_id: int, season: int):
    from fn.web import tactics
    with db.engine().connect() as conn:
        out = tactics.squad(conn, team_id, season)
    if out is None:
        raise HTTPException(404, "Bu takımın bu sezon kaydı yok")
    return out


@app.get("/api/suggest")
def api_suggest(q: str = ""):
    with db.engine().connect() as conn:
        return S.suggest(conn, q)


@app.get("/api/meta")
def api_meta():
    with db.engine().connect() as conn:
        return S.meta(conn)


@app.get("/api/about")
def api_about():
    # Sayılar doğrudan koddan okunur; veritabanından sadece hangi sezonların olduğu
    from fn.web.about import about
    with db.engine().connect() as conn:
        return about(conn)


@app.post("/api/search")
def api_search(body: QueryIn):
    with db.engine().connect() as conn:
        return S.search(conn, body.to_query())


@app.post("/api/search.csv")
def api_search_csv(body: QueryIn):
    with db.engine().connect() as conn:
        rows, columns = S.all_rows(conn, body.to_query())
    buf = io.StringIO()
    buf.write("\ufeff")  # Excel Türkçe karakterleri doğru açsın
    w = csv.writer(buf, delimiter=";")
    head = ["Birleşik puan"] if body.combo else []
    head += ["Overall", "Oyuncu", "Yaş", "Doğum tarihi", "Uyruk", "Boy (cm)", "Kilo (kg)", "Kullandığı ayak",
            "Takım", "Lig", "Sezon", "Mevki", "Dakika", "Süre uyarısı",
            "Rol etiketi", "Rol yaklaşık mı", "Rozetler"]
    for c in columns:
        label = c["name"] + (" / 90 dk" if c["kind"] == "p90" else "")
        head.append(label)
        if c["ranked"]:
            head += [f"{c['name']}: en iyi %", f"{c['name']}: sıra", f"{c['name']}: havuz"]
    w.writerow(head)

    def num(v):
        return "" if v is None else str(v).replace(".", ",")

    for r in rows:
        line = [num(r["combo"])] if head[0] == "Birleşik puan" else []
        line += [num(r["overall"]), r["player_name"], r["age"], r["birth_date"], r["nationality"], r["height_cm"],
                r["weight_kg"], r["preferred_foot"], r["team_name"], r["league_name"],
                r["season_label"], r["position"], num(r["minutes"]), r["minutes_band"] or "",
                r["role_label"], "evet" if r["role_approx"] else "", r["badge_label"]]
        for c in columns:
            cell = r["cells"][c["key"]]
            line.append(num(cell["value"]))
            if c["ranked"]:
                line += [num(cell["top"]), num(cell["rank"]), num(cell["pool"])]
        w.writerow(["" if v is None else v for v in line])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="football-nerdy.csv"'})


class SimilarIn(BaseModel):
    leagues: list[str] = Field(default_factory=list)
    age_min: int | None = None
    age_max: int | None = None
    min_minutes: int | None = 900
    cheaper: bool = False
    other_leagues: bool = False
    limit: int = 25


@app.post("/api/similar/{row_id}")
def api_similar(row_id: int, body: SimilarIn):
    from fn import similar
    with db.engine().connect() as conn:
        out = similar.find_similar(conn, row_id, **body.model_dump())
    if out is None:
        raise HTTPException(404, "Oyuncu bulunamadı")
    return out


class CompareIn(BaseModel):
    row_ids: list[int] = Field(default_factory=list)
    pool: str = "own"


@app.post("/api/compare")
def api_compare(body: CompareIn):
    from fn import compare
    with db.engine().connect() as conn:
        out = compare.compare(conn, body.row_ids, body.pool)
    if out is None:
        raise HTTPException(404, "Veri henüz hazır değil")
    return out


class SquadIn(BaseModel):
    formation: str
    players: list[int | None]
    basis: str = "season"


@app.post("/api/squad")
def api_squad(body: SquadIn):
    from fn.web import squad
    try:
        with db.engine().connect() as conn:
            return squad.squad(conn, body.formation, body.players, body.basis)
    except squad.SquadError as e:
        raise HTTPException(422, str(e))


@app.get("/api/squad/filters")
def api_squad_filters():
    from fn.web import squad
    with db.engine().connect() as conn:
        return {"leagues": squad.filters(conn)}


@app.get("/api/squad/players")
def api_squad_players(position: str | None = None, league: str | None = None, team: str | None = None):
    from fn.web import squad
    with db.engine().connect() as conn:
        return {"rows": squad.candidates(conn, position, league, team)}


class WatchIn(BaseModel):
    note: str | None = None
    rating: int | None = None
    set_rating: bool = False
    tags: list[str] | None = None
    name: str | None = None
    list_id: int | None = None


class ListIn(BaseModel):
    name: str


class ListPlayerIn(BaseModel):
    name: str | None = None


@app.get("/api/lists")
def api_lists(user: dict = Depends(require_user)):
    return {"lists": W.lists(user["id"])}


@app.post("/api/lists")
def api_list_create(body: ListIn, user: dict = Depends(require_user)):
    return {"list": W.create_list(user["id"], body.name)}


@app.put("/api/lists/{list_id}")
def api_list_rename(list_id: int, body: ListIn, user: dict = Depends(require_user)):
    return {"list": W.rename_list(user["id"], list_id, body.name)}


@app.delete("/api/lists/{list_id}")
def api_list_delete(list_id: int, user: dict = Depends(require_user)):
    return W.delete_list(user["id"], list_id)


@app.put("/api/lists/{list_id}/players/{player_id}")
def api_list_add(list_id: int, player_id: int, body: ListPlayerIn | None = None, user: dict = Depends(require_user)):
    return {"item": W.add_to_list(user["id"], list_id, player_id, body.name if body else None)}


@app.delete("/api/lists/{list_id}/players/{player_id}")
def api_list_remove(list_id: int, player_id: int, user: dict = Depends(require_user)):
    return {"item": W.remove_from_list(user["id"], list_id, player_id)}


@app.get("/api/watchlist")
def api_watchlist(list_id: int | None = None, user: dict = Depends(require_user)):
    from fn.web import watchlist
    with db.engine().connect() as conn:
        return watchlist.listing(conn, user["id"], list_id)


@app.get("/api/watchlist/{player_id}")
def api_watch_get(player_id: int, user: dict = Depends(require_user)):
    from fn.web import watchlist
    return {"item": watchlist.get(user["id"], player_id)}


@app.put("/api/watchlist/{player_id}")
def api_watch_put(player_id: int, body: WatchIn, user: dict = Depends(require_user)):
    from fn.web import watchlist
    return {"item": watchlist.upsert(user["id"], player_id, **body.model_dump())}


@app.delete("/api/watchlist/{player_id}")
def api_watch_delete(player_id: int, user: dict = Depends(require_user)):
    from fn.web import watchlist
    return {"removed": watchlist.remove(user["id"], player_id)}


# ---- Çok yakında: altyapı hazır, ekranda henüz kapalı (fn/features.py)

def _available(conn) -> set[str]:
    if not S.table_ready(conn):
        return set()
    return {k for k, n in S.availability(conn).items() if n > 0}


@app.get("/api/roles")
def api_roles(row_id: int | None = None):
    """Rol ve rozet tanımları (verisi hazır mı) ve istenirse bir oyuncunun sezon/kariyer rolü ve rozetleri."""
    from fn import roles
    with db.engine().connect() as conn:
        avail = _available(conn)
        out = {"roles": roles.status(avail), "badges": roles.badge_status(avail), "method": roles.method()}
        if row_id is not None:
            rows = S._select(conn, ["*"], ["row_id = :id"], {"id": row_id}, []) if S.table_ready(conn) else []
            if not rows:
                raise HTTPException(404, "Oyuncu bulunamadı")
            row = rows[0]
            seasons = S._select(conn, ["*"], ["player_id = :pid"], {"pid": row["player_id"]}, [])
            out["player"] = roles.player(row, seasons)
    return out


@app.get("/api/templates")
def api_templates():
    from fn import scout_templates
    with db.engine().connect() as conn:
        return {"templates": scout_templates.status(_available(conn))}


@app.get("/api/team")
def api_team(team: str, league: str, season: int):
    from fn.web import insights
    with db.engine().connect() as conn:
        out = insights.team_profile(conn, team, league, season)
    if out is None:
        raise HTTPException(404, "Takım bulunamadı")
    return out


@app.get("/api/player/{player_id}/progression")
def api_progression(player_id: int):
    from fn.web import insights
    with db.engine().connect() as conn:
        return insights.progression(conn, player_id)


@app.get("/api/rising")
def api_rising(limit: int = 20):
    from fn.web import insights
    with db.engine().connect() as conn:
        return {"rows": insights.rising(conn, limit)}


@app.get("/api/player/{row_id}")
def api_player(row_id: int):
    with db.engine().connect() as conn:
        d = S.player_detail(conn, row_id)
    if d is None:
        raise HTTPException(404, "Oyuncu bulunamadı")
    return d


def _refresh_search_table() -> None:
    """Arama tablosu eski sürümden kalmışsa (yeni sütunlar yoksa) mevcut veriden yeniden üretir.
    API'ye istek atmaz."""
    from sqlalchemy import MetaData, inspect

    from fn.pipeline import derive
    insp = inspect(db.engine())
    if not insp.has_table("player_search"):
        return
    have = {c["name"] for c in insp.get_columns("player_search")}
    want = set(derive._search_table(MetaData()).columns.keys())
    if not want <= have:
        print("Arama tablosu yeni sütunlarla güncelleniyor...")
        derive.run()


def run(port: int = 8000, open_browser: bool = True) -> None:
    import threading
    import webbrowser

    import uvicorn
    db.init_db()
    _refresh_search_table()
    url = f"http://127.0.0.1:{port}"
    print(f"Site açılıyor: {url}  (kapatmak için bu pencereyi kapat)")
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    # reload: kod dosyaları değişince site kendini yeniden
    # başlatır; pencereyi kapatıp açmak gerekmez.
    uvicorn.run("fn.web.app:app", host="127.0.0.1", port=port, log_level="warning",
                reload=True, reload_dirs=[str(Path(__file__).resolve().parent.parent)])
