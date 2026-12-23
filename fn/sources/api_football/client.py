"""API-Football (api-sports.io) ile konuşan küçük istemci.

Ücretsiz plan sınırları: günde 100 istek, dakikada 10 istek.
Her istekten sonra kalan hakkı başlıklardan okur.
"""
import time

import requests

BASE_URL = "https://v3.football.api-sports.io"
MIN_SECONDS_BETWEEN_CALLS = 6.5   # dakikada 10 istek sınırının altında kal


class QuotaExhausted(Exception):
    """Günlük istek hakkı bitti."""


class ApiError(Exception):
    pass


class ApiFootballClient:
    def __init__(self, key: str, session: requests.Session | None = None):
        self.http = session or requests.Session()
        self.http.headers.update({"x-apisports-key": key})
        self._last_call = 0.0
        self.remaining_today: int | None = None

    def get(self, endpoint: str, **params) -> dict:
        wait = MIN_SECONDS_BETWEEN_CALLS - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        resp = self.http.get(f"{BASE_URL}/{endpoint}", params=params, timeout=30)
        self._last_call = time.monotonic()

        remaining = resp.headers.get("x-ratelimit-requests-remaining")
        if remaining is not None and remaining.isdigit():
            self.remaining_today = int(remaining)

        if resp.status_code == 429:
            raise QuotaExhausted("API 429 döndü (istek sınırı).")
        resp.raise_for_status()
        body = resp.json()

        errors = body.get("errors")
        if errors:
            text = str(errors)
            # "requests": günlük hak bitti, "rateLimit": dakikalık sınır. "plan" gibi diğerleri ApiError.
            if isinstance(errors, dict) and ("requests" in errors or "rateLimit" in errors):
                raise QuotaExhausted(text)
            raise ApiError(text)
        return body
