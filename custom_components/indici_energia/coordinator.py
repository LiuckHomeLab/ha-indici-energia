"""Coordinator Indici Energia: scarico giornaliero PUN/PSV con cache.

Le due fonti sono indipendenti: se una fallisce, l'altra aggiorna comunque
e i sensori restano disponibili con i dati in cache per la fonte guasta.
Lo storico PUN si scarica a blocchi di massimo 6 mesi, salvando la cache
dopo ogni blocco, così un'interruzione non fa ripartire da zero.
"""

from __future__ import annotations

import datetime as dt
import logging
import time

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import compare, sources
from .const import (
    AMECONVIENE_URL,
    ARERA_URL,
    CONF_ANTICIPO_SCADENZA,
    CONF_CONSUMO_GAS,
    CONF_CONSUMO_GAS_ENTITY,
    CONF_CONSUMO_LUCE,
    CONF_CONSUMO_LUCE_ENTITY,
    CONF_MONTHS,
    CONF_NOTIFY,
    CONF_PREZZO_GAS,
    CONF_PREZZO_LUCE,
    CONF_QUOTA_GAS,
    CONF_QUOTA_IND_GAS,
    CONF_QUOTA_IND_LUCE,
    CONF_QUOTA_LUCE,
    CONF_SCADENZA_GAS,
    CONF_SCADENZA_LUCE,
    CONF_SPREAD_GAS,
    CONF_SPREAD_LUCE,
    DEFAULT_ANTICIPO_SCADENZA,
    DEFAULT_MONTHS,
    DOMAIN,
    GME_HEADERS,
    GME_URL,
    USER_AGENT,
)

_LOGGER = logging.getLogger(__name__)
ISSUE_SOURCE = "fonte_non_leggibile"
# Lo ZIP GME di 24 mesi pesa ~5,5 MB e può impiegare ~1 minuto: blocchi
# da 6 mesi e timeout generoso, parsing fuori dall'event loop.
PUN_CHUNK_MONTHS = 6
FETCH_TIMEOUT = aiohttp.ClientTimeout(total=180, connect=30)


def _month_start(day: dt.date, back: int) -> dt.date:
    year = day.year + (day.month - 1 - back) // 12
    month = (day.month - 1 - back) % 12 + 1
    return dt.date(year, month, 1)


def _month_key(day: dt.date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def _add_months(day: dt.date, months: int) -> dt.date:
    return _month_start(day, -months)


def _chunks(months: list[dt.date], size: int) -> list[list[dt.date]]:
    """Raggruppa mesi consecutivi in blocchi di massimo `size`."""
    result: list[list[dt.date]] = []
    for month in months:
        if result and len(result[-1]) < size \
                and _add_months(result[-1][-1], 1) == month:
            result[-1].append(month)
        else:
            result.append([month])
    return result


def _parse_pun_chunk(payload: bytes, today: dt.date) -> dict:
    return sources.aggregate_pun(sources.parse_gme_zip(payload), today)


class IndiciCoordinator(DataUpdateCoordinator):
    """Aggiorna una volta al giorno; mesi chiusi in cache su disco."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN,
            update_interval=dt.timedelta(hours=6),
        )
        self.entry = entry
        self.config = compare.merge_config(entry.data, entry.options)
        self.months = int(self.config.get(CONF_MONTHS) or DEFAULT_MONTHS)
        self._store = Store(hass, 1, f"{DOMAIN}.cache")
        self._cache: dict = {}
        self._loaded = False
        self._last_local_refresh = 0.0
        # Consumo reale da sensore: ricalcola il confronto in locale
        # (niente scarichi) al cambio, con throttle anti-raffica.
        entities = [
            self.config.get(k)
            for k in (CONF_CONSUMO_LUCE_ENTITY, CONF_CONSUMO_GAS_ENTITY)
            if self.config.get(k)
        ]
        if entities:
            entry.async_on_unload(
                async_track_state_change_event(
                    hass, entities, self._consumption_changed
                )
            )

    def _consumption_changed(self, _event) -> None:
        now = time.monotonic()
        if now - self._last_local_refresh < 60 or not self.data:
            return
        self._last_local_refresh = now
        data = dict(self.data)
        data["confronto"] = self._confronto(
            data.get("pun") or [], data.get("psv") or []
        )
        data["scadenze"] = self._scadenze(dt_util.now().date())
        self.async_set_updated_data(data)
        self.hass.async_create_task(self._notify_alerts(data))

    async def _fetch(self, url: str, params=None, headers=None) -> bytes:
        session = async_get_clientsession(self.hass)
        merged_headers = {"User-Agent": USER_AGENT, **(headers or {})}
        async with session.get(
            url, params=params, headers=merged_headers,
            timeout=FETCH_TIMEOUT,
        ) as resp:
            resp.raise_for_status()
            return await resp.read()

    async def _pun(self, today: dt.date) -> dict:
        cached: dict = dict(self._cache.get("pun", {}))
        current = _month_key(today)
        # Finestra richiesta + 1 mese per la variazione annua.
        floor = _month_start(today, self.months)
        floor_key = _month_key(floor)
        wanted = [_add_months(floor, i) for i in range(self.months + 1)]
        missing = []
        for month in wanted:
            key = _month_key(month)
            entry = cached.get(key)
            # Mese corrente sempre da rinfrescare; un mese in cache come
            # parziale ma ormai chiuso va riscaricato per intero.
            if entry is None or key == current or entry.get("parziale"):
                missing.append(month)
        errors: list[str] = []
        for chunk in _chunks(missing, PUN_CHUNK_MONTHS):
            start = chunk[0]
            if _month_key(chunk[-1]) == current:
                end = today + dt.timedelta(days=1)  # include domani pubblicato
            else:
                end = _add_months(chunk[-1], 1) - dt.timedelta(days=1)
            params = {
                "DataInizio": start.strftime("%Y%m%d"),
                "DataFine": end.strftime("%Y%m%d"),
                "Date": today.strftime("%Y%m%d"),
                "Mercato": "MGP",
                "Settore": "Prezzi",
                "FiltroDate": "InizioFine",
            }
            try:
                payload = await self._fetch(
                    GME_URL, params=params, headers=GME_HEADERS
                )
                fresh = await self.hass.async_add_executor_job(
                    _parse_pun_chunk, payload, today
                )
            except Exception as err:  # noqa: BLE001 - blocco saltato, cache ok
                detail = f"{type(err).__name__}: {err}"
                errors.append(detail)
                _LOGGER.warning(
                    "Scarico PUN %s..%s fallito (%s); continuo con il resto",
                    _month_key(chunk[0]), _month_key(chunk[-1]), detail,
                )
                continue
            cached.update(fresh)
            cached = {k: v for k, v in cached.items() if k >= floor_key}
            # Salva dopo ogni blocco: se il prossimo fallisce o HA si
            # riavvia, lo storico già scaricato non si perde.
            self._cache["pun"] = cached
            await self._store.async_save(self._cache)
        if errors and not cached:
            raise UpdateFailed(f"Fonte PUN non leggibile: {errors[0]}")
        if errors:
            # Dati parziali ma utilizzabili: segnala senza buttare tutto.
            raise _PartialSourceError(
                f"PUN aggiornato solo in parte: {errors[0]}", cached
            )
        return cached

    async def _psv(self, today: dt.date) -> dict:
        payload = await self._fetch(ARERA_URL)
        closed = await self.hass.async_add_executor_job(
            sources.parse_arera, payload.decode("utf-8", "ignore")
        )
        current = _month_key(today)
        result = dict(closed)
        fonte = "arera"
        if current not in result:
            try:
                payload = await self._fetch(AMECONVIENE_URL)
                estimate = await self.hass.async_add_executor_job(
                    sources.parse_ameconviene,
                    payload.decode("utf-8", "ignore"),
                )
                if estimate["mese"] == current:
                    result[current] = estimate
                    fonte = "stima"
            except Exception as err:  # noqa: BLE001 - fallback ultimo chiuso
                _LOGGER.warning(
                    "Stima PSV mese corrente non disponibile (%s: %s)",
                    type(err).__name__, err,
                )
        floor_key = _month_key(_month_start(today, self.months))
        result = {k: v for k, v in sorted(result.items()) if k >= floor_key}
        return {"serie": result, "fonte_mese_corrente": fonte}

    async def _async_update_data(self) -> dict:
        if not self._loaded:
            self._cache = await self._store.async_load() or {}
            self._loaded = True
        today = dt_util.now().date()
        last = self.data or self._cache.get("last") or {}
        # Un solo scarico al giorno (dopo le 15 gli esiti GME sono pronti),
        # ma solo se l'ultimo è riuscito per entrambe le fonti: un primo
        # scarico fallito o parziale si riprova al giro successivo.
        if last.get("aggiornato") == today.isoformat() \
                and dt_util.now().hour >= 15 \
                and last.get("pun") and last.get("psv") \
                and not last.get("errori"):
            # Serie già scaricate oggi: ricalcola comunque confronto e
            # scadenze (consumo reale/data cambiano senza nuovi scarichi).
            data = dict(last)
            data["confronto"] = self._confronto(
                data.get("pun") or [], data.get("psv") or []
            )
            data["scadenze"] = self._scadenze(today)
            await self._notify_alerts(data)
            self._cache["last"] = data
            await self._store.async_save(self._cache)
            return data

        errors: dict[str, str] = {}

        pun_series: list[dict] = []
        try:
            pun = await self._pun(today)
            pun_series = [pun[k] for k in sorted(pun)]
        except _PartialSourceError as err:
            pun_series = [err.data[k] for k in sorted(err.data)]
            errors["pun"] = str(err)
        except Exception as err:  # noqa: BLE001
            errors["pun"] = f"{type(err).__name__}: {err}"
            cached_pun = self._cache.get("pun", {})
            pun_series = last.get("pun") or [
                cached_pun[k] for k in sorted(cached_pun)
            ]

        psv_series: list[dict] = []
        fonte = last.get("fonte_mese_corrente", "arera")
        try:
            psv = await self._psv(today)
            psv_series = [psv["serie"][k] for k in sorted(psv["serie"])]
            fonte = psv["fonte_mese_corrente"]
        except Exception as err:  # noqa: BLE001
            errors["psv"] = f"{type(err).__name__}: {err}"
            psv_series = last.get("psv") or []

        for source, detail in errors.items():
            _LOGGER.warning("Aggiornamento %s fallito: %s", source, detail)
        if errors:
            ir.async_create_issue(
                self.hass, DOMAIN, ISSUE_SOURCE,
                is_fixable=False, severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_SOURCE,
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_SOURCE)

        if not pun_series and not psv_series:
            raise UpdateFailed(
                "Fonti PUN/PSV non leggibili: "
                + "; ".join(f"{k}={v}" for k, v in errors.items())
            )
        data = {
            "pun": pun_series,
            "psv": psv_series,
            "fonte_mese_corrente": fonte,
            "aggiornato": today.isoformat(),
            "errori": errors,
            "confronto": self._confronto(pun_series, psv_series),
            "scadenze": self._scadenze(today),
        }
        await self._notify_alerts(data)
        self._cache["last"] = data
        await self._store.async_save(self._cache)
        return data

    def _entity_consumption(self, entity, units) -> float | None:
        """Valore mensile dal sensore configurato, se leggibile e coerente."""
        if not entity:
            return None
        state = self.hass.states.get(entity)
        if state is None or state.state in ("unknown", "unavailable", ""):
            return None
        unit = state.attributes.get("unit_of_measurement")
        if unit is not None and unit not in units:
            _LOGGER.warning(
                "Sensore consumo %s: unità %s non attesa (%s), ignorato",
                entity, unit, "/".join(sorted(units)),
            )
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        return value if value >= 0 else None

    def _confronto(self, pun_series, psv_series) -> dict:
        cfg = self.config
        luce_info = compare.resolve_consumption(
            entity_value=self._entity_consumption(
                cfg.get(CONF_CONSUMO_LUCE_ENTITY), {"kWh"}
            ),
            entity_id=cfg.get(CONF_CONSUMO_LUCE_ENTITY),
            manual=cfg.get(CONF_CONSUMO_LUCE),
            unit="kWh",
        )
        gas_info = compare.resolve_consumption(
            entity_value=self._entity_consumption(
                cfg.get(CONF_CONSUMO_GAS_ENTITY), {"Smc", "m³", "m3"}
            ),
            entity_id=cfg.get(CONF_CONSUMO_GAS_ENTITY),
            manual=cfg.get(CONF_CONSUMO_GAS),
            unit="Smc",
        )
        return {
            "luce": compare.compare_offer(
                fixed_price=cfg.get(CONF_PREZZO_LUCE),
                fixed_fee=cfg.get(CONF_QUOTA_LUCE),
                indexed_fee=cfg.get(CONF_QUOTA_IND_LUCE),
                spread=cfg.get(CONF_SPREAD_LUCE),
                consumption=luce_info["consumo_mese"],
                series=pun_series, value_key="valore_kwh",
                consumption_info=luce_info,
            ),
            "gas": compare.compare_offer(
                fixed_price=cfg.get(CONF_PREZZO_GAS),
                fixed_fee=cfg.get(CONF_QUOTA_GAS),
                indexed_fee=cfg.get(CONF_QUOTA_IND_GAS),
                spread=cfg.get(CONF_SPREAD_GAS),
                consumption=gas_info["consumo_mese"],
                series=psv_series, value_key="valore_smc",
                consumption_info=gas_info,
            ),
        }

    def _scadenze(self, today: dt.date) -> dict:
        anticipo = self.config.get(CONF_ANTICIPO_SCADENZA)
        anticipo = (
            DEFAULT_ANTICIPO_SCADENZA if anticipo is None else int(anticipo)
        )
        return {
            "luce": compare.expiry_status(
                self.config.get(CONF_SCADENZA_LUCE), today, anticipo
            ),
            "gas": compare.expiry_status(
                self.config.get(CONF_SCADENZA_GAS), today, anticipo
            ),
        }

    async def _send_notify(self, service, title, message) -> bool:
        domain, _, name = str(service).partition(".")
        if not domain or not name:
            return False
        await self.hass.services.async_call(
            domain, name, {"title": title, "message": message},
            blocking=False,
        )
        return True

    async def _notify_alerts(self, data: dict) -> None:
        """Notifica una sola volta alla transizione verso 'conviene'
        e una sola volta per scadenza/anticipo configurati.
        Notify vuoto (default) = nessuna notifica."""
        service = self.config.get(CONF_NOTIFY)
        previous = self._cache.get("alert", {})
        current = {}
        for kind in ("luce", "gas"):
            confronto = (data.get("confronto") or {}).get(kind) or {}
            current[kind] = bool(confronto.get("conviene_valutare_cambio"))
            if service and current[kind] and not previous.get(kind):
                unit = "€/kWh" if kind == "luce" else "€/Smc"
                await self._send_notify(
                    service,
                    "💡 Indici Energia: valutare cambio offerta",
                    (
                        f"{kind.capitalize()}: indicizzato stimato "
                        f"{confronto['prezzo_indicizzato']:.3f} {unit} "
                        f"contro fisso {confronto['prezzo_fisso']:.3f} "
                        f"{unit} (indice {confronto['mese_indice']})."
                    ),
                )
        self._cache["alert"] = current
        notified = self._cache.setdefault("scadenza_notificata", {})
        for kind in ("luce", "gas"):
            status = (data.get("scadenze") or {}).get(kind)
            if not status or not status["promemoria_attivo"]:
                notified.pop(kind, None)
                continue
            marker = [status["scadenza"], status["anticipo_giorni"]]
            if not service or notified.get(kind) == marker:
                continue
            days = status["giorni_alla_scadenza"]
            when = (
                f"tra {days} giorni" if days > 0
                else "oggi" if days == 0
                else f"scaduta da {-days} giorni"
            )
            if await self._send_notify(
                service,
                f"📅 Indici Energia: scadenza tariffa {kind}",
                (
                    f"La tariffa fissa {kind} scade il "
                    f"{status['scadenza']} ({when}). "
                    "Valuta rinnovo o cambio offerta."
                ),
            ):
                notified[kind] = marker


class _PartialSourceError(Exception):
    """Fonte aggiornata solo in parte: porta con sé i dati utilizzabili."""

    def __init__(self, message: str, data: dict) -> None:
        super().__init__(message)
        self.data = data
