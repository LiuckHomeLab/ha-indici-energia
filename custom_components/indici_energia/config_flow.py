"""Config flow Indici Energia: istanza singola, mesi e confronto bolletta."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .compare import merge_config
from .const import (
    CONF_ANTICIPO_SCADENZA,
    CONF_CAP,
    CONF_COMUNE,
    CONF_CONSUMO_ANNUO_GAS,
    CONF_CONSUMO_ANNUO_LUCE,
    CONF_CONSUMO_GAS,
    CONF_CONSUMO_GAS_ENTITY,
    CONF_CONSUMO_LUCE,
    CONF_CONSUMO_LUCE_ENTITY,
    CONF_DURATA_AVVIO,
    CONF_MONTHS,
    CONF_NOTIFY,
    CONF_ORE_CONFRONTO_AVVIO,
    CONF_PENALE_GAS,
    CONF_PENALE_LUCE,
    CONF_POTENZA_AVVIO,
    CONF_PREZZO_GAS,
    CONF_PREZZO_LUCE,
    CONF_QUOTA_GAS,
    CONF_QUOTA_IND_GAS,
    CONF_QUOTA_IND_LUCE,
    CONF_QUOTA_LUCE,
    CONF_PROPOSTE_ATTIVE,
    CONF_SCADENZA_ALT_GAS,
    CONF_SCADENZA_ALT_LUCE,
    CONF_SCADENZA_GAS,
    CONF_SCADENZA_LUCE,
    CONF_SOGLIA_PROPOSTE,
    CONF_SPREAD_GAS,
    CONF_SPREAD_LUCE,
    CONF_TIPO_PROPOSTE,
    CONF_TIPO_TARIFFA_GAS,
    CONF_TIPO_TARIFFA_LUCE,
    DEFAULT_ANTICIPO_SCADENZA,
    DEFAULT_PROPOSTE_ATTIVE,
    DEFAULT_SOGLIA_PROPOSTE,
    DEFAULT_TIPO_PROPOSTE,
    DEFAULT_ORE_CONFRONTO_AVVIO,
    DEFAULT_MONTHS,
    DOMAIN,
    MONTH_CHOICES,
    PROPOSTE_FISSE,
    PROPOSTE_INDICIZZATE,
    PROPOSTE_TUTTE,
    TARIFFA_FISSA,
    TARIFFA_INDICIZZATA,
    OPTIONAL_KEYS,
)

# step "any": prezzi/spread con 4+ decimali (es. 0,1496 €/kWh).
_NUM = lambda unit, step="any", maxv=10: selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0, max=maxv, step=step, unit_of_measurement=unit,
        mode=selector.NumberSelectorMode.BOX,
    )
)
_ENTITY = lambda: selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor")
)
_TIPO = lambda index_name: selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            selector.SelectOptionDict(value=TARIFFA_FISSA, label="Fissa"),
            selector.SelectOptionDict(
                value=TARIFFA_INDICIZZATA,
                label=f"Indicizzata ({index_name} + spread)",
            ),
        ],
        mode=selector.SelectSelectorMode.DROPDOWN,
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
    # Tutti opzionali e senza default inventati: svuotare cancella davvero.
    for key, sel in [
        (CONF_PREZZO_LUCE, _NUM("€/kWh", "any", 2)),
        (CONF_QUOTA_LUCE, _NUM("€/mese", "any", 100)),
        (CONF_QUOTA_IND_LUCE, _NUM("€/mese", "any", 100)),
        (CONF_SCADENZA_LUCE, selector.DateSelector()),
        (CONF_CONSUMO_LUCE_ENTITY, _ENTITY()),
        (CONF_CONSUMO_LUCE, _NUM("kWh/mese", "any", 10000)),
        (CONF_SPREAD_LUCE, _NUM("€/kWh", "any", 1)),
        (CONF_TIPO_TARIFFA_LUCE, selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(
                        value=TARIFFA_FISSA, label="Fissa"
                    ),
                    selector.SelectOptionDict(
                        value=TARIFFA_INDICIZZATA,
                        label="Indicizzata (PUN + spread)",
                    ),
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )),
        (CONF_SCADENZA_ALT_LUCE, selector.DateSelector()),
        (CONF_CONSUMO_ANNUO_LUCE, _NUM("kWh/anno", "any", 100000)),
        (CONF_PENALE_LUCE, _NUM("€", "any", 10000)),
        (CONF_POTENZA_AVVIO, _NUM("W", "any", 20000)),
        (CONF_DURATA_AVVIO, _NUM("minuti", "any", 1440)),
        (CONF_PREZZO_GAS, _NUM("€/Smc", "any", 5)),
        (CONF_QUOTA_GAS, _NUM("€/mese", "any", 100)),
        (CONF_QUOTA_IND_GAS, _NUM("€/mese", "any", 100)),
        (CONF_SCADENZA_GAS, selector.DateSelector()),
        (CONF_CONSUMO_GAS_ENTITY, _ENTITY()),
        (CONF_CONSUMO_GAS, _NUM("Smc/mese", "any", 5000)),
        (CONF_SPREAD_GAS, _NUM("€/Smc", "any", 1)),
        (CONF_TIPO_TARIFFA_GAS, _TIPO("PSV")),
        (CONF_SCADENZA_ALT_GAS, selector.DateSelector()),
        (CONF_CONSUMO_ANNUO_GAS, _NUM("Smc/anno", "any", 50000)),
        (CONF_PENALE_GAS, _NUM("€", "any", 10000)),
        (CONF_COMUNE, selector.TextSelector()),
        (CONF_CAP, selector.TextSelector()),
        (CONF_NOTIFY, selector.TextSelector()),
    ]:
        marker, s = opt(key, sel)
        fields[marker] = s
    fields[vol.Required(
        CONF_ORE_CONFRONTO_AVVIO,
    CONF_PENALE_GAS,
    CONF_PENALE_LUCE,
        default=current.get(
            CONF_ORE_CONFRONTO_AVVIO,
    CONF_PENALE_GAS,
    CONF_PENALE_LUCE, DEFAULT_ORE_CONFRONTO_AVVIO
        ),
    )] = _NUM("ore", 1, 48)
    fields[vol.Required(
        CONF_PROPOSTE_ATTIVE,
        default=current.get(CONF_PROPOSTE_ATTIVE, DEFAULT_PROPOSTE_ATTIVE),
    )] = selector.BooleanSelector()
    fields[vol.Required(
        CONF_TIPO_PROPOSTE,
        default=current.get(CONF_TIPO_PROPOSTE) or DEFAULT_TIPO_PROPOSTE,
    )] = selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=PROPOSTE_TUTTE, label="Tutte"),
                selector.SelectOptionDict(value=PROPOSTE_FISSE, label="Solo fisse"),
                selector.SelectOptionDict(
                    value=PROPOSTE_INDICIZZATE, label="Solo indicizzate"),
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )
    fields[vol.Required(
        CONF_SOGLIA_PROPOSTE,
        default=current.get(CONF_SOGLIA_PROPOSTE, DEFAULT_SOGLIA_PROPOSTE),
    )] = _NUM("€/anno", "any", 10000)
    fields[vol.Required(
        CONF_ANTICIPO_SCADENZA,
        default=current.get(CONF_ANTICIPO_SCADENZA, DEFAULT_ANTICIPO_SCADENZA),
    )] = _NUM("giorni", 1, 365)
    return vol.Schema(fields)


def _clean(user_input: dict) -> dict:
    """Valori da salvare: opzionali assenti = None esplicito (cancellati)."""
    anticipo = user_input.get(CONF_ANTICIPO_SCADENZA)
    ore = user_input.get(CONF_ORE_CONFRONTO_AVVIO)
    data = {
        CONF_MONTHS: int(user_input[CONF_MONTHS]),
        CONF_ORE_CONFRONTO_AVVIO: max(
            1, min(48, int(
                ore if ore is not None else DEFAULT_ORE_CONFRONTO_AVVIO
            ))
        ),
        CONF_ANTICIPO_SCADENZA: int(
            anticipo if anticipo is not None else DEFAULT_ANTICIPO_SCADENZA
        ),
        CONF_PROPOSTE_ATTIVE: bool(user_input.get(
            CONF_PROPOSTE_ATTIVE, DEFAULT_PROPOSTE_ATTIVE)),
        CONF_TIPO_PROPOSTE: user_input.get(CONF_TIPO_PROPOSTE)
            if user_input.get(CONF_TIPO_PROPOSTE) in (
                PROPOSTE_TUTTE, PROPOSTE_FISSE, PROPOSTE_INDICIZZATE)
            else DEFAULT_TIPO_PROPOSTE,
        CONF_SOGLIA_PROPOSTE: max(0.0, float(
            user_input.get(CONF_SOGLIA_PROPOSTE)
            if user_input.get(CONF_SOGLIA_PROPOSTE) is not None
            else DEFAULT_SOGLIA_PROPOSTE)),
    }
    for key in OPTIONAL_KEYS:
        value = user_input.get(key)
        data[key] = value if value not in ("", None) else None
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
        return IndiciEnergiaOptionsFlow()


class IndiciEnergiaOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=_clean(user_input))
        current = merge_config(
            self.config_entry.data, self.config_entry.options
        )
        return self.async_show_form(
            step_id="init", data_schema=_schema(current)
        )
