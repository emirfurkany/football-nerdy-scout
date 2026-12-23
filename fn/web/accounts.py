"""Üyelik: kayıt, giriş/çıkış, hesap bilgileri, arama geçmişi ve kayıtlı aramalar.

Güvenlik notları (sade dille):
- Şifre veritabanına yazılmaz. Rastgele "tuz" + PBKDF2-SHA256 (600.000 tur) ile özeti saklanır;
  veritabanı ele geçse bile şifreler okunamaz.
- Girişten sonra tarayıcıya rastgele bir anahtar çerezi (fn_session) verilir. Çerez JavaScript'ten
  okunamaz (HttpOnly) ve başka sitelerden gelen isteklerde gönderilmez (SameSite=Lax).
  Veritabanında çerezin kendisi değil, özeti durur.
- Üst üste 5 hatalı şifrede o kullanıcı adı 10 dakika kilitlenir.
- Şifre sıfırlama ve e-posta doğrulama bağlantıları rastgele, tek kullanımlık ve süreli anahtarlardır;
  veritabanında anahtarın özeti durur. Sıfırlama sadece doğrulanmış e-posta adresine gönderilir ve
  "böyle bir hesap var mı" sorusuna cevap vermez (her istekte aynı mesaj).
"""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import re
import secrets
import time

from sqlalchemy import delete, func, select, update

from fn import db
from fn.web import mailer

COOKIE = "fn_session"
SESSION_DAYS = 30
PBKDF2_ROUNDS = 600_000
MIN_PASSWORD = 8
HISTORY_KEEP = 200
SAVED_MAX = 100
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESET_MINUTES = 60          # şifre sıfırlama bağlantısı geçerlilik süresi
VERIFY_HOURS = 48           # e-posta doğrulama bağlantısı geçerlilik süresi
MAIL_GAP, MAIL_PER_HOUR = 60, 5   # aynı hesaba en sık 1 dakikada bir, saatte en fazla 5 e-posta


class AccountError(Exception):
    """Kullanıcıya gösterilecek Türkçe hata. status: HTTP kodu."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- şifre

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${dk.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, want = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
    return hmac.compare_digest(dk.hex(), want)


def _check_new_password(password: str, *names: str | None) -> None:
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"Şifre en az {MIN_PASSWORD} karakter olmalı.")
    if len(password) > 200:
        raise AccountError("Şifre en fazla 200 karakter olabilir.")
    for n in names:
        if n and password.lower() in (n.lower(), n.split("@")[0].lower()):
            raise AccountError("Şifre e-posta adresin ya da kullanıcı adınla aynı olamaz.")


# ---------------------------------------------------------------- hatalı giriş kilidi
_FAILS: dict[str, list[float]] = {}
MAX_FAILS, LOCK_SECONDS = 5, 600


def _locked(key: str) -> bool:
    now = time.time()
    recent = [t for t in _FAILS.get(key, []) if now - t < LOCK_SECONDS]
    _FAILS[key] = recent
    return len(recent) >= MAX_FAILS


def _fail(key: str) -> None:
    _FAILS.setdefault(key, []).append(time.time())


def _unlock(u: db.User) -> None:
    for key in (u.username, (u.email or "").lower()):
        if key:
            _FAILS.pop(key, None)


# ---------------------------------------------------------------- hesap

def _clean_username(username: str) -> str:
    return (username or "").strip().lower()


def _clean_email(email: str | None) -> str | None:
    email = (email or "").strip()
    if not email:
        return None
    if len(email) > 120 or not EMAIL_RE.match(email):
        raise AccountError("E-posta adresi geçerli görünmüyor.")
    return email.lower()


def _email_taken(s, email: str, except_id: int | None = None) -> bool:
    q = select(db.User.id).where(func.lower(db.User.email) == email.lower())
    if except_id is not None:
        q = q.where(db.User.id != except_id)
    return s.scalar(q.limit(1)) is not None


def _display(u: db.User) -> str:
    return u.display_name or u.username or (u.email or "").split("@")[0] or "Üye"


def public(u: db.User) -> dict:
    return dict(id=u.id, username=u.username, display_name=_display(u), email=u.email,
                email_verified=bool(u.email and u.email_verified_at),
                created_at=u.created_at.isoformat()[:10] if u.created_at else None)


def register(email: str, password: str, display_name: str = "") -> dict:
    """Üyelik e-posta + şifreyle açılır. Kullanıcı adı sonradan, isteğe bağlı seçilir (set_username)."""
    email = _clean_email(email)
    if not email:
        raise AccountError("E-posta adresini yaz.")
    _check_new_password(password, email)
    with db.session() as s:
        if _email_taken(s, email):
            raise AccountError("Bu e-posta adresiyle zaten bir üyelik var. Giriş yap ya da şifreni sıfırla.", 409)
        first = s.scalar(select(func.count(db.User.id))) == 0
        u = db.User(username=None, display_name=(display_name or "").strip()[:80], email=email,
                    password_hash=hash_password(password))
        s.add(u)
        s.flush()
        if first:
            # Üyelikten önce bu bilgisayarda eklenmiş izleme listesi ilk hesaba geçer
            s.execute(update(db.WatchItem).where(db.WatchItem.user_id == 0).values(user_id=u.id))
        s.commit()
        return public(u)


def _find_login(s, login: str) -> list[db.User]:
    """E-posta (içinde @ varsa) ya da kullanıcı adıyla hesap(lar)."""
    if "@" in login:
        return list(s.scalars(select(db.User).where(func.lower(db.User.email) == login.lower())).all())
    return list(s.scalars(select(db.User).where(db.User.username == _clean_username(login))).all())


def login(login: str, password: str) -> tuple[dict, str]:
    """E-posta ya da kullanıcı adı + şifre. Başarılıysa (kullanıcı, çerez anahtarı) döner."""
    key = (login or "").strip().lower()
    if not key:
        raise AccountError("E-posta adresini ya da kullanıcı adını yaz.")
    if _locked(key):
        raise AccountError("Çok fazla hatalı deneme. 10 dakika sonra tekrar dene.", 429)
    with db.session() as s:
        # Eski hesaplarda aynı e-posta birden çok hesapta olabilir: şifresi tutan hesap açılır
        u = next((x for x in _find_login(s, key) if check_password(password or "", x.password_hash)), None)
        if u is None:
            _fail(key)
            raise AccountError("E-posta / kullanıcı adı ya da şifre yanlış.", 401)
        _unlock(u)
        u.last_login = db.utcnow()
        token = _new_session(s, u.id)
        s.commit()
        return public(u), token


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_session(s, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = db.utcnow()
    s.add(db.AuthSession(token_hash=_hash_token(token), user_id=user_id, created_at=now,
                         expires_at=now + timedelta(days=SESSION_DAYS)))
    s.execute(delete(db.AuthSession).where(db.AuthSession.expires_at < now))   # süresi geçenleri temizle
    return token


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)   # SQLite saat dilimini saklamaz


def user_for_token(token: str | None) -> dict | None:
    if not token:
        return None
    with db.session() as s:
        sess = s.get(db.AuthSession, _hash_token(token))
        if sess is None or _aware(sess.expires_at) < db.utcnow():
            return None
        u = s.get(db.User, sess.user_id)
        return public(u) if u else None


def logout(token: str | None) -> None:
    if not token:
        return
    with db.session() as s:
        s.execute(delete(db.AuthSession).where(db.AuthSession.token_hash == _hash_token(token)))
        s.commit()


def update_profile(user_id: int, display_name: str | None = None, email: str | None = None) -> dict:
    with db.session() as s:
        u = s.get(db.User, user_id)
        if display_name is not None:
            u.display_name = display_name.strip()[:80]
        if email is not None:
            new = _clean_email(email)
            if not new and not u.username:
                raise AccountError("Kullanıcı adın yokken e-postanı silemezsin; girişte e-posta gerekiyor.")
            if new and _email_taken(s, new, except_id=u.id):
                raise AccountError("Bu e-posta adresi başka bir hesapta kullanılıyor.", 409)
            if (new or "").lower() != (u.email or "").lower():
                u.email_verified_at = None          # adres değişti: yeniden doğrulanmalı
                s.execute(delete(db.EmailToken).where(db.EmailToken.user_id == user_id))
            u.email = new
        s.commit()
        return public(u)


def set_username(user_id: int, username: str | None) -> dict:
    """Üyelikten sonra isteğe bağlı kullanıcı adı: benzersiz, sonradan değiştirilebilir.
    Boş gönderilirse kaldırılır (giriş e-postayla sürer)."""
    username = _clean_username(username)
    with db.session() as s:
        u = s.get(db.User, user_id)
        if not username:
            if not u.email:
                raise AccountError("E-postan olmadığı için kullanıcı adını kaldıramazsın.")
            u.username = None
            s.commit()
            return public(u)
        if not USERNAME_RE.match(username):
            raise AccountError("Kullanıcı adı 3-30 karakter olmalı; sadece harf (a-z), rakam, nokta, tire ve alt çizgi.")
        if s.scalar(select(db.User.id).where(db.User.username == username, db.User.id != user_id)) is not None:
            raise AccountError("Bu kullanıcı adı alınmış.", 409)
        u.username = username
        s.commit()
        return public(u)


def username_free(username: str, user_id: int | None = None) -> dict:
    username = _clean_username(username)
    if not USERNAME_RE.match(username):
        return dict(ok=False, message="3-30 karakter; sadece harf (a-z), rakam, nokta, tire ve alt çizgi.")
    with db.session() as s:
        q = select(db.User.id).where(db.User.username == username)
        if user_id is not None:
            q = q.where(db.User.id != user_id)
        if s.scalar(q) is not None:
            return dict(ok=False, message="Bu kullanıcı adı alınmış.")
    return dict(ok=True, message="Kullanıcı adı boşta.")


def change_password(user_id: int, current: str, new: str, keep_token: str | None) -> None:
    """Şifre değişince bu tarayıcı dışındaki tüm oturumlar kapanır."""
    with db.session() as s:
        u = s.get(db.User, user_id)
        if not check_password(current or "", u.password_hash):
            raise AccountError("Mevcut şifre yanlış.", 401)
        _check_new_password(new, u.username, u.email)
        u.password_hash = hash_password(new)
        keep = _hash_token(keep_token) if keep_token else ""
        s.execute(delete(db.AuthSession).where(db.AuthSession.user_id == user_id,
                                               db.AuthSession.token_hash != keep))
        s.commit()


def delete_account(user_id: int, password: str) -> None:
    """Hesabı ve hesaba bağlı her şeyi (izleme listesi, geçmiş, kayıtlı aramalar, oturumlar) siler."""
    with db.session() as s:
        u = s.get(db.User, user_id)
        if not check_password(password or "", u.password_hash):
            raise AccountError("Şifre yanlış.", 401)
        mine = select(db.WatchList.id).where(db.WatchList.user_id == user_id)
        s.execute(delete(db.WatchListItem).where(db.WatchListItem.list_id.in_(mine)))
        for model in (db.AuthSession, db.EmailToken, db.WatchItem, db.WatchList, db.SearchHistory, db.SavedSearch):
            s.execute(delete(model).where(model.user_id == user_id))
        s.delete(u)
        s.commit()


# ---------------------------------------------------------------- e-posta bağlantıları
_MAILS: dict[tuple[int, str], list[float]] = {}


def _mail_allowed(user_id: int, purpose: str) -> bool:
    now = time.time()
    recent = [t for t in _MAILS.get((user_id, purpose), []) if now - t < 3600]
    _MAILS[(user_id, purpose)] = recent
    if len(recent) >= MAIL_PER_HOUR or (recent and now - recent[-1] < MAIL_GAP):
        return False
    recent.append(now)
    return True


def _make_token(s, user_id: int, purpose: str, email: str, ttl: timedelta) -> str:
    """Yeni bağlantı anahtarı; aynı amaçla önce gönderilmiş kullanılmamış bağlantılar geçersiz olur."""
    now = db.utcnow()
    s.execute(delete(db.EmailToken).where(db.EmailToken.user_id == user_id, db.EmailToken.purpose == purpose))
    s.execute(delete(db.EmailToken).where(db.EmailToken.expires_at < now - timedelta(days=7)))
    token = secrets.token_urlsafe(32)
    s.add(db.EmailToken(token_hash=_hash_token(token), user_id=user_id, purpose=purpose, email=email,
                        created_at=now, expires_at=now + ttl))
    return token


def _find_token(s, token: str | None, purpose: str) -> db.EmailToken:
    t = s.get(db.EmailToken, _hash_token(token)) if token else None
    if t is None or t.purpose != purpose or t.used_at is not None:
        raise AccountError("Bu bağlantı geçersiz ya da daha önce kullanılmış. Yeni bir bağlantı iste.", 400)
    if _aware(t.expires_at) < db.utcnow():
        raise AccountError("Bu bağlantının süresi dolmuş. Yeni bir bağlantı iste.", 400)
    return t


def request_verification(user_id: int) -> str:
    """Hesaptaki e-posta adresine doğrulama bağlantısı gönderir. Dönüş: "smtp" ya da "outbox" (deneme modu)."""
    with db.session() as s:
        u = s.get(db.User, user_id)
        if not u.email:
            raise AccountError("Önce hesabına bir e-posta adresi ekle.")
        if u.email_verified_at:
            raise AccountError("E-posta adresin zaten doğrulanmış.")
        if not _mail_allowed(user_id, "verify"):
            raise AccountError("Az önce bir e-posta gönderildi. Biraz bekleyip tekrar dene.", 429)
        token = _make_token(s, u.id, "verify", u.email, timedelta(hours=VERIFY_HOURS))
        s.commit()
        to, name = u.email, _display(u)
    try:
        return mailer.send_verify(to, name, f"{mailer.site_url()}/?dogrula={token}", VERIFY_HOURS)
    except mailer.MailError as e:
        raise AccountError(str(e), 502) from e


def verify_email(token: str) -> dict:
    with db.session() as s:
        t = _find_token(s, token, "verify")
        u = s.get(db.User, t.user_id)
        if u is None or (u.email or "").lower() != t.email.lower():
            raise AccountError("Bu bağlantı eski e-posta adresin için gönderilmiş. Yeni bir bağlantı iste.", 400)
        t.used_at = u.email_verified_at = db.utcnow()
        s.commit()
        return public(u)


def request_reset(login: str, send=mailer.send_reset) -> None:
    """Şifremi unuttum. Kullanıcı adı ya da e-posta alır; hesap bulunsa da bulunmasa da sessizce döner.
    Bağlantı sadece doğrulanmış e-posta adresine gider. `send` e-postayı gönderen fonksiyondur
    (site bunu arka plana atar ki cevap süresi hesabın var olup olmadığını belli etmesin)."""
    login = (login or "").strip()
    if not login:
        raise AccountError("Kullanıcı adını ya da e-posta adresini yaz.")
    with db.session() as s:
        users = _find_login(s, login)
        jobs = []
        for u in users:
            if not (u.email and u.email_verified_at) or not _mail_allowed(u.id, "reset"):
                continue
            token = _make_token(s, u.id, "reset", u.email, timedelta(minutes=RESET_MINUTES))
            jobs.append((u.email, _display(u) + (f" (@{u.username})" if u.username else ""),
                         f"{mailer.site_url()}/?sifre-sifirla={token}"))
        s.commit()
    for to, name, link in jobs:
        send(to, name, link, RESET_MINUTES)


def check_reset(token: str) -> dict:
    with db.session() as s:
        t = _find_token(s, token, "reset")
        u = s.get(db.User, t.user_id)
        return dict(username=u.username, email=u.email)


def reset_password(token: str, new: str) -> tuple[dict, str]:
    """Bağlantıyla yeni şifre: tüm oturumlar kapanır, bu tarayıcıda yeniden giriş yapılır."""
    with db.session() as s:
        t = _find_token(s, token, "reset")
        u = s.get(db.User, t.user_id)
        _check_new_password(new or "", u.username, u.email)
        u.password_hash = hash_password(new)
        t.used_at = db.utcnow()
        s.execute(delete(db.AuthSession).where(db.AuthSession.user_id == u.id))
        s.execute(delete(db.EmailToken).where(db.EmailToken.user_id == u.id, db.EmailToken.purpose == "reset",
                                              db.EmailToken.token_hash != t.token_hash))
        _unlock(u)
        u.last_login = db.utcnow()
        session_token = _new_session(s, u.id)
        s.commit()
        return public(u), session_token


def counts(user_id: int) -> dict:
    with db.session() as s:
        n = lambda m: s.scalar(select(func.count()).select_from(m).where(m.user_id == user_id))  # noqa: E731
        return dict(watchlist=n(db.WatchItem), lists=n(db.WatchList), history=n(db.SearchHistory),
                    saved=n(db.SavedSearch))


# ---------------------------------------------------------------- arama geçmişi
# Sıralama, sütunlar ve sayfa aynı aramanın parçası sayılmaz: sadece bunlar değiştiyse yeni satır açılmaz.
_NOT_KEY = {"sort", "desc", "page", "columns", "tab", "list", "watchTag", "watchList"}


def _state_key(state: dict) -> str:
    core = {k: v for k, v in state.items() if k not in _NOT_KEY}
    lst = state.get("list") or {}
    core["_list"] = {k: lst.get(k) for k in ("league", "position")}
    core["_mode"] = state.get("tab")
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()


def _hist_item(h: db.SearchHistory) -> dict:
    return dict(id=h.id, summary=h.summary, result_count=h.result_count, state=h.state,
                created_at=_aware(h.created_at).isoformat(timespec="seconds"))


def add_history(user_id: int, state: dict, summary: str, result_count: int | None) -> dict:
    key = _state_key(state)
    with db.session() as s:
        last = s.scalar(select(db.SearchHistory).where(db.SearchHistory.user_id == user_id)
                        .order_by(db.SearchHistory.created_at.desc(), db.SearchHistory.id.desc()).limit(1))
        if last is not None and last.key == key:
            # Aynı arama art arda: yeni satır yerine son satır güncellenir
            last.created_at, last.state, last.summary, last.result_count = db.utcnow(), state, summary[:400], result_count
            h = last
        else:
            h = db.SearchHistory(user_id=user_id, key=key, summary=summary[:400], result_count=result_count,
                                 state=state, created_at=db.utcnow())
            s.add(h)
        s.flush()
        old = s.scalars(select(db.SearchHistory.id).where(db.SearchHistory.user_id == user_id)
                        .order_by(db.SearchHistory.created_at.desc(), db.SearchHistory.id.desc())
                        .offset(HISTORY_KEEP)).all()
        if old:
            s.execute(delete(db.SearchHistory).where(db.SearchHistory.id.in_(old)))
        s.commit()
        return _hist_item(h)


def history(user_id: int, limit: int = 100) -> list[dict]:
    with db.session() as s:
        rows = s.scalars(select(db.SearchHistory).where(db.SearchHistory.user_id == user_id)
                         .order_by(db.SearchHistory.created_at.desc(), db.SearchHistory.id.desc())
                         .limit(max(1, min(limit, HISTORY_KEEP)))).all()
        return [_hist_item(h) for h in rows]


def delete_history(user_id: int, item_id: int | None = None) -> int:
    with db.session() as s:
        q = delete(db.SearchHistory).where(db.SearchHistory.user_id == user_id)
        if item_id is not None:
            q = q.where(db.SearchHistory.id == item_id)
        n = s.execute(q).rowcount
        s.commit()
        return n


# ---------------------------------------------------------------- kayıtlı aramalar

def saved(user_id: int) -> list[dict]:
    with db.session() as s:
        rows = s.scalars(select(db.SavedSearch).where(db.SavedSearch.user_id == user_id)
                         .order_by(db.SavedSearch.created_at.desc(), db.SavedSearch.id.desc())).all()
        return [dict(id=r.id, name=r.name, state=r.state) for r in rows]


def save_search(user_id: int, name: str, state: dict) -> dict:
    """Aynı adla kayıt varsa üzerine yazılır."""
    name = " ".join((name or "").split())[:80]
    if not name:
        raise AccountError("Aramaya bir ad ver.")
    with db.session() as s:
        r = s.scalar(select(db.SavedSearch).where(db.SavedSearch.user_id == user_id, db.SavedSearch.name == name))
        if r is None:
            if s.scalar(select(func.count()).select_from(db.SavedSearch)
                        .where(db.SavedSearch.user_id == user_id)) >= SAVED_MAX:
                raise AccountError(f"En fazla {SAVED_MAX} kayıtlı arama tutulabiliyor; eskilerden sil.")
            r = db.SavedSearch(user_id=user_id, name=name, state=state)
            s.add(r)
        else:
            r.state = state
        r.created_at = db.utcnow()
        s.commit()
        return dict(id=r.id, name=r.name, state=r.state)


def delete_saved(user_id: int, item_id: int) -> bool:
    with db.session() as s:
        n = s.execute(delete(db.SavedSearch).where(db.SavedSearch.user_id == user_id,
                                                   db.SavedSearch.id == item_id)).rowcount
        s.commit()
        return bool(n)
