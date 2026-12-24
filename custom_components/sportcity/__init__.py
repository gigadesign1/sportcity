"""SportCity: bookings, free spots and canceled classes."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CALENDAR_SYNC, CALENDAR_SYNC_CHANGED, CARD_URL, DOMAIN
from .coordinator import SportCityCoordinator
from .websocket import async_register_commands

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type SportCityEntry = ConfigEntry[SportCityCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the widget and its commands."""
    path = Path(__file__).parent / "frontend" / "sportcity-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), False)])
    async_register_commands(hass)
    return True


async def _load_card(hass: HomeAssistant) -> None:
    """Load the widget on every dashboard, as a resource where Home Assistant keeps those."""
    url = f"{CARD_URL}?v={(await async_get_integration(hass, DOMAIN)).version}"
    resources = getattr(hass.data.get("lovelace"), "resources", None)
    if getattr(resources, "store", None) is None:  # resources are kept in YAML
        add_extra_js_url(hass, url)
        return
    if not resources.loaded:
        await resources.async_load()
        resources.loaded = True
    for item in resources.async_items():
        if item["url"].split("?")[0] == CARD_URL:
            if item["url"] != url:
                await resources.async_update_item(item["id"], {"url": url})
            return
    await resources.async_create_item({"res_type": "module", "url": url})


async def async_setup_entry(hass: HomeAssistant, entry: SportCityEntry) -> bool:
    """Start checking."""
    if hass.data.get(CALENDAR_SYNC) is None:
        raise ConfigEntryNotReady("Set up the Calendar Sync integration first")
    coordinator = SportCityCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    try:
        await _load_card(hass)
    except Exception:  # noqa: BLE001 - the calendar must work without the widget too
        _LOGGER.exception("The SportCity widget could not be loaded")
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def calendar_changed() -> None:
        entry.async_create_background_task(
            hass, coordinator.async_request_refresh(), "sportcity calendar changed"
        )

    entry.async_on_unload(async_dispatcher_connect(hass, CALENDAR_SYNC_CHANGED, calendar_changed))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SportCityEntry) -> bool:
    """Stop checking."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
