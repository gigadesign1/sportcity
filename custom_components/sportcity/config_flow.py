"""Settings screens."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import SportCityApi, SportCityError
from .const import (
    CALENDAR_SYNC,
    CONF_BUSY,
    CONF_MARGIN,
    CONF_SOURCE,
    CONF_TARGET,
    CONF_VENUES,
    DEFAULT_MARGIN,
    DOMAIN,
)


class SportCityFlow(ConfigFlow, domain=DOMAIN):
    """Choose the calendars and clubs."""

    VERSION = 1

    async def _form(self, step: str, given: dict[str, Any], user_input: dict[str, Any] | None):  # noqa: ANN202
        """Show the form, or return the checked answers."""
        hub = self.hass.data.get(CALENDAR_SYNC)
        if hub is None:
            return self.async_abort(reason="no_calendar_sync")
        errors = {}
        if user_input is not None:
            if user_input[CONF_SOURCE] == user_input[CONF_TARGET]:
                errors["base"] = "same_calendar"
            elif not user_input[CONF_VENUES]:
                errors["base"] = "no_clubs"
            else:
                return user_input
            given = user_input
        try:
            session = async_get_clientsession(self.hass)
            venues = await SportCityApi(session, uuid4().hex).venues()
        except SportCityError:
            return self.async_abort(reason="cannot_connect")
        names = sorted(hub.names.values())
        calendar = SelectSelector(
            SelectSelectorConfig(options=names, mode=SelectSelectorMode.DROPDOWN)
        )
        busy = SelectSelector(
            SelectSelectorConfig(options=names, multiple=True, mode=SelectSelectorMode.LIST)
        )
        margin = NumberSelector(
            NumberSelectorConfig(
                min=0, max=120, step=5, unit_of_measurement="min", mode=NumberSelectorMode.BOX
            )
        )
        clubs = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=i, label=n)
                    for i, n in sorted(venues.items(), key=lambda v: v[1])
                ],
                multiple=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )

        def default(key: str) -> Any:
            return given.get(key, vol.UNDEFINED)

        schema = vol.Schema(
            {
                vol.Required(CONF_SOURCE, default=default(CONF_SOURCE)): calendar,
                vol.Required(CONF_TARGET, default=default(CONF_TARGET)): calendar,
                vol.Required(CONF_VENUES, default=default(CONF_VENUES)): clubs,
                vol.Optional(CONF_BUSY, default=given.get(CONF_BUSY, names)): busy,
                vol.Required(CONF_MARGIN, default=given.get(CONF_MARGIN, DEFAULT_MARGIN)): margin,
            }
        )
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """First setup."""
        result = await self._form("user", {}, user_input)
        if result is user_input and user_input is not None:
            return self.async_create_entry(title="SportCity", data=user_input)
        return result

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the choices later."""
        entry = self._get_reconfigure_entry()
        result = await self._form("reconfigure", dict(entry.data), user_input)
        if result is user_input and user_input is not None:
            return self.async_update_reload_and_abort(entry, data=user_input)
        return result
