"""Config flow Indici Energia: istanza singola, mesi e confronto bolletta."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .compare import merge_config
from .const import (
    CONF_BILLY_ENTITY,
    CONF_CONSUMO_GAS,
    CONF_CONSUMO_LUCE,
    CONF_MONTHS,
    CONF_NOTIFY,
    CONF_PREZZO_GAS,
    CONF_PREZZO_LUCE,
    CONF_QUOTA_GAS,
    CONF_QUOTA_IND_GAS,
    CONF_QUOTA_IND_LUCE,
    CONF_QUOTA_LUCE,
    CONF_SPREAD_GAS,
    CONF_SPREAD_LUCE,
    DEFAULT_CONSUMO_GAS,
    DEFAULT_CONSUMO_LUCE,
    DEFAULT_MONTHS,
    DEFAULT_SPREAD_GAS,
    DEFAULT_SPREAD_LUCE,
    DOMAIN,
    MONTH_CHOICES,
    OPTIONAL_KEYS,
)

_NUM = lambda unit, step=0.001, maxv=10: selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0, max=maxv, step=step, unit_of_measurement=unit,
        mode=selector.NumberSelectorMode.BOX,
    )
)


def _schema(current: dict) -> vol.Schema:
    def opt(key, sel):
        marker = vol.Optional(key)
        if current.get(key) is not None:
            marker = vol.Optional(
                key, description={"suggested_value": current[key]}
            )
        return marker, sel

    fields = {
        vol.Required(
            CONF_MONTHS, default=str(current.get(CONF_MONTHS) or DEFAULT_MONTHS)
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=str(m), label=f"{m} mesi")
                    for m in MONTH_CHOICES
                ],
                mode=selector.SelectSelectorMode.LIST,
            )
        )
    }
    for key, sel in [
        (CONF_PREZZO_LUCE, _NUM("€/kWh", 0.0001, 2)),
        (CONF_QUOTA_LUCE, _NUM("€/mese", 0.5, 100)),
        (CONF_QUOTA_IND_LUCE, _NUM("€/mese", 0.5, 100)),
        (CONF_PREZZO_GAS, _NUM("€/Smc", 0.0001, 5)),
        (CONF_QUOTA_GAS, _NUM("€/mese", 0.5, 100)),
        (CONF_QUOTA_IND_GAS, _NUM("€/mese", 0.5, 100)),
        (CONF_BILLY_ENTITY, selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor"))),
        (CONF_NOTIFY, selector.TextSelector()),
    ]:
        marker, s = opt(key, sel)
        fields[marker] = s
    for key, default, unit, step, maxv in [
        (CONF_CONSUMO_LUCE, DEFAULT_CONSUMO_LUCE, "kWh/mese", 10, 5000),
        (CONF_SPREAD_LUCE, DEFAULT_SPREAD_LUCE, "€/kWh", 0.001, 1),
        (CONF_CONSUMO_GAS, DEFAULT_CONSUMO_GAS, "Smc/mese", 5, 2000),
        (CONF_SPREAD_GAS, DEFAULT_SPREAD_GAS, "€/Smc", 0.001, 1),
    ]:
        fields[vol.Required(
            key, default=current.get(key, default)
        )] = _NUM(unit, step, maxv)
    return vol.Schema(fields)


def _clean(user_input: dict) -> dict:
    """Valori da salvare: opzionali assenti = None esplicito (cancellati)."""
    data = {CONF_MONTHS: int(user_input[CONF_MONTHS])}
    for key in OPTIONAL_KEYS:
        value = user_input.get(key)
        data[key] = value if value not in ("", None) else None
    for key in (CONF_CONSUMO_LUCE, CONF_SPREAD_LUCE,
                CONF_CONSUMO_GAS, CONF_SPREAD_GAS):
        if user_input.get(key) is not None:
            data[key] = float(user_input[key])
    return data


class IndiciEnergiaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(
                title="Indici Energia", data=_clean(user_input)
            )
        return self.async_show_form(
            step_id="user", data_schema=_schema({})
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
            return self.async_create_entry(title="", data=_clean(user_input))
        current = merge_config(self._entry.data, self._entry.options)
        return self.async_show_form(
            step_id="init", data_schema=_schema(current)
        )
