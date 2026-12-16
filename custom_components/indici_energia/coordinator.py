"""Coordinator Indici Energia: scarico giornaliero PUN/PSV con cache.

Le due fonti sono indipendenti: se una fallisce, l'altra aggiorna comunque
e i sensori restano disponibili con i dati in cache per la fonte guasta.
Lo storico PUN si scarica a blocchi di massimo 6 mesi, salvando la cache
dopo ogni blocco, così un'interruzione non fa ripartire da zero.
"""

from __future__ import annotations

import datetime as dt
import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import compare, sources
from .const import (
    AMECONVIENE_URL,
    ARERA_URL,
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
            return last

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
        }
        await self._notify_alerts(data)
        self._cache["last"] = data
        await self._store.async_save(self._cache)
        return data

    def _billy_prices(self) -> dict:
        """Prezzi da sensore Billy opzionale, senza dipendere dai suoi interni.

        Se il sensore configurato espone attributi prezzo_luce/prezzo_gas
        (o varianti), li usa per i campi non impostati a mano.
        """
        entity = self.config.get(CONF_BILLY_ENTITY)
        if not entity:
            return {}
        state = self.hass.states.get(entity)
        if state is None:
            return {}
        attrs = state.attributes
        out = {}
        for key, names in [
            (CONF_PREZZO_LUCE, ("prezzo_luce", "prezzo_kwh", "luce_eur_kwh")),
            (CONF_PREZZO_GAS, ("prezzo_gas", "prezzo_smc", "gas_eur_smc")),
            (CONF_QUOTA_LUCE, ("quota_luce", "quota_fissa_luce")),
            (CONF_QUOTA_GAS, ("quota_gas", "quota_fissa_gas")),
        ]:
            for name in names:
                if isinstance(attrs.get(name), (int, float)):
                    out[key] = float(attrs[name])
                    break
        return out

    def _confronto(self, pun_series, psv_series) -> dict:
        cfg = {**self._billy_prices(), **self.config}
        return {
            "luce": compare.compare_offer(
                fixed_price=cfg.get(CONF_PREZZO_LUCE),
                fixed_fee=cfg.get(CONF_QUOTA_LUCE),
                indexed_fee=cfg.get(CONF_QUOTA_IND_LUCE),
                spread=float(cfg.get(CONF_SPREAD_LUCE) or DEFAULT_SPREAD_LUCE),
                consumption=float(
                    cfg.get(CONF_CONSUMO_LUCE) or DEFAULT_CONSUMO_LUCE
                ),
                series=pun_series, value_key="valore_kwh",
            ),
            "gas": compare.compare_offer(
                fixed_price=cfg.get(CONF_PREZZO_GAS),
                fixed_fee=cfg.get(CONF_QUOTA_GAS),
                indexed_fee=cfg.get(CONF_QUOTA_IND_GAS),
                spread=float(cfg.get(CONF_SPREAD_GAS) or DEFAULT_SPREAD_GAS),
                consumption=float(
                    cfg.get(CONF_CONSUMO_GAS) or DEFAULT_CONSUMO_GAS
                ),
                series=psv_series, value_key="valore_smc",
            ),
        }

    async def _notify_alerts(self, data: dict) -> None:
        """Notifica una sola volta alla transizione verso 'conviene'."""
        service = self.config.get(CONF_NOTIFY)
        previous = self._cache.get("alert", {})
        current = {}
        for kind in ("luce", "gas"):
            confronto = (data.get("confronto") or {}).get(kind) or {}
            current[kind] = bool(confronto.get("conviene_valutare_cambio"))
            if service and current[kind] and not previous.get(kind):
                domain, _, name = str(service).partition(".")
                if domain and name:
                    unit = "€/kWh" if kind == "luce" else "€/Smc"
                    await self.hass.services.async_call(
                        domain, name,
                        {
                            "title": "💡 Indici Energia: valutare cambio offerta",
                            "message": (
                                f"{kind.capitalize()}: indicizzato stimato "
                                f"{confronto['prezzo_indicizzato']:.3f} {unit} "
                                f"contro fisso {confronto['prezzo_fisso']:.3f} "
                                f"{unit} (indice {confronto['mese_indice']})."
                            ),
                        },
                        blocking=False,
                    )
        self._cache["alert"] = current


class _PartialSourceError(Exception):
    """Fonte aggiornata solo in parte: porta con sé i dati utilizzabili."""

    def __init__(self, message: str, data: dict) -> None:
        super().__init__(message)
        self.data = data
