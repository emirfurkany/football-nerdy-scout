"""Üyelik: kayıt/giriş, her üyenin kendi izleme listesi, arama geçmişi ve kayıtlı aramaları."""
import pytest
from fastapi.testclient import TestClient

from tests.test_web import client  # noqa: F401  (aynı demo veritabanı)


@pytest.fixture(autouse=True)
def _fast_hash(monkeypatch, tmp_path):
    from fn.web import accounts, mailer
    monkeypatch.setattr(accounts, "PBKDF2_ROUNDS", 1000)   # testler hızlı olsun
    accounts._FAILS.clear()
    accounts._MAILS.clear()
    for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):   # testler asla gerçek e-posta göndermesin
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(mailer, "OUTBOX", tmp_path / "giden")


def signup(c, username="deniz", password="gizli-sifre-1", email=None, **extra):
    """E-postayla üye olur; username verilirse üyelikten sonra kullanıcı adı da seçer."""
    r = c.post("/api/auth/register", json={"email": email or f"{username or 'uye'}@example.com",
                                            "password": password, **extra})
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    if username:
        r = c.put("/api/auth/username", json={"username": username})
        assert r.status_code == 200, r.text
        user = r.json()["user"]
    return user


def other_client():
    from fn.web.app import app
    return TestClient(app)


def test_register_with_email_then_optional_username(client):  # noqa: F811
    assert client.get("/api/auth/me").json()["user"] is None
    r = client.post("/api/auth/register", json={"email": "Deniz@Example.com", "password": "gizli-sifre-1",
                                                "display_name": "Deniz Y."})
    u = r.json()["user"]
    assert r.status_code == 200 and u["username"] is None and u["email"] == "deniz@example.com"
    assert u["display_name"] == "Deniz Y."
    assert client.get("/api/auth/me").json()["user"]["email"] == "deniz@example.com"     # kayıt sonrası girişli
    # Aynı e-postayla ikinci üyelik açılmaz (büyük/küçük harf fark etmez)
    assert client.post("/api/auth/register", json={"email": "DENIZ@example.com", "password": "baska-sifre"}).status_code == 409
    # Kullanıcı adı yokken e-postayla giriş
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").json()["user"] is None
    assert client.post("/api/auth/login", json={"login": "deniz@example.com", "password": "yanlis-sifre"}).status_code == 401
    assert client.post("/api/auth/login", json={"login": "DENIZ@example.com", "password": "gizli-sifre-1"}).status_code == 200
    # Sonradan kullanıcı adı: e-posta ya da kullanıcı adıyla giriş
    assert client.put("/api/auth/username", json={"username": "Deniz.Scout"}).json()["user"]["username"] == "deniz.scout"
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"login": "DENIZ.scout", "password": "gizli-sifre-1"}).status_code == 200
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"login": "deniz@example.com", "password": "gizli-sifre-1"}).status_code == 200


def test_username_unique_and_optional(client):  # noqa: F811
    signup(client, "deniz")
    b = other_client()
    signup(b, None, email="ayse@example.com")
    assert b.get("/api/auth/username-check", params={"username": "DENIZ"}).json()["ok"] is False
    assert b.get("/api/auth/username-check", params={"username": "ayse"}).json()["ok"] is True
    assert b.get("/api/auth/username-check", params={"username": "a b"}).json()["ok"] is False
    assert b.put("/api/auth/username", json={"username": "Deniz"}).status_code == 409
    assert b.put("/api/auth/username", json={"username": "ab"}).status_code == 400
    assert b.put("/api/auth/username", json={"username": "ayse"}).status_code == 200
    # Kendi adını tekrar kaydetmek ya da değiştirmek serbest; kaldırınca giriş e-postayla sürer
    assert client.put("/api/auth/username", json={"username": "deniz"}).status_code == 200
    assert client.put("/api/auth/username", json={"username": None}).json()["user"]["username"] is None
    assert b.put("/api/auth/username", json={"username": "deniz"}).status_code == 200      # artık boşta
    # Kullanıcı adı yokken e-posta silinemez (giriş yolu kalmaz); başkasının e-postası alınamaz
    assert client.put("/api/auth/me", json={"email": ""}).status_code == 400
    assert client.put("/api/auth/me", json={"email": "AYSE@example.com"}).status_code == 409


def test_password_stored_hashed(client):  # noqa: F811
    signup(client)
    from fn import db
    with db.session() as s:
        u = s.query(db.User).one()
        assert "gizli-sifre-1" not in u.password_hash and u.password_hash.startswith("pbkdf2_sha256$")
        tok = s.query(db.AuthSession).one().token_hash
    assert client.cookies.get("fn_session") != tok      # çerezin kendisi saklanmıyor


def test_validation_and_lockout(client):  # noqa: F811
    bad = [{"email": "", "password": "uzun-sifre-1"}, {"email": "deniz@example.com", "password": "kisa"},
           {"email": "eposta-degil", "password": "uzun-sifre-1"},
           {"email": "deniz@example.com", "password": "deniz@example.com"}]
    for b in bad:
        assert client.post("/api/auth/register", json=b).status_code == 400
    signup(client)
    for _ in range(5):
        client.post("/api/auth/login", json={"login": "deniz", "password": "yanlis"})
    r = client.post("/api/auth/login", json={"login": "deniz", "password": "gizli-sifre-1"})
    assert r.status_code == 429 and "10 dakika" in r.json()["detail"]


def test_member_only_endpoints(client):  # noqa: F811
    for method, url in [("get", "/api/watchlist"), ("put", "/api/watchlist/1"), ("get", "/api/history"),
                        ("get", "/api/saved")]:
        kw = {"json": {}} if method == "put" else {}
        assert getattr(client, method)(url, **kw).status_code == 401
    assert client.post("/api/search", json={"season": 2024}).status_code == 200   # arama girişsiz de çalışır


def test_each_member_has_own_lists(client):  # noqa: F811
    signup(client, "deniz")
    client.put("/api/watchlist/5", json={"note": "Deniz'in notu"})
    client.put("/api/saved", json={"name": "Genç bekler", "state": {"positions": ["Defans"]}})
    client.post("/api/history", json={"state": {"tab": "filter", "age_max": 21}, "summary": "21 yaş altı",
                                      "result_count": 12})
    b = other_client()
    signup(b, "ayse")
    assert b.get("/api/watchlist").json()["items"] == []
    assert b.get("/api/saved").json()["items"] == [] and b.get("/api/history").json()["items"] == []
    b.put("/api/watchlist/5", json={"note": "Ayşe'nin notu"})
    assert client.get("/api/watchlist/5").json()["item"]["note"] == "Deniz'in notu"
    assert b.get("/api/watchlist/5").json()["item"]["note"] == "Ayşe'nin notu"
    assert client.get("/api/auth/me").json()["counts"] == {"watchlist": 1, "lists": 1, "history": 1, "saved": 1}


def test_history_dedupes_and_trims(client, monkeypatch):  # noqa: F811
    from fn.web import accounts
    monkeypatch.setattr(accounts, "HISTORY_KEEP", 3)
    signup(client)
    add = lambda st, n=1: client.post("/api/history", json={"state": st, "summary": "x", "result_count": n})  # noqa: E731
    add({"tab": "filter", "age_max": 21, "sort": "goals:top"})
    add({"tab": "filter", "age_max": 21, "sort": "minutes", "page": 2}, 7)   # sadece sıralama değişti
    items = client.get("/api/history").json()["items"]
    assert len(items) == 1 and items[0]["result_count"] == 7
    for a in (22, 23, 24):
        add({"tab": "filter", "age_max": a})
    items = client.get("/api/history").json()["items"]
    assert [i["state"]["age_max"] for i in items] == [24, 23, 22]
    assert client.delete(f"/api/history/{items[0]['id']}").json()["removed"] == 1
    assert client.delete("/api/history").json()["removed"] == 2


def test_saved_overwrite_and_delete(client):  # noqa: F811
    signup(client)
    a = client.put("/api/saved", json={"name": "Kanatlar", "state": {"v": 1}}).json()["item"]
    b = client.put("/api/saved", json={"name": " Kanatlar ", "state": {"v": 2}}).json()["item"]
    assert a["id"] == b["id"] and client.get("/api/saved").json()["items"][0]["state"] == {"v": 2}
    assert client.put("/api/saved", json={"name": " ", "state": {}}).status_code == 400
    assert client.delete(f"/api/saved/{a['id']}").json()["removed"]


def test_change_password_and_delete_account(client):  # noqa: F811
    signup(client)
    other = other_client()
    other.post("/api/auth/login", json={"login": "deniz", "password": "gizli-sifre-1"})
    assert client.post("/api/auth/password", json={"current": "yanlis", "new": "yeni-sifre-2"}).status_code == 401
    assert client.post("/api/auth/password", json={"current": "gizli-sifre-1", "new": "yeni-sifre-2"}).status_code == 200
    assert client.get("/api/auth/me").json()["user"] is not None       # bu tarayıcı açık kalır
    assert other.get("/api/auth/me").json()["user"] is None            # diğer oturumlar kapanır
    client.put("/api/watchlist/5", json={"note": "x"})
    assert client.request("DELETE", "/api/auth/me", json={"password": "yanlis"}).status_code == 401
    assert client.request("DELETE", "/api/auth/me", json={"password": "yeni-sifre-2"}).status_code == 200
    assert client.get("/api/auth/me").json()["user"] is None
    from fn import db
    with db.session() as s:
        assert s.query(db.WatchItem).count() == 0 and s.query(db.User).count() == 0


def test_old_watchlist_moves_to_first_account(tmp_path, monkeypatch):
    """Üyelikten önceki izleme listesi (user_id sütunu yok) korunur ve ilk açılan hesaba geçer."""
    from sqlalchemy import text
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'old.db'}")
    from fn import db
    db._engine = None
    with db.engine().begin() as conn:
        conn.execute(text("CREATE TABLE watchlist (player_id INTEGER PRIMARY KEY, note VARCHAR(4000), rating INTEGER, "
                          "tags VARCHAR(400), name VARCHAR(120), created_at DATETIME, updated_at DATETIME)"))
        conn.execute(text("INSERT INTO watchlist VALUES (7, 'eski not', 4, 'Yaz takibi', 'Oyuncu', NULL, NULL)"))
    db.init_db()
    from fn.web.app import app
    with TestClient(app) as c:
        signup(c, "deniz")
        item = c.get("/api/watchlist/7").json()["item"]
        assert item["note"] == "eski not" and item["rating"] == 4
        b = other_client()
        signup(b, "ayse")
        assert b.get("/api/watchlist/7").json()["item"] is None
    db._engine = None


def test_multiple_watch_lists(client):  # noqa: F811
    signup(client)
    lists = client.get("/api/lists").json()["lists"]
    assert [x["name"] for x in lists] == ["İzleme listem"]
    default = lists[0]["id"]
    # Not kaydedilen oyuncu varsayılan listeye girer
    assert client.put("/api/watchlist/5", json={"note": "iyi"}).json()["item"]["lists"] == [default]
    bek = client.post("/api/lists", json={"name": "Sol bek adayları"}).json()["list"]["id"]
    yaz = client.post("/api/lists", json={"name": "Yaz transferi"}).json()["list"]["id"]
    assert client.post("/api/lists", json={"name": "Yaz transferi"}).status_code == 409
    assert client.post("/api/lists", json={"name": "  "}).status_code == 400
    it = client.put(f"/api/lists/{bek}/players/5", json={}).json()["item"]
    assert it["lists"] == [default, bek] and it["note"] == "iyi"           # not listeler arasında ortak
    client.put(f"/api/lists/{yaz}/players/9", json={"name": "Oyuncu 9"})
    client.put("/api/watchlist/11", json={"list_id": bek})
    d = client.get(f"/api/watchlist?list_id={bek}").json()
    assert {i["player_id"] for i in d["items"]} == {5, 11}
    assert {x["name"]: x["count"] for x in d["lists"]} == {"İzleme listem": 1, "Sol bek adayları": 2, "Yaz transferi": 1}
    assert len(client.get("/api/watchlist").json()["items"]) == 3                # tümü
    # Bir listeden çıkınca başka listede kalıyorsa not kalır, hiçbir listede kalmazsa silinir
    assert client.delete(f"/api/lists/{bek}/players/5").json()["item"]["lists"] == [default]
    assert client.delete(f"/api/lists/{yaz}/players/9").json()["item"] is None
    assert client.get("/api/watchlist/9").json()["item"] is None
    assert client.put(f"/api/lists/{bek}", json={"name": "Sol bekler"}).json()["list"]["name"] == "Sol bekler"
    r = client.delete(f"/api/lists/{bek}").json()
    assert r["players_dropped"] == 1 and client.get("/api/watchlist/11").json()["item"] is None
    client.delete(f"/api/lists/{yaz}")
    assert client.delete(f"/api/lists/{default}").status_code == 400             # son liste silinmez
    # Başkasının listesine dokunulamaz
    b = other_client()
    signup(b, "ayse")
    assert b.put(f"/api/lists/{default}/players/5", json={}).status_code == 404
    assert b.get(f"/api/watchlist?list_id={default}").status_code == 404
    assert client.get("/api/auth/me").json()["counts"]["lists"] == 1


# ---------------------------------------------------------------- şifremi unuttum ve e-posta doğrulama
@pytest.fixture
def mails(monkeypatch):
    """E-postalar gönderilmez, listeye düşer."""
    from fn.web import accounts, mailer
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, html=None: sent.append((to, subject, text)) or "smtp")
    accounts._MAILS.clear()
    return sent


def _link_token(mail, key):
    import re
    return re.search(rf"\?{key}=([\w-]+)", mail[2]).group(1)


def test_email_verification(client, mails):  # noqa: F811
    u = signup(client, email="deniz@example.com")
    assert u["email_verified"] is False
    assert len(mails) == 1 and mails[0][0] == "deniz@example.com"
    token = _link_token(mails[0], "dogrula")
    # Aynı dakikada ikinci istek reddedilir
    assert client.post("/api/auth/verify/send").status_code == 429
    r = client.post("/api/auth/verify", json={"token": token})
    assert r.status_code == 200 and r.json()["user"]["email_verified"] is True
    assert client.post("/api/auth/verify", json={"token": token}).status_code == 400      # tek kullanımlık
    assert client.get("/api/auth/me").json()["user"]["email_verified"] is True
    # Adres değişince doğrulama düşer ve yeni adrese bağlantı gider
    from fn.web import accounts
    accounts._MAILS.clear()
    r = client.put("/api/auth/me", json={"email": "yeni@example.com"}).json()
    assert r["user"]["email_verified"] is False and r["verification"]["sent"] is True
    assert mails[-1][0] == "yeni@example.com"


def test_verify_link_for_old_address_is_rejected(client, mails):  # noqa: F811
    signup(client, email="eski@example.com")
    old = _link_token(mails[0], "dogrula")
    client.put("/api/auth/me", json={"email": "yeni@example.com"})
    assert client.post("/api/auth/verify", json={"token": old}).status_code == 400
    assert client.get("/api/auth/me").json()["user"]["email_verified"] is False


def _verified_user(client, mails, username="deniz", email="deniz@example.com"):
    signup(client, username, email=email)
    client.post("/api/auth/verify", json={"token": _link_token(mails[-1], "dogrula")})
    client.post("/api/auth/logout")
    mails.clear()


def test_password_reset_flow(client, mails):  # noqa: F811
    _verified_user(client, mails)
    other = other_client()
    other.post("/api/auth/login", json={"login": "deniz", "password": "gizli-sifre-1"})
    assert other.get("/api/auth/me").json()["user"] is not None

    r = client.post("/api/auth/forgot", json={"login": "DENIZ@example.com"})
    assert r.status_code == 200 and len(mails) == 1 and "@deniz" in mails[0][2]
    token = _link_token(mails[0], "sifre-sifirla")
    assert client.post("/api/auth/reset/check", json={"token": token}).json()["username"] == "deniz"
    assert client.post("/api/auth/reset", json={"token": token, "password": "kisa"}).status_code == 400
    r = client.post("/api/auth/reset", json={"token": token, "password": "yepyeni-sifre-2"})
    assert r.status_code == 200 and client.get("/api/auth/me").json()["user"]["username"] == "deniz"   # girişli
    assert other.get("/api/auth/me").json()["user"] is None                 # diğer oturumlar kapandı
    assert client.post("/api/auth/reset", json={"token": token, "password": "baska-sifre-3"}).status_code == 400
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"login": "deniz", "password": "gizli-sifre-1"}).status_code == 401
    assert client.post("/api/auth/login", json={"login": "deniz", "password": "yepyeni-sifre-2"}).status_code == 200


def test_forgot_does_not_reveal_accounts(client, mails):  # noqa: F811
    signup(client, "dogrulanmamis", email="x@example.com")          # e-posta doğrulanmamış
    signup(other_client(), "epostasiz")
    for login in ("yok-boyle-biri", "kimse@example.com", "dogrulanmamis", "epostasiz", "x@example.com"):
        r = client.post("/api/auth/forgot", json={"login": login})
        assert r.status_code == 200 and r.json()["ok"] is True
    assert [m for m in mails if "sifirla" in m[2]] == []                # hiçbirine bağlantı gitmedi


def test_reset_token_expires_and_rate_limit(client, mails):  # noqa: F811
    _verified_user(client, mails)
    client.post("/api/auth/forgot", json={"login": "deniz"})
    client.post("/api/auth/forgot", json={"login": "deniz"})              # 1 dakika dolmadan: gönderilmez
    assert len(mails) == 1
    token = _link_token(mails[0], "sifre-sifirla")
    from datetime import timedelta
    from fn import db
    with db.session() as s:
        t = s.query(db.EmailToken).filter_by(purpose="reset").one()
        t.expires_at = db.utcnow() - timedelta(minutes=1)
        s.commit()
    r = client.post("/api/auth/reset", json={"token": token, "password": "yepyeni-sifre-2"})
    assert r.status_code == 400 and "süresi" in r.json()["detail"]


def test_outbox_mode_without_smtp(client, monkeypatch, tmp_path):  # noqa: F811
    from fn.web import accounts, mailer
    for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(mailer, "OUTBOX", tmp_path)
    accounts._MAILS.clear()
    r = client.post("/api/auth/register", json={"email": "deniz@example.com", "password": "gizli-sifre-1"}).json()
    assert r["verification"] == {"sent": True, "mode": "outbox"}
    files = list(tmp_path.glob("*.eml"))
    assert len(files) == 1 and b"dogrula=" in files[0].read_bytes()
