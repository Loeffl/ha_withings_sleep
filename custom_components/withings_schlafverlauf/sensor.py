"""Sensor mit dem Schlafverlauf der letzten Nacht."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import SchlafCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([SchlafverlaufSensor(entry.runtime_data, entry)])


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


class SchlafverlaufSensor(CoordinatorEntity[SchlafCoordinator], SensorEntity):
    """Zustand = Aufwachzeit der letzten Nacht, Verlauf in den Attributen."""

    _attr_name = "Withings Schlafverlauf"
    _attr_icon = "mdi:chart-timeline-variant"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: SchlafCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.unique_id}_schlafverlauf"

    @property
    def native_value(self) -> datetime | None:
        d = self.coordinator.data
        return datetime.fromtimestamp(d["ende"], tz=timezone.utc) if d else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data
        if not d:
            return {}
        return {
            "im_bett_ab": _iso(d["start"]),
            "aufgestanden": _iso(d["ende"]),
            "minuten": d["minuten"],
            "schlafwert": d["schlafwert"],
            "segmente": d["segmente"],
        }
