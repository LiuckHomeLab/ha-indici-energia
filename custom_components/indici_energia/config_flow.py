"""Config flow Indici Energia: istanza singola, mesi di storico."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_MONTHS, DEFAULT_MONTHS, DOMAIN, MONTH_CHOICES


def _schema(default: int) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_MONTHS, default=default): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(value=str(m), label=f"{m} mesi")
                        for m in MONTH_CHOICES
                    ],
                    mode=selector.SelectSelectorMode.LIST,
                )
            )
        }
    )


class IndiciEnergiaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(
                title="Indici Energia",
                data={CONF_MONTHS: int(user_input[CONF_MONTHS])},
            )
        return self.async_show_form(
            step_id="user", data_schema=_schema(DEFAULT_MONTHS)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return IndiciEnergiaOptionsFlow(config_entry)


class IndiciEnergiaOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry) -> None:
        self._entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                title="", data={CONF_MONTHS: int(user_input[CONF_MONTHS])}
            )
        current = int(
            self._entry.options.get(CONF_MONTHS)
            or self._entry.data.get(CONF_MONTHS)
            or DEFAULT_MONTHS
        )
        return self.async_show_form(step_id="init", data_schema=_schema(current))
