"""Sensoren: Schlafverlauf je Gerät (Matte, Uhr) und Tagesverlauf der Uhr."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .auswertung import MATTE, UHR
from .coordinator import SchlafCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities(
        [
            # Matte behält die bisherige ID -> sensor.withings_schlafverlauf bleibt
            SchlafverlaufSensor(c, entry, MATTE, "schlafverlauf", "Withings Schlafverlauf Matte"),
            SchlafverlaufSensor(c, entry, UHR, "schlafverlauf_uhr", "Withings Schlafverlauf Uhr"),
            TagesSensor(c, entry, "puls", "puls_heute", "Withings Puls heute", "bpm", "mdi:heart-pulse"),
            TagesSensor(c, entry, "spo2", "blutsauerstoff_heute", "Withings Blutsauerstoff heute", PERCENTAGE, "mdi:water-percent"),
            TagesSensor(c, entry, "hrv", "hrv_heute", "Withings HRV heute", UnitOfTime.MILLISECONDS, "mdi:heart-flash"),
            SchritteSensor(c, entry),
        ]
    )


def _iso(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None


class SchlafverlaufSensor(CoordinatorEntity[SchlafCoordinator], SensorEntity):
    """Zustand = Aufstehzeit der letzten Nacht dieses Geräts, Verlauf in den Attributen."""

    _attr_icon = "mdi:chart-timeline-variant"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    # Lange Listen nicht in die Datenbank schreiben (nur aktueller Stand)
    _unrecorded_attributes = frozenset(
        {"segmente", "zusammenfassung", "puls", "atmung", "schnarchen", "hrv"}
    )

    def __init__(
        self, coordinator: SchlafCoordinator, entry: ConfigEntry, art: str, schluessel: str, name: str
    ) -> None:
        super().__init__(coordinator)
        self._art = art
        self._attr_name = name
        self._attr_unique_id = f"{entry.unique_id}_{schluessel}"

    def _nacht(self) -> dict[str, Any] | None:
        return ((self.coordinator.data or {}).get("naechte") or {}).get(self._art)

    @property
    def native_value(self) -> datetime | None:
        d = self._nacht()
        return datetime.fromtimestamp(d["ende"], tz=timezone.utc) if d else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self._nacht()
        if not d:
            return {}
        return {
            "geraet": d["geraet"],
            "model_id": d["model_id"],
            "im_bett_ab": _iso(d["start"]),
            "aufgestanden": _iso(d["ende"]),
            "minuten": d["minuten"],
            "schlafwert": d["schlafwert"],
            "segmente": d["segmente"],
            "zusammenfassung": d["zusammenfassung"],
            "puls": d["puls"],
            "atmung": d["atmung"],
            "schnarchen": d["schnarchen"],
            "hrv": d["hrv"],
        }


class _TagBasis(CoordinatorEntity[SchlafCoordinator], SensorEntity):
    """Gemeinsames für die Tagessensoren: nur Werte von heute."""

    _unrecorded_attributes = frozenset({"verlauf", "stunden"})

    def _tag(self) -> dict[str, Any] | None:
        tag = (self.coordinator.data or {}).get("tag")
        if not tag or tag.get("datum") != dt_util.start_of_local_day().date().isoformat():
            return None
        return tag


class TagesSensor(_TagBasis):
    """Letzter Messwert von heute; Verlauf und Kennzahlen in den Attributen."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: SchlafCoordinator,
        entry: ConfigEntry,
        feld: str,
        schluessel: str,
        name: str,
        einheit: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._feld = feld
        self._attr_name = name
        self._attr_unique_id = f"{entry.unique_id}_{schluessel}"
        self._attr_native_unit_of_measurement = einheit
        self._attr_icon = icon

    def _werte(self) -> dict[str, Any] | None:
        tag = self._tag()
        return tag.get(self._feld) if tag else None

    @property
    def native_value(self) -> float | None:
        w = self._werte()
        return w["letzter"][1] if w else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        w = self._werte()
        if not w:
            return {}
        attribute = {
            "zeit": _iso(w["letzter"][0]),
            "min": w["min"],
            "max": w["max"],
            "mittel": w["mittel"],
            "verlauf": w["verlauf"],
        }
        if self._feld == "puls":
            attribute["tageswerte"] = (self._tag() or {}).get("tageswerte") or {}
        return attribute


class SchritteSensor(_TagBasis):
    """Schritte der Uhr heute; Schritte pro Stunde in den Attributen."""

    _attr_icon = "mdi:walk"
    _attr_native_unit_of_measurement = "steps"

    def __init__(self, coordinator: SchlafCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_name = "Withings Schritte pro Stunde"
        self._attr_unique_id = f"{entry.unique_id}_schritte_pro_stunde"

    @property
    def native_value(self) -> int | None:
        tag = self._tag()
        return tag["schritte"]["summe"] if tag else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tag = self._tag()
        return {"stunden": tag["schritte"]["stunden"]} if tag else {}
