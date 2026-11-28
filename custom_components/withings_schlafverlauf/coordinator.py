"""Abruf der letzten Nacht von Withings."""

from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, PHASEN, SLEEP_URL

_LOGGER = logging.getLogger(__name__)


class SchlafCoordinator(DataUpdateCoordinator[dict[str, Any] | None]):
    """Holt alle 30 Minuten die letzte aufgezeichnete Nacht."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        session: config_entry_oauth2_flow.OAuth2Session,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=30),
        )
        self._session = session

    async def _api(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        await self._session.async_ensure_token_valid()
        token = self._session.token["access_token"]
        resp = await async_get_clientsession(self.hass).post(
            SLEEP_URL,
            data={"action": action, **params},
            headers={"Authorization": f"Bearer {token}"},
        )
        antwort = await resp.json(content_type=None)
        status = antwort.get("status")
        if status == 401:
            raise ConfigEntryAuthFailed("Withings-Anmeldung abgelaufen")
        if status != 0:
            raise UpdateFailed(f"Withings-Fehler {status}: {antwort.get('error', '')}")
        return antwort.get("body", {})

    async def _async_update_data(self) -> dict[str, Any] | None:
        jetzt = int(time.time())
        zusammenfassung = await self._api(
            "getsummary",
            {
                "lastupdate": jetzt - 3 * 86400,
                "data_fields": "total_sleep_time,total_timeinbed,sleep_score",
            },
        )
        naechte = zusammenfassung.get("series", [])
        if not naechte:
            return self.data  # nichts Neues: alten Stand behalten

        nacht = max(naechte, key=lambda n: n["enddate"])
        start, ende = int(nacht["startdate"]), int(nacht["enddate"])
        if ende - start > 86400:  # Withings erlaubt maximal 24 h pro Abfrage
            start = ende - 86400

        verlauf = await self._api("get", {"startdate": start, "enddate": ende})
        segmente = []
        minuten: dict[str, int] = {}
        for s in sorted(verlauf.get("series", []), key=lambda s: s["startdate"]):
            phase = PHASEN.get(s.get("state"), "unbekannt")
            von, bis = int(s["startdate"]), int(s["enddate"])
            segmente.append({"von": von, "bis": bis, "phase": phase})
            minuten[phase] = minuten.get(phase, 0) + round((bis - von) / 60)

        return {
            "start": start,
            "ende": ende,
            "segmente": segmente,
            "minuten": minuten,
            "schlafwert": (nacht.get("data") or {}).get("sleep_score"),
        }
