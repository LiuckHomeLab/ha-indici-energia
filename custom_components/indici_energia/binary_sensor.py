"""Alert cambio offerta luce/gas."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VERSION
from .coordinator import IndiciCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: IndiciCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        CambioOffertaSensor(coordinator, "luce", "Conviene valutare cambio luce"),
        CambioOffertaSensor(coordinator, "gas", "Conviene valutare cambio gas"),
    ])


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
    def available(self) -> bool:
        return self._confronto is not None

    @property
    def is_on(self) -> bool:
        return bool(
            self._confronto
            and self._confronto.get("conviene_valutare_cambio")
        )

    @property
    def extra_state_attributes(self) -> dict:
        return dict(self._confronto or {})
