"""Abruf von Schlaf (Matte und Uhr) und Tagesverlauf (Uhr) bei Withings."""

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
from homeassistant.util import dt as dt_util

from .auswertung import nacht_auswerten, neueste_naechte, tagesverlauf, tageswerte
from .const import (
    ACTIVITY_FIELDS,
    DOMAIN,
    INTRADAY_FIELDS,
    MEASURE_URL,
    NIGHT_FIELDS,
    SLEEP_URL,
    SUMMARY_FIELDS,
)

_LOGGER = logging.getLogger(__name__)


class SchlafCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Holt alle 15 Minuten die letzten Nächte und den heutigen Tagesverlauf."""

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
            update_interval=timedelta(minutes=15),
        )
        self._session = session
        # Merkt sich je Gerät die zuletzt ausgewertete Nacht (spart Abfragen)
        self._naechte: dict[str, dict[str, Any]] = {}
        self._nacht_kennung: dict[str, tuple] = {}

    async def _api(self, url: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
        await self._session.async_ensure_token_valid()
        token = self._session.token["access_token"]
        resp = await async_get_clientsession(self.hass).post(
            url,
            data={"action": action, **params},
            headers={"Authorization": f"Bearer {token}"},
        )
        antwort = await resp.json(content_type=None)
        status = antwort.get("status")
        if status == 401:
            raise ConfigEntryAuthFailed("Withings-Anmeldung abgelaufen")
        if status != 0:
            raise UpdateFailed(
                f"Withings-Fehler {status} bei {action}: {antwort.get('error', '')}"
            )
        return antwort.get("body", {})

    async def _schlaf(self) -> None:
        """Neueste Nacht je Gerät; Verlauf nur neu laden, wenn sich die Nacht geändert hat."""
        jetzt = int(time.time())
        zusammenfassung = await self._api(
            SLEEP_URL,
            "getsummary",
            {"lastupdate": jetzt - 3 * 86400, "data_fields": SUMMARY_FIELDS},
        )
        for art, nacht in neueste_naechte(zusammenfassung.get("series", [])).items():
            kennung = (nacht.get("startdate"), nacht.get("enddate"), nacht.get("modified"))
            if self._nacht_kennung.get(art) == kennung:
                continue
            start, ende = int(nacht["startdate"]), int(nacht["enddate"])
            if ende - start > 86400:  # Withings liefert maximal 24 h pro Abfrage
                start = ende - 86400
            verlauf = await self._api(
                SLEEP_URL,
                "get",
                {"startdate": start, "enddate": ende, "data_fields": NIGHT_FIELDS},
            )
            serie = verlauf.get("series", [])
            if isinstance(serie, dict):
                serie = list(serie.values())
            self._naechte[art] = nacht_auswerten(nacht, serie, start, ende)
            self._nacht_kennung[art] = kennung

    async def _tag(self) -> dict[str, Any]:
        """Heutiger Tagesverlauf (Puls, SpO2, HRV, Schritte) und Tageswerte (Pulszonen)."""
        mitternacht = dt_util.start_of_local_day()
        datum = mitternacht.date().isoformat()
        intraday = await self._api(
            MEASURE_URL,
            "getintradayactivity",
            {
                "startdate": int(mitternacht.timestamp()),
                "enddate": int(time.time()),
                "data_fields": INTRADAY_FIELDS,
            },
        )
        serie = intraday.get("series") or {}
        if not isinstance(serie, dict):
            serie = {}
        tag = tagesverlauf(serie, dt_util.get_default_time_zone())

        aktivitaet = await self._api(
            MEASURE_URL,
            "getactivity",
            {"startdateymd": datum, "enddateymd": datum, "data_fields": ACTIVITY_FIELDS},
        )
        tag["tageswerte"] = tageswerte(aktivitaet.get("activities", []), datum)
        tag["datum"] = datum
        return tag

    async def _async_update_data(self) -> dict[str, Any]:
        alt = self.data or {}
        fehler: list[str] = []

        try:
            await self._schlaf()
        except UpdateFailed as err:
            fehler.append(str(err))

        try:
            tag = await self._tag()
        except UpdateFailed as err:
            fehler.append(str(err))
            tag = alt.get("tag")

        if fehler and not self._naechte and not tag:
            raise UpdateFailed("; ".join(fehler))
        for meldung in fehler:
            _LOGGER.warning("Withings: %s", meldung)

        return {"naechte": dict(self._naechte), "tag": tag}
