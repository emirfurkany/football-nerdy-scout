"""Ayarlar: .env dosyasından okunur."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///data/football_nerdy.db")
    # Göreli SQLite yolunu proje klasörüne bağla, betik nereden çalışırsa çalışsın.
    prefix = "sqlite:///"
    if url.startswith(prefix) and not os.path.isabs(url[len(prefix):]):
        path = ROOT / url[len(prefix):]
        path.parent.mkdir(parents=True, exist_ok=True)
        url = prefix + path.as_posix()
    return url


def api_football_key() -> str:
    key = os.getenv("API_FOOTBALL_KEY", "").strip()
    if not key or key == "buraya_anahtarini_yaz":
        raise SystemExit(
            "API anahtarı bulunamadı. .env dosyasına API_FOOTBALL_KEY=... satırını yaz."
        )
    return key


def daily_request_budget() -> int:
    return int(os.getenv("DAILY_REQUEST_BUDGET", "95"))
