"""Alert cambio offerta e promemoria scadenza tariffa luce/gas."""

from __future__ import annotations

import datetime as dt

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import compare
from .const import (
    CONF_ANTICIPO_SCADENZA,
    CONF_SOGLIA_PROPOSTE,
    DEFAULT_SOGLIA_PROPOSTE,
    CONF_SCADENZA_GAS,
    CONF_SCADENZA_LUCE,
    DEFAULT_ANTICIPO_SCADENZA,
    DOMAIN,
    VERSION,
)
from .coordinator import IndiciCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IndiciCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        CambioOffertaSensor(coordinator, "luce", "Conviene valutare cambio luce"),
        CambioOffertaSensor(coordinator, "gas", "Conviene valutare cambio gas"),
    ]
    # Senza data configurata il promemoria non esiste (vedi sensor.py).
    for kind, key in (("luce", CONF_SCADENZA_LUCE),
                      ("gas", CONF_SCADENZA_GAS)):
        if compare.parse_date(coordinator.config.get(key)) is not None:
            entities.append(ScadenzaSensor(coordinator, kind, key))
    async_add_entities(entities)


class CambioOffertaSensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_icon = "mdi:swap-horizontal-circle"

    def __init__(self, coordinator, kind, name):
        super().__init__(coordinator)
        self._kind = kind
        self._attr_name = name
        self._attr_unique_id = f"{coordinator.entry.entry_id}_cambio_{kind}"
        self._attr_suggested_object_id = f"indici_energia_cambio_{kind}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name="Indici Energia", manufacturer="LiuckHomeLab",
            model="PUN / PSV mensili", sw_version=VERSION,
        )

    @property
    def _confronto(self):
        return ((self.coordinator.data or {}).get("confronto") or {}).get(
            self._kind
        )

    @property
    def _proposte(self):
        return ((self.coordinator.data or {}).get("proposte") or {}).get(
            self._kind) or {}

    @property
    def available(self) -> bool:
        # Disponibile se il confronto manuale è calcolabile oppure se
        # le proposte ARERA sono state classificate.
        return bool(
            (self._confronto and self._confronto.get("disponibile"))
            or self._proposte.get("disponibile")
        )

    @property
    def is_on(self) -> bool:
        soglia = self.coordinator.config.get(CONF_SOGLIA_PROPOSTE)
        soglia = DEFAULT_SOGLIA_PROPOSTE if soglia is None else float(soglia)
        saving = self._proposte.get("miglior_risparmio_annuo_eur")
        return bool(
            (self._confronto
             and self._confronto.get("conviene_valutare_cambio"))
            or (saving is not None and saving > soglia)
        )

    @property
    def extra_state_attributes(self) -> dict:
        return {**dict(self._confronto or {}),
                "proposte_arera": self._proposte}


class ScadenzaSensor(CoordinatorEntity, BinarySensorEntity):
    """Promemoria scadenza: on da `anticipo` giorni prima in poi."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:calendar-alert"

    def __init__(self, coordinator, kind, config_key):
        super().__init__(coordinator)
        self._kind = kind
        self._config_key = config_key
        self._attr_name = f"Promemoria scadenza tariffa {kind}"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_scadenza_{kind}"
        self._attr_suggested_object_id = f"indici_energia_scadenza_{kind}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name="Indici Energia", manufacturer="LiuckHomeLab",
            model="PUN / PSV mensili", sw_version=VERSION,
        )

    @property
    def _status(self):
        anticipo = self.coordinator.config.get(CONF_ANTICIPO_SCADENZA)
        return compare.expiry_status(
            self.coordinator.config.get(self._config_key),
            dt.date.today(),
            DEFAULT_ANTICIPO_SCADENZA if anticipo is None else int(anticipo),
        )

    @property
    def available(self) -> bool:
        return self._status is not None

    @property
    def is_on(self) -> bool:
        return bool(self._status and self._status["promemoria_attivo"])

    @property
    def extra_state_attributes(self) -> dict:
        return dict(self._status or {})
