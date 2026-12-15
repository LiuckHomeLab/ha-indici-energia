"""Coordinator Indici Energia: scarico giornaliero PUN/PSV con cache."""

from __future__ import annotations

import datetime as dt
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import sources
from .const import (
    AMECONVIENE_URL,
    ARERA_URL,
    CONF_MONTHS,
    DEFAULT_MONTHS,
    DOMAIN,
    GME_HEADERS,
    GME_URL,
)

_LOGGER = logging.getLogger(__name__)
ISSUE_SOURCE = "fonte_non_leggibile"


def _month_start(day: dt.date, back: int) -> dt.date:
    year = day.year + (day.month - 1 - back) // 12
    month = (day.month - 1 - back) % 12 + 1
    return dt.date(year, month, 1)


class IndiciCoordinator(DataUpdateCoordinator):
    """Aggiorna una volta al giorno; mesi chiusi in cache su disco."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN,
            update_interval=dt.timedelta(hours=6),
        )
        self.entry = entry
        self.months = int(
            entry.options.get(CONF_MONTHS)
            or entry.data.get(CONF_MONTHS)
            or DEFAULT_MONTHS
        )
        self._store = Store(hass, 1, f"{DOMAIN}.cache")
        self._cache: dict = {}
        self._loaded = False

    async def _fetch(self, url: str, params=None, headers=None) -> bytes:
        session = async_get_clientsession(self.hass)
        async with session.get(
            url, params=params, headers=headers,
            timeout=dt.timedelta(seconds=120),
        ) as resp:
            resp.raise_for_status()
            return await resp.read()

    async def _pun(self, today: dt.date) -> dict:
        cached: dict = self._cache.get("pun", {})
        current = f"{today.year:04d}-{today.month:02d}"
        wanted_start = _month_start(today, self.months - 1)
        have_closed = [
            k for k in cached
            if k < current and k >= f"{wanted_start.year:04d}-{wanted_start.month:02d}"
        ]
        if len(have_closed) >= self.months - 1:
            start = dt.date(today.year, today.month, 1)  # solo mese corrente
        else:
            start = wanted_start  # prima volta: storico completo
        params = {
            "DataInizio": start.strftime("%Y%m%d"),
            "DataFine": (today + dt.timedelta(days=1)).strftime("%Y%m%d"),
            "Date": today.strftime("%Y%m%d"),
            "Mercato": "MGP",
            "Settore": "Prezzi",
            "FiltroDate": "InizioFine",
        }
        payload = await self._fetch(GME_URL, params=params, headers=GME_HEADERS)
        fresh = sources.aggregate_pun(sources.parse_gme_zip(payload), today)
        merged = {**cached, **fresh}
        # Tieni solo la finestra richiesta (+1 mese per variazione annua).
        floor = _month_start(today, self.months)
        floor_key = f"{floor.year:04d}-{floor.month:02d}"
        merged = {k: v for k, v in merged.items() if k >= floor_key}
        self._cache["pun"] = merged
        return merged

    async def _psv(self, today: dt.date) -> dict:
        html = (await self._fetch(ARERA_URL)).decode("utf-8", "ignore")
        closed = sources.parse_arera(html)
        current = f"{today.year:04d}-{today.month:02d}"
        result = dict(closed)
        fonte = "arera"
        if current not in result:
            try:
                html = (await self._fetch(AMECONVIENE_URL)).decode("utf-8", "ignore")
                estimate = sources.parse_ameconviene(html)
                if estimate["mese"] == current:
                    result[current] = estimate
                    fonte = "stima"
            except Exception as err:  # noqa: BLE001 - fallback ultimo chiuso
                _LOGGER.warning("Stima PSV mese corrente non disponibile: %s", err)
        floor = _month_start(today, self.months)
        floor_key = f"{floor.year:04d}-{floor.month:02d}"
        result = {k: v for k, v in sorted(result.items()) if k >= floor_key}
        return {"serie": result, "fonte_mese_corrente": fonte}

    async def _async_update_data(self) -> dict:
        if not self._loaded:
            self._cache = await self._store.async_load() or {}
            self._loaded = True
        today = dt_util.now().date()
        last = self.data or self._cache.get("last")
        # Un solo scarico al giorno (dopo le 15 gli esiti GME sono pronti):
        # se abbiamo già i dati di oggi, riusali.
        if last and last.get("aggiornato") == today.isoformat() \
                and dt_util.now().hour >= 15:
            return last
        try:
            pun = await self._pun(today)
            psv = await self._psv(today)
        except Exception as err:  # noqa: BLE001
            ir.async_create_issue(
                self.hass, DOMAIN, ISSUE_SOURCE,
                is_fixable=False, severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_SOURCE,
            )
            if last:
                _LOGGER.warning("Aggiornamento indici fallito, uso cache: %s", err)
                return last
            raise UpdateFailed(f"Fonti PUN/PSV non leggibili: {err}") from err
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_SOURCE)
        data = {
            "pun": [pun[k] for k in sorted(pun)],
            "psv": [psv["serie"][k] for k in sorted(psv["serie"])],
            "fonte_mese_corrente": psv["fonte_mese_corrente"],
            "aggiornato": today.isoformat(),
        }
        self._cache["last"] = data
        await self._store.async_save(self._cache)
        return data
