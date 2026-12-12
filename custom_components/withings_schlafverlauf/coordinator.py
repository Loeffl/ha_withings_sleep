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

from .auswertung import (
    einzelmessungen,
    ekg_aufnahmen,
    koerper_messungen,
    koerper_verlauf,
    nacht_auswerten,
    neueste_naechte,
    tagesverlauf,
    tageswerte,
)
from .const import (
    ACTIVITY_FIELDS,
    DOMAIN,
    EKG_TAGE,
    HEART_URL,
    HERZ_TAGE,
    HERZ_TYPEN,
    INTRADAY_FIELDS,
    KOERPER_TAGE,
    KOERPER_TYPEN,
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
        # Wiegungen der Waage; nach dem ersten Abruf nur noch Neues holen
        self._koerper: dict[int, dict[str, Any]] = {}
        self._koerper_stand: int | None = None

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
        for z in zusammenfassung.get("series", []):
            _LOGGER.debug(
                "getsummary: model=%r model_id=%r start=%s ende=%s modified=%s felder=%s",
                z.get("model"),
                z.get("model_id"),
                z.get("startdate"),
                z.get("enddate"),
                z.get("modified"),
                sorted((z.get("data") or {}).keys()),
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
            self._get_protokollieren(art, start, ende, serie)
            ausgewertet = nacht_auswerten(nacht, serie, start, ende)
            self._naechte[art] = ausgewertet
            # Ohne Abschnitte beim nächsten Abruf erneut fragen: Withings rechnet
            # die Details mancher Geräte erst nach dem Sync nach.
            if ausgewertet["segmente"]:
                self._nacht_kennung[art] = kennung

    @staticmethod
    def _get_protokollieren(art: str, start: int, ende: int, serie: list) -> None:
        """Debug: welche Geräte und Felder liefert Sleep v2 get für diese Nacht."""
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return
        gruppen: dict[tuple, dict[str, Any]] = {}
        for s in serie:
            schluessel = (s.get("model"), s.get("model_id"))
            g = gruppen.setdefault(
                schluessel, {"anzahl": 0, "von": None, "bis": None, "felder": set()}
            )
            g["anzahl"] += 1
            von, bis = s.get("startdate"), s.get("enddate")
            if von is not None and (g["von"] is None or int(von) < g["von"]):
                g["von"] = int(von)
            if bis is not None and (g["bis"] is None or int(bis) > g["bis"]):
                g["bis"] = int(bis)
            g["felder"].update(k for k in s if k not in ("startdate", "enddate"))
        _LOGGER.debug(
            "get %s (%s-%s): %d Abschnitte, Geräte: %s",
            art,
            start,
            ende,
            len(serie),
            {
                f"{m!r}/{mid!r}": {**g, "felder": sorted(g["felder"])}
                for (m, mid), g in gruppen.items()
            }
            or "keine",
        )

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

    def hat_waagen_recht(self) -> bool:
        """Wurde die Anmeldung schon mit Zugriff auf die Waage (user.metrics) erteilt?"""
        return "user.metrics" in str(self._session.token.get("scope", ""))

    async def _koerper_laden(self) -> None:
        """Wiegungen der letzten KOERPER_TAGE Tage, danach nur Änderungen seit dem letzten Abruf."""
        jetzt = int(time.time())
        if self._koerper_stand is None:
            zeitraum = {"startdate": jetzt - KOERPER_TAGE * 86400, "enddate": jetzt}
        else:
            zeitraum = {"lastupdate": self._koerper_stand - 600}
        offset = None
        for _ in range(20):  # Withings liefert seitenweise ("more"/"offset")
            params: dict[str, Any] = {
                "meastypes": ",".join(str(t) for t in KOERPER_TYPEN),
                "category": 1,
                **zeitraum,
            }
            if offset is not None:
                params["offset"] = offset
            antwort = await self._api(MEASURE_URL, "getmeas", params)
            self._koerper.update(
                koerper_messungen(antwort.get("measuregrps", []), KOERPER_TYPEN)
            )
            if not antwort.get("more"):
                break
            offset = antwort.get("offset")
        grenze = jetzt - KOERPER_TAGE * 86400
        self._koerper = {k: v for k, v in self._koerper.items() if v["zeit"] >= grenze}
        self._koerper_stand = jetzt

    async def _herz(self) -> dict[str, Any]:
        """EKG-Aufnahmen der Uhr (mit Puls) und Einzelmessungen Puls/VO2max.

        Beide Abrufe sind unabhängig: schlägt einer fehl (z. B. fehlende Berechtigung),
        wird nur gewarnt und der Rest läuft weiter.
        """
        jetzt = int(time.time())
        ergebnis: dict[str, Any] = {"ekg": [], "puls": [], "vo2max": []}

        try:
            antwort = await self._api(
                HEART_URL, "list", {"startdate": jetzt - EKG_TAGE * 86400, "enddate": jetzt}
            )
            serie = antwort.get("series") or []
            _LOGGER.debug("heart list: %d Aufnahmen, erste: %s", len(serie), serie[:2])
            ergebnis["ekg"] = ekg_aufnahmen(serie)
        except UpdateFailed as err:
            _LOGGER.warning("Withings: EKG-Liste nicht abrufbar: %s", err)

        try:
            antwort = await self._api(
                MEASURE_URL,
                "getmeas",
                {
                    "meastypes": ",".join(str(t) for t in HERZ_TYPEN),
                    "category": 1,
                    "startdate": jetzt - HERZ_TAGE * 86400,
                    "enddate": jetzt,
                },
            )
            gruppen = antwort.get("measuregrps") or []
            _LOGGER.debug("getmeas Puls/VO2max: %d Gruppen, erste: %s", len(gruppen), gruppen[:3])
            ergebnis.update(einzelmessungen(gruppen, HERZ_TYPEN))
        except UpdateFailed as err:
            _LOGGER.warning("Withings: Puls-/VO2max-Messungen nicht abrufbar: %s", err)

        return ergebnis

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

        koerper = alt.get("koerper")
        herz = alt.get("herz")
        if self.hat_waagen_recht():
            try:
                await self._koerper_laden()
                koerper = koerper_verlauf(self._koerper)
            except UpdateFailed as err:
                fehler.append(str(err))
            herz = await self._herz()

        if fehler and not self._naechte and not tag:
            raise UpdateFailed("; ".join(fehler))
        for meldung in fehler:
            _LOGGER.warning("Withings: %s", meldung)

        return {"naechte": dict(self._naechte), "tag": tag, "koerper": koerper, "herz": herz}
