"""Veritabanı tabloları.

Şimdilik SQLite (tek dosya: data/football_nerdy.db). Yayına geçerken
.env içindeki DATABASE_URL PostgreSQL adresiyle değiştirilir; bu dosya aynı kalır.
"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint,
    create_engine, inspect,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from fn import config


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class League(Base):
    __tablename__ = "leagues"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(60))
    tier: Mapped[int] = mapped_column(Integer)


class Season(Base):
    __tablename__ = "seasons"
    __table_args__ = (UniqueConstraint("league_id", "year"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    league_id: Mapped[int] = mapped_column(ForeignKey("leagues.id"))
    year: Mapped[int] = mapped_column(Integer)          # başlangıç yılı: 2024 = 2024/25
    label: Mapped[str] = mapped_column(String(10))      # "2024/25" veya "2024"
    league: Mapped[League] = relationship()


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    logo_url: Mapped[str | None] = mapped_column(String(300))


class Player(Base):
    __tablename__ = "players"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    first_name: Mapped[str | None] = mapped_column(String(80))
    last_name: Mapped[str | None] = mapped_column(String(80))
    birth_date: Mapped[date | None] = mapped_column(Date)
    nationality: Mapped[str | None] = mapped_column(String(60))
    height_cm: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[int | None] = mapped_column(Integer)
    photo_url: Mapped[str | None] = mapped_column(String(300))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ExternalId(Base):
    """Bir kaydın kaynaklardaki numarası: kaynak değişse de bizim id'miz aynı kalır."""
    __tablename__ = "external_ids"
    __table_args__ = (UniqueConstraint("entity", "source", "source_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(20))     # "player", "team", "league"
    source: Mapped[str] = mapped_column(String(30))     # "api_football", "sportmonks", "transfermarkt"
    source_id: Mapped[str] = mapped_column(String(40))
    internal_id: Mapped[int] = mapped_column(Integer)


class PlayerSeason(Base):
    """Oyuncunun bir sezonda bir takımdaki kaydı. Devre arası transferde iki satır olur."""
    __tablename__ = "player_seasons"
    __table_args__ = (UniqueConstraint("player_id", "season_id", "team_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"))
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    position: Mapped[str | None] = mapped_column(String(20))   # Kaleci / Defans / Orta saha / Forvet
    age: Mapped[int | None] = mapped_column(Integer)
    player: Mapped[Player] = relationship()
    season: Mapped[Season] = relationship()
    team: Mapped[Team] = relationship()


class StatDefinition(Base):
    __tablename__ = "stat_definitions"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_tr: Mapped[str] = mapped_column(String(60))
    category: Mapped[str] = mapped_column(String(30))
    unit: Mapped[str] = mapped_column(String(10))
    per90: Mapped[bool] = mapped_column()
    higher_is_better: Mapped[bool] = mapped_column()
    source: Mapped[str] = mapped_column(String(30), default="api_football")
    formula: Mapped[str | None] = mapped_column(String(200))
    positions: Mapped[str | None] = mapped_column(String(60))
    broken: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str | None] = mapped_column(String(200))


class PlayerStat(Base):
    """Asıl veri: bir oyuncu-sezon için bir istatistiğin değeri."""
    __tablename__ = "player_stats"
    __table_args__ = (UniqueConstraint("player_season_id", "stat_key", "source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    player_season_id: Mapped[int] = mapped_column(ForeignKey("player_seasons.id"), index=True)
    stat_key: Mapped[str] = mapped_column(ForeignKey("stat_definitions.key"))
    value: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(30))


class RawResponse(Base):
    """Kaynaktan gelen ham cevapların arşivi: yeniden işlemek için istek harcamayız."""
    __tablename__ = "raw_responses"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30))
    endpoint: Mapped[str] = mapped_column(String(60))
    params: Mapped[dict] = mapped_column(JSON)
    body: Mapped[dict] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    processed: Mapped[bool] = mapped_column(default=False)


class FetchJob(Base):
    """Veri çekme sırası: her satır tek bir istek (lig takım listesi ya da takımın bir sayfası)."""
    __tablename__ = "fetch_jobs"
    __table_args__ = (UniqueConstraint("source", "kind", "league_code", "season_year", "team_source_id", "page"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30))
    kind: Mapped[str] = mapped_column(String(20))   # "teams" (takım listesi) / "team_players" (takımın oyuncuları)
    league_code: Mapped[str] = mapped_column(String(8))
    team_source_id: Mapped[str] = mapped_column(String(40), default="")
    season_year: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending / done / failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(300))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class User(Base):
    """Üye hesabı. Şifre düz metin olarak tutulmaz: tuzlu PBKDF2 özeti saklanır (bkz. fn/web/accounts.py)."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Üyelik e-postayla açılır; kullanıcı adı sonradan isteğe bağlı seçilir (boş olabilir, doluysa benzersiz)
    username: Mapped[str | None] = mapped_column(String(40), unique=True)   # küçük harfle saklanır
    display_name: Mapped[str] = mapped_column(String(80), default="")
    email: Mapped[str | None] = mapped_column(String(120), index=True)       # küçük harfle saklanır
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # boşsa doğrulanmamış


class EmailToken(Base):
    """E-postayla gönderilen tek kullanımlık bağlantılar: şifre sıfırlama ("reset") ve e-posta doğrulama ("verify").
    Bağlantıdaki anahtarın kendisi değil, SHA-256 özeti saklanır."""
    __tablename__ = "email_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(10))
    email: Mapped[str] = mapped_column(String(120))          # doğrulamada: hangi adres için gönderildiği
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthSession(Base):
    """Giriş oturumu. Tarayıcıdaki çerezin kendisi değil, SHA-256 özeti saklanır."""
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WatchItem(Base):
    """İzleme listesi ve scout notları: her üyenin kendi listesi (veri çekme hattı dokunmaz).

    Oyuncu `players.id` ile tutulur: arama tablosu her güncellemede yeniden kurulsa da
    liste bozulmaz. Etiketler virgülle ayrılmış metin olarak saklanır.
    user_id = 0: üyelik sistemi gelmeden önce eklenmiş kayıtlar; ilk açılan hesaba aktarılır.
    """
    __tablename__ = "watchlist"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, default=0)
    player_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    note: Mapped[str] = mapped_column(String(4000), default="")
    rating: Mapped[int | None] = mapped_column(Integer)          # 1-5 yıldız, boş olabilir
    tags: Mapped[str] = mapped_column(String(400), default="")
    name: Mapped[str | None] = mapped_column(String(120))        # oyuncu verisi silinirse görünsün diye
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WatchList(Base):
    """Üyenin adlandırdığı izleme listeleri (ör. "Sol bek adayları"). Bir oyuncu birden çok listede olabilir;
    not, puan ve etiketler oyuncu başına tektir (WatchItem), listeler sadece gruplar."""
    __tablename__ = "watch_lists"
    __table_args__ = (UniqueConstraint("user_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WatchListItem(Base):
    __tablename__ = "watch_list_items"
    list_id: Mapped[int] = mapped_column(ForeignKey("watch_lists.id"), primary_key=True)
    player_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SearchHistory(Base):
    """Üyenin arama geçmişi: ekran durumu (state) saklanır, tıklayınca arama aynen açılır."""
    __tablename__ = "search_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    key: Mapped[str] = mapped_column(String(64))                 # aynı aramayı tekrar yazmamak için
    summary: Mapped[str] = mapped_column(String(400), default="")
    result_count: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class SavedSearch(Base):
    """Üyenin adlandırıp kaydettiği aramalar."""
    __tablename__ = "saved_searches"
    __table_args__ = (UniqueConstraint("user_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    state: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def migrate_watchlist() -> None:
    """Eski izleme listesi tablosunda (tek kullanıcı) user_id yok: kayıtlar user_id=0 ile yeni tabloya taşınır."""
    from sqlalchemy import text
    insp = inspect(engine())
    if not insp.has_table("watchlist") or "user_id" in {c["name"] for c in insp.get_columns("watchlist")}:
        return
    with engine().begin() as conn:
        conn.execute(text("ALTER TABLE watchlist RENAME TO watchlist_eski"))
    WatchItem.__table__.create(engine())
    with engine().begin() as conn:
        conn.execute(text(
            "INSERT INTO watchlist (user_id, player_id, note, rating, tags, name, created_at, updated_at) "
            "SELECT 0, player_id, COALESCE(note, ''), rating, COALESCE(tags, ''), name, "
            "COALESCE(created_at, CURRENT_TIMESTAMP), COALESCE(updated_at, CURRENT_TIMESTAMP) FROM watchlist_eski"))
        conn.execute(text("DROP TABLE watchlist_eski"))


def migrate_users() -> None:
    """Eski users tablosunu günceller (veri silinmez):
    - e-posta doğrulama sütunu eklenir,
    - kullanıcı adı zorunlu olmaktan çıkar (üyelik artık e-postayla açılıyor)."""
    from sqlalchemy import text
    from sqlalchemy.schema import CreateTable
    insp = inspect(engine())
    if not insp.has_table("users"):
        return
    cols = {c["name"]: c for c in insp.get_columns("users")}
    if "email_verified_at" not in cols:
        typ = User.__table__.c.email_verified_at.type.compile(dialect=engine().dialect)
        with engine().begin() as conn:
            conn.execute(text(f"ALTER TABLE users ADD COLUMN email_verified_at {typ}"))
    if cols["username"]["nullable"]:
        return
    if engine().dialect.name != "sqlite":
        with engine().begin() as conn:
            conn.execute(text("ALTER TABLE users ALTER COLUMN username DROP NOT NULL"))
        return
    # SQLite sütun kuralını değiştiremez: tablo yeni kuralla kurulup veriler aynen taşınır
    names = ", ".join(c.name for c in User.__table__.columns)
    with engine().begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        conn.execute(text("DROP TABLE IF EXISTS users_yeni"))
        ddl = str(CreateTable(User.__table__).compile(engine()))
        conn.execute(text(ddl.replace("CREATE TABLE users", "CREATE TABLE users_yeni", 1)))
        conn.execute(text(f"INSERT INTO users_yeni ({names}) SELECT {names} FROM users"))
        conn.execute(text("DROP TABLE users"))
        conn.execute(text("ALTER TABLE users_yeni RENAME TO users"))
        for ix in User.__table__.indexes:
            ix.create(conn, checkfirst=True)


def ensure_account_tables() -> None:
    """Üyelik tabloları (site açılırken; init_db çalışmamış eski veritabanlarında da)."""
    migrate_watchlist()
    migrate_users()
    for t in (User, AuthSession, EmailToken, WatchItem, WatchList, WatchListItem, SearchHistory, SavedSearch):
        t.__table__.create(engine(), checkfirst=True)


_engine = None


def engine():
    global _engine
    if _engine is None:
        _engine = create_engine(config.database_url())
    return _engine


def session() -> Session:
    return Session(engine())


def init_db() -> None:
    """Tabloları oluşturur, lig listesini ve istatistik kataloğunu yükler."""
    from fn.leagues import LEAGUES
    from fn.stats_catalog import STATS

    # Eski sürümden kalan sıra tablosu (kind sütunu yok) silinip yeniden kurulur; veri etkilenmez.
    insp = inspect(engine())
    if insp.has_table("fetch_jobs") and "kind" not in {c["name"] for c in insp.get_columns("fetch_jobs")}:
        FetchJob.__table__.drop(engine())
    # İstatistik kataloğu tablosu koddan üretilir; eski sürümde yeni sütunlar yoksa yeniden kurulur.
    if insp.has_table("stat_definitions") and "source" not in {
            c["name"] for c in insp.get_columns("stat_definitions")}:
        StatDefinition.__table__.drop(engine())
    migrate_watchlist()
    migrate_users()
    Base.metadata.create_all(engine())
    with session() as s:
        for lg in LEAGUES:
            row = s.query(League).filter_by(code=lg.code).one_or_none()
            if row is None:
                row = League(code=lg.code)
                s.add(row)
            row.name, row.country, row.tier = lg.name, lg.country, lg.tier
        for st in STATS:
            s.merge(StatDefinition(
                key=st.key, name_tr=st.name_tr, category=st.category, unit=st.unit,
                per90=st.per90, higher_is_better=st.higher_is_better, source=st.source,
                formula=st.formula.describe() if st.formula else None,
                positions=",".join(st.positions) if st.positions else None,
                broken=st.broken, note=st.note or None,
            ))
        s.commit()
