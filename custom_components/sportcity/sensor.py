"""The next class as a sensor. The widget reads its attributes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_VENUES, DOMAIN
from .coordinator import Shown, SportCityCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensor."""
    async_add_entities([NextClass(entry.runtime_data)])


def _shown(one: Shown) -> dict[str, Any]:
    booking, found = one.booking, one.gym_class
    out = {
        "id": booking.lesson_id,
        "name": booking.name or (found.name if found else ""),
        "start": booking.start.isoformat(),
        "end": booking.end.isoformat() if booking.end else None,
        "location": booking.location,
        "venue": None,
        "status": None,
    }
    if found:
        out |= {
            "venue": found.venue_name,
            "status": found.status,
            "spots": found.spots,
            "capacity": found.capacity,
            "instructor": found.instructor,
            "room": found.room,
        }
    return out


class NextClass(CoordinatorEntity[SportCityCoordinator], SensorEntity):
    """Start of the next booked class."""

    _attr_has_entity_name = True
    _attr_translation_key = "next_class"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"bookings", "venues", "watched"})

    def __init__(self, coordinator: SportCityCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_next_class"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="SportCity",
            manufacturer="SportCity",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> datetime | None:
        """When the next class starts."""
        bookings = self.coordinator.data.bookings
        return bookings[0].booking.start if bookings else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Everything the widget needs."""
        data = self.coordinator.data
        return {
            "bookings": [_shown(b) for b in data.bookings],
            "schedule_ok": data.schedule_ok,
            "venues": self.coordinator.config_entry.data[CONF_VENUES],
            "watched": sorted(self.coordinator.watched),
        }
