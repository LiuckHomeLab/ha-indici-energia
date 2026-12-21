"""Sensori PUN/PSV mensili, PUN orario e costo avvio elettrodomestico."""

from __future__ import annotations

import datetime as dt

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import compare, sources
from .const import (
    CONF_ANTICIPO_SCADENZA,
    CONF_SCADENZA_GAS,
    CONF_SCADENZA_LUCE,
    DEFAULT_ANTICIPO_SCADENZA,
    DOMAIN,
    VERSION,
)
from .coordinator import IndiciCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: IndiciCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        PunSensor(coordinator),
        PsvSensor(coordinator),
        PunOrarioSensor(coordinator),
        CostoAvvioSensor(coordinator),
    ]
    # Scadenza non configurata = entità assente (niente valori inventati);
    # salvare le opzioni ricarica l'integrazione e le crea/rimuove.
    for kind, key in (("luce", CONF_SCADENZA_LUCE),
                      ("gas", CONF_SCADENZA_GAS)):
        if compare.parse_date(coordinator.config.get(key)) is not None:
            entities.append(ScadenzaSensor(coordinator, kind, key))
    async_add_entities(entities)


class _Base(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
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


class _HourlyTick:
    """Riscrive lo stato a ogni cambio ora (valore dipende dall'ora)."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()  # type: ignore[misc]
        self.async_on_remove(  # type: ignore[attr-defined]
            async_track_time_change(
                self.hass, self._hour_changed,  # type: ignore[attr-defined]
                minute=0, second=5,
            )
        )

    @callback
    def _hour_changed(self, _now) -> None:
        self.async_write_ha_state()  # type: ignore[attr-defined]


class PunSensor(_Base):
    _key = "pun"
    # Niente device_class monetary: è per saldi in valuta, e con
    # state_class measurement HA segnala la combinazione non valida.
    # EUR/kWh è un prezzo unitario: solo unit + measurement.
    _attr_state_class = SensorStateClass.MEASUREMENT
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
            "proposte": (self.coordinator.data.get("proposte") or {}).get("luce"),
            "scadenza": (self.coordinator.data.get("scadenze") or {}).get("luce"),
            "scadenza_alternativa": (self.coordinator.data.get("scadenze") or {}).get("alternativa_luce"),
            **compare.series_stats(series, "valore_kwh"),
            **sources.variations(series, "valore_kwh"),
        }


class PsvSensor(_Base):
    _key = "psv"
    _attr_state_class = SensorStateClass.MEASUREMENT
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
            "proposte": (self.coordinator.data.get("proposte") or {}).get("gas"),
            "scadenza": (self.coordinator.data.get("scadenze") or {}).get("gas"),
            "scadenza_alternativa": (self.coordinator.data.get("scadenze") or {}).get("alternativa_gas"),
            **compare.series_stats(series, "valore_smc"),
            **sources.variations(series, "valore_smc"),
        }


class ScadenzaSensor(_Base):
    """Giorni alla scadenza della tariffa fissa (negativo = scaduta)."""

    _key = "scadenze"
    _attr_native_unit_of_measurement = "giorni"
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: IndiciCoordinator, kind: str,
                 config_key: str) -> None:
        super().__init__(
            coordinator, f"scadenza_{kind}_giorni",
            f"Scadenza tariffa {kind}",
            f"indici_energia_scadenza_{kind}_giorni",
            "mdi:calendar-clock",
        )
        self._kind = kind
        self._config_key = config_key

    @property
    def _status(self) -> dict | None:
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
    def native_value(self) -> int | None:
        status = self._status
        return status["giorni_alla_scadenza"] if status else None

    @property
    def extra_state_attributes(self) -> dict:
        return dict(self._status or {})


class PunOrarioSensor(_HourlyTick, _Base):
    """PUN dell'ora corrente (€/kWh) dagli XML orari GME MGP.

    Domani compare in `serie_oraria` solo dopo la pubblicazione GME
    del pomeriggio; prima `domani_disponibile` è false e nessun
    valore viene stimato.
    """

    _key = "pun"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "EUR/kWh"
    _attr_suggested_display_precision = 4

    def __init__(self, coordinator: IndiciCoordinator) -> None:
        super().__init__(coordinator, "pun_orario", "PUN orario",
                         "pun_orario", "mdi:clock-outline")

    @property
    def _hourly(self) -> list[dict]:
        return (self.coordinator.data or {}).get("pun_orario") or []

    @property
    def _current(self) -> dict | None:
        now = dt_util.now().replace(
            minute=0, second=0, microsecond=0, tzinfo=None
        )
        return next(
            (i for i in self._hourly if i.get("inizio") == now.isoformat()),
            None,
        )

    @property
    def available(self) -> bool:
        return self._current is not None

    @property
    def native_value(self) -> float | None:
        current = self._current
        return current["valore_kwh"] if current else None

    @property
    def extra_state_attributes(self) -> dict:
        hourly = self._hourly
        current = self._current
        today = dt_util.now().date()
        tomorrow = (today + dt.timedelta(days=1)).isoformat()
        upcoming = [
            i for i in hourly
            if current and i["inizio"] >= current["inizio"]
        ]
        return {
            "ora_inizio": current["inizio"] if current else None,
            "fascia": current["fascia"] if current else None,
            "serie_oraria": hourly,
            "domani_disponibile": any(
                i.get("giorno") == tomorrow for i in hourly
            ),
            "dati_fino_a": (
                (
                    dt.datetime.fromisoformat(hourly[-1]["inizio"])
                    + dt.timedelta(hours=1)
                ).isoformat() if hourly else None
            ),
            "minimo_prossime_ore": (
                min(upcoming, key=lambda i: i["valore_kwh"])
                if upcoming else None
            ),
            "massimo_prossime_ore": (
                max(upcoming, key=lambda i: i["valore_kwh"])
                if upcoming else None
            ),
            "fonte": "GME (MGP, prezzi orari pubblicati)",
            "aggiornato": (self.coordinator.data or {}).get("aggiornato"),
            "errore_aggiornamento": self._errore,
        }


class CostoAvvioSensor(_HourlyTick, _Base):
    """Costo materia prima per avviare ora l'elettrodomestico (€).

    Potenza/durata/tariffa dalle opzioni; attributi con confronto
    ora vs ore successive e risparmio stimato. Senza configurazione
    o senza prezzi orari pubblicati resta unavailable con `motivo`.
    Con tariffa fissa il risparmio è 0 dichiarato.
    """

    _key = "pun"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "EUR"
    _attr_suggested_display_precision = 3

    def __init__(self, coordinator: IndiciCoordinator) -> None:
        super().__init__(
            coordinator, "costo_avvio", "Costo avvio elettrodomestico",
            "costo_avvio_elettrodomestico", "mdi:washing-machine",
        )

    @property
    def _result(self) -> dict:
        return self.coordinator.costo_avvio()

    @property
    def available(self) -> bool:
        return bool(self._result.get("disponibile"))

    @property
    def native_value(self) -> float | None:
        result = self._result
        return result.get("costo_ora_eur") if result.get(
            "disponibile"
        ) else None

    @property
    def extra_state_attributes(self) -> dict:
        return dict(self._result)
