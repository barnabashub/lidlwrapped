"""
Minimális Lidl Plus API kliens refresh tokennel.

Az API nem hivatalos (a mobilalkalmazás forgalmából visszafejtve), az
Andre0512/lidl-plus nyílt forrású projekt alapján. A bejelentkezéshez
(refresh token megszerzéséhez) az eredeti csomag CLI-jét használjuk:

    pip install "lidl-plus[auth]"
    lidl-plus --language=hu --country=HU auth

A kapott refresh tokent a LIDL_REFRESH_TOKEN környezeti változóba vagy a
data/.refresh_token fájlba tedd.
"""

from __future__ import annotations

import base64
import time
from datetime import datetime, timedelta

import requests

AUTH_API = "https://accounts.lidl.com"
TICKET_API_VERSIONS = ["v2", "v3", "v1"]  # ha az egyik megszűnik, próbáljuk a többit
TICKET_API = "https://tickets.lidlplus.com/api/{version}/{country}/tickets"
CLIENT_ID = "LidlPlusNativeClient"
TIMEOUT = 20


class LidlClient:
    def __init__(self, refresh_token: str, country: str = "HU", language: str = "hu"):
        self.refresh_token = refresh_token.strip()
        self.country = country.upper()
        self.language = language.lower()
        self._token = ""
        self._expires = datetime.min
        self._version: str | None = None
        self.session = requests.Session()

    # --- auth ---
    def _renew(self) -> None:
        secret = base64.b64encode(f"{CLIENT_ID}:secret".encode()).decode()
        resp = self.session.post(
            f"{AUTH_API}/connect/token",
            headers={"Authorization": f"Basic {secret}", "Content-Type": "application/x-www-form-urlencoded"},
            data={"refresh_token": self.refresh_token, "grant_type": "refresh_token"},
            timeout=TIMEOUT,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"Token frissítés sikertelen ({resp.status_code}): {resp.text[:300]}\n"
                "Valószínűleg lejárt a refresh token – kérj újat: lidl-plus --language=hu --country=HU auth"
            )
        data = resp.json()
        self._token = data["access_token"]
        # A Lidl minden frissítéskor új refresh tokent ad, a régi érvénytelenné válhat
        self.refresh_token = data.get("refresh_token", self.refresh_token)
        self._expires = datetime.utcnow() + timedelta(seconds=int(data.get("expires_in", 3600)) - 60)

    def _headers(self) -> dict:
        if not self._token or datetime.utcnow() >= self._expires:
            self._renew()
        return {
            "Authorization": f"Bearer {self._token}",
            "App-Version": "999.99.9",
            "Operating-System": "iOs",
            "App": "com.lidl.eci.lidl.plus",
            "Accept-Language": self.language,
        }

    def _get(self, url: str, **params) -> requests.Response:
        for attempt in range(4):
            resp = self.session.get(url, headers=self._headers(), params=params or None, timeout=TIMEOUT)
            if resp.status_code == 429 or resp.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            return resp
        return resp

    # --- tickets ---
    def _ticket_url(self, version: str) -> str:
        return TICKET_API.format(version=version, country=self.country)

    def tickets(self, max_pages: int = 1000):
        """Összes nyugta fejléce (lapozva). Generátor."""
        versions = [self._version] if self._version else TICKET_API_VERSIONS
        last_error = None
        for version in versions:
            resp = self._get(self._ticket_url(version), pageNumber=1, onlyFavorite="false")
            if resp.status_code != 200:
                last_error = f"{version}: HTTP {resp.status_code} {resp.text[:200]}"
                continue
            self._version = version
            first = resp.json()
            yield from first.get("tickets", [])
            total, size = int(first.get("totalCount", 0)), int(first.get("size", 0) or 1)
            pages = min(max_pages, (total + size - 1) // size)
            for page in range(2, pages + 1):
                r = self._get(self._ticket_url(version), pageNumber=page, onlyFavorite="false")
                r.raise_for_status()
                yield from r.json().get("tickets", [])
            return
        raise RuntimeError(f"Nem sikerült lekérni a nyugtákat. Utolsó hiba: {last_error}")

    def ticket(self, ticket_id: str) -> dict:
        versions = [self._version] if self._version else TICKET_API_VERSIONS
        for version in versions:
            resp = self._get(f"{self._ticket_url(version)}/{ticket_id}")
            if resp.status_code == 200:
                return resp.json()
        resp.raise_for_status()
        return {}
