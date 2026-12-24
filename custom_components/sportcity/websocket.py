"""Commands for the widget's class list."""

from __future__ import annotations

from datetime import date
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .api import SportCityError
from .const import CONF_VENUES, DOMAIN
from .coordinator import SportCityCoordinator


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Make the commands known."""
    for command in (ws_venues, ws_classes, ws_recommend, ws_watch):
        websocket_api.async_register_command(hass, command)


def _coordinator(hass: HomeAssistant) -> SportCityCoordinator:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise HomeAssistantError("SportCity is not running")
    return entries[0].runtime_data


def _day(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as err:
        raise vol.Invalid("not a date") from err


@websocket_api.websocket_command({vol.Required("type"): "sportcity/venues"})
@websocket_api.async_response
async def ws_venues(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """The chosen clubs."""
    try:
        coordinator = _coordinator(hass)
        names = await coordinator.async_venues()
    except (SportCityError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    chosen = coordinator.config_entry.data[CONF_VENUES]
    connection.send_result(msg["id"], [{"id": i, "name": names.get(i, "")} for i in chosen])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "sportcity/classes",
        vol.Required("venue_id"): str,
        vol.Required("day"): _day,
    }
)
@websocket_api.async_response
async def ws_classes(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """The classes of one club on one day."""
    try:
        coordinator = _coordinator(hass)
        if msg["venue_id"] not in coordinator.config_entry.data[CONF_VENUES]:
            raise HomeAssistantError("Unknown club")
        classes = await coordinator.async_classes(msg["venue_id"], msg["day"])
    except (SportCityError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    try:
        clashes = await coordinator.async_clashes(classes)
    except HomeAssistantError:  # the list is useful without this too
        clashes = {}
    connection.send_result(
        msg["id"],
        [
            {
                "id": c.id,
                "name": c.name,
                "start": c.start.isoformat(),
                "end": c.end.isoformat(),
                "status": c.status,
                "spots": c.spots,
                "capacity": c.capacity,
                "instructor": c.instructor,
                "room": c.room,
                "clash": clashes.get(c.id),
            }
            for c in sorted(classes, key=lambda c: c.start)
            if c.in_club
        ],
    )


@websocket_api.websocket_command({vol.Required("type"): "sportcity/recommend"})
@websocket_api.async_response
async def ws_recommend(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Classes in the coming days that fit your calendar."""
    try:
        picks = await _coordinator(hass).async_recommend()
    except (SportCityError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(
        msg["id"],
        [
            {
                "name": pick.classes[0].name,
                "start": pick.start.isoformat(),
                "end": pick.classes[0].end.isoformat(),
                "venues": [
                    {"name": c.venue_name, "instructor": c.instructor, "room": c.room}
                    for c in pick.classes
                ],
                "spots": max(c.spots or 0 for c in pick.classes),
                "done": pick.done,
            }
            for pick in picks
        ],
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "sportcity/watch",
        vol.Required("class_id"): str,
        vol.Required("venue_id"): str,
        vol.Required("day"): _day,
        vol.Required("on"): bool,
    }
)
@websocket_api.async_response
async def ws_watch(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Start or stop watching a full class."""
    try:
        coordinator = _coordinator(hass)
        if msg["on"] and msg["venue_id"] not in coordinator.config_entry.data[CONF_VENUES]:
            raise HomeAssistantError("Unknown club")
        await coordinator.async_watch(msg["class_id"], msg["venue_id"], msg["day"], msg["on"])
    except (SportCityError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])
