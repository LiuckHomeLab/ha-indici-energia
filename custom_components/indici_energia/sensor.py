"""Sensori PUN mensile e PSV mensile."""

from __future__ import annotations

import datetime as dt

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import compare, sources
from .const import DOMAIN, VERSION
from .coordinator import IndiciCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: IndiciCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PunSensor(coordinator), PsvSensor(coordinator)])


class _Base(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 3

    def __init__(self, coordinator: IndiciCoordinator, key: str, name: str,
                 object_id: str, icon: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_suggested_object_id = object_id
        self._attr_icon = icon
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name="Indici Energia",
            manufacturer="LiuckHomeLab",
            model="PUN / PSV mensili",
            sw_version=VERSION,
        )

    @property
    def _series(self) -> list[dict]:
        return (self.coordinator.data or {}).get(self._key, [])

    @property
    def _errore(self) -> str | None:
        return ((self.coordinator.data or {}).get("errori") or {}).get(self._key)

    @property
    def available(self) -> bool:
        return bool(self._series)


class PunSensor(_Base):
    _key = "pun"
    _attr_native_unit_of_measurement = "EUR/kWh"

    def __init__(self, coordinator: IndiciCoordinator) -> None:
        super().__init__(coordinator, "pun_mensile", "PUN mensile",
                         "pun_mensile", "mdi:transmission-tower")

    @property
    def native_value(self) -> float | None:
        return self._series[-1]["valore_kwh"] if self._series else None

    @property
    def extra_state_attributes(self) -> dict:
        series = self._series
        if not series:
            return {}
        last = series[-1]
        return {
            "serie_mensile": series,
            "mese": last["mese"],
            "parziale": last["parziale"],
            "giorni_inclusi": last["giorni"],
            "fasce": last.get("fasce", {}),
            "fonte": "GME (MGP, media oraria del mese)",
            "aggiornato": self.coordinator.data.get("aggiornato"),
            "errore_aggiornamento": self._errore,
            "previsione_chiusura": compare.forecast_pun(
                series, dt.date.today()
            ),
            "confronto": (self.coordinator.data.get("confronto") or {}).get("luce"),
            **compare.series_stats(series, "valore_kwh"),
            **sources.variations(series, "valore_kwh"),
        }


class PsvSensor(_Base):
    _key = "psv"
    _attr_native_unit_of_measurement = "EUR/Smc"

    def __init__(self, coordinator: IndiciCoordinator) -> None:
        super().__init__(coordinator, "psv_mensile", "PSV mensile",
                         "psv_mensile", "mdi:fire")

    @property
    def native_value(self) -> float | None:
        return self._series[-1]["valore_smc"] if self._series else None

    @property
    def extra_state_attributes(self) -> dict:
        series = self._series
        if not series:
            return {}
        last = series[-1]
        closed = [s for s in series if not s.get("stima")]
        return {
            "serie_mensile": series,
            "mese": last["mese"],
            "parziale": last["parziale"],
            "stima": bool(last.get("stima")),
            "fonte_mese_corrente": self.coordinator.data.get(
                "fonte_mese_corrente", "arera"
            ),
            "ultimo_mese_chiuso": closed[-1] if closed else None,
            "fonte": "ARERA CMEM,m (mesi chiusi); mese corrente stimato",
            "aggiornato": self.coordinator.data.get("aggiornato"),
            "errore_aggiornamento": self._errore,
            "confronto": (self.coordinator.data.get("confronto") or {}).get("gas"),
            **compare.series_stats(series, "valore_smc"),
            **sources.variations(series, "valore_smc"),
        }
