"""Indici Energia: andamento mensile PUN e PSV."""

from __future__ import annotations

import logging
import os

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, TARIFFA_FISSA, TARIFFA_INDICIZZATA, VERSION
from .coordinator import IndiciCoordinator

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
CARD_URL = "/indici_energia/indici-energia-card.js"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_COSTO_AVVIO = "costo_avvio"
SERVICE_COSTO_AVVIO_SCHEMA = vol.Schema({
    vol.Optional("potenza_w"): vol.All(vol.Coerce(float), vol.Range(min=1)),
    vol.Optional("durata_minuti"): vol.All(
        vol.Coerce(float), vol.Range(min=1, max=1440)
    ),
    vol.Optional("ore_confronto"): vol.All(
        vol.Coerce(int), vol.Range(min=1, max=48)
    ),
    vol.Optional("tipo_tariffa"): vol.In(
        [TARIFFA_FISSA, TARIFFA_INDICIZZATA]
    ),
    vol.Optional("prezzo_luce"): vol.All(
        vol.Coerce(float), vol.Range(min=0)
    ),
    vol.Optional("spread_luce"): vol.All(
        vol.Coerce(float), vol.Range(min=0)
    ),
})


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    if "frontend" in hass.config.components and "http" in hass.config.components:
        try:
            from homeassistant.components.frontend import add_extra_js_url
            from homeassistant.components.http import StaticPathConfig

            frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
            await hass.http.async_register_static_paths(
                [StaticPathConfig("/indici_energia", frontend_dir, False)]
            )
            add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
        except Exception:  # noqa: BLE001 - la card è opzionale
            _LOGGER.exception("Registrazione card Indici Energia fallita")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = IndiciCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    if not hass.services.has_service(DOMAIN, SERVICE_COSTO_AVVIO):
        async def _costo_avvio(call: ServiceCall) -> dict:
            coordinators = list(hass.data.get(DOMAIN, {}).values())
            if not coordinators:
                return {"disponibile": False,
                        "motivo": "integrazione_non_configurata"}
            return coordinators[0].costo_avvio(**dict(call.data))

        hass.services.async_register(
            DOMAIN, SERVICE_COSTO_AVVIO, _costo_avvio,
            schema=SERVICE_COSTO_AVVIO_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    # Proposte ARERA in background: il primo refresh le ha differite
    # per non tenere l'entry in setup_in_progress durante lo scarico
    # dei cataloghi.
    entry.async_create_background_task(
        hass, coordinator.async_request_refresh(),
        "indici_energia_proposte_arera",
    )
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_COSTO_AVVIO)
    return unloaded
