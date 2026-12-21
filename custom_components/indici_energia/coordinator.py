"""Coordinator Indici Energia: scarico giornaliero PUN/PSV con cache.

Le due fonti sono indipendenti: se una fallisce, l'altra aggiorna comunque
e i sensori restano disponibili con i dati in cache per la fonte guasta.
Lo storico PUN si scarica a blocchi di massimo 6 mesi, salvando la cache
dopo ogni blocco, così un'interruzione non fa ripartire da zero.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import logging
import re
import time
import zipfile

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import compare, offers, sources
from .const import (
    AMECONVIENE_URL,
    ARERA_URL,
    CONF_ANTICIPO_SCADENZA,
    ARERA_OFFERTE_URL,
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
    CONF_SPREAD_GAS,
    CONF_SPREAD_LUCE,
    CONF_SOGLIA_PROPOSTE,
    CONF_TIPO_PROPOSTE,
    CONF_TIPO_TARIFFA_GAS,
    CONF_TIPO_TARIFFA_LUCE,
    DEFAULT_ANTICIPO_SCADENZA,
    DEFAULT_ORE_CONFRONTO_AVVIO,
    DEFAULT_MONTHS,
    DEFAULT_PROPOSTE_ATTIVE,
    DEFAULT_SOGLIA_PROPOSTE,
    DEFAULT_TIPO_PROPOSTE,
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


def _parse_pun_chunk(payload: bytes, today: dt.date) -> tuple[dict, list]:
    """Medie mensili + serie oraria oggi/domani dallo stesso ZIP GME."""
    rows = sources.parse_gme_zip(payload)
    return (
        sources.aggregate_pun(rows, today),
        sources.hourly_series(
            rows, today, today + dt.timedelta(days=1)
        ),
    )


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
        # Le proposte ARERA (cataloghi grandi, download lento) non
        # devono bloccare il setup/reload dell'entry: al primo giro
        # si usano quelle in cache e lo scarico parte in background
        # subito dopo (vedi async_setup_entry).
        self._defer_proposte = True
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
        # Dopo le 15 GME ha pubblicato i prezzi orari di domani:
        # un refresh mirato li porta in cache senza scarichi extra
        # durante il giorno (vedi il gate in _async_update_data).
        entry.async_on_unload(
            async_track_time_change(
                hass, self._refresh_after_gme,
                hour=15, minute=5, second=0,
            )
        )

    def _refresh_after_gme(self, _now) -> None:
        self.hass.async_create_task(self.async_request_refresh())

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
        data["avvio"] = self.costo_avvio()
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
                fresh, fresh_hourly = await self.hass.async_add_executor_job(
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
            if fresh_hourly:
                self._cache["pun_orario"] = sources.merge_hourly(
                    self._cache.get("pun_orario") or [],
                    fresh_hourly, today,
                )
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
        now = dt_util.now()
        today = now.date()
        last = self.data or self._cache.get("last") or {}
        # Scarichi contenuti: uno al mattino e, se manca ancora, uno
        # dopo le 15 quando GME ha pubblicato i prezzi orari di
        # domani (refresh mirato alle 15:05). Senza slot orari di oggi
        # in cache (es. primo avvio dopo l'aggiornamento) si scarica
        # subito. Se l'ultimo scarico è
        # fallito/parziale si riprova al giro successivo.
        hourly = sources.merge_hourly(
            last.get("pun_orario")
            or self._cache.get("pun_orario") or [],
            [], today,
        )
        tomorrow = (today + dt.timedelta(days=1)).isoformat()
        has_tomorrow = any(
            item.get("giorno") == tomorrow for item in hourly
        )
        has_today = any(
            item.get("giorno") == today.isoformat() for item in hourly
        )
        if last.get("aggiornato") == today.isoformat() \
                and last.get("pun") and last.get("psv") \
                and not last.get("errori") and has_today \
                and (now.hour < 15 or has_tomorrow):
            # Serie già scaricate: ricalcola comunque confronto,
            # scadenze e costo avvio senza nuovi scarichi.
            data = dict(last)
            data["pun_orario"] = hourly
            data["confronto"] = self._confronto(
                data.get("pun") or [], data.get("psv") or []
            )
            data["scadenze"] = self._scadenze(today)
            data["avvio"] = self.costo_avvio(hourly=hourly)
            data["proposte"] = await self._proposte(
                data["confronto"], today, cached=data.get("proposte"))
            self._attach_proposte(data)
            await self._notify_alerts(data)
            self._cache["last"] = data
            self._cache["pun_orario"] = hourly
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
        hourly = sources.merge_hourly(
            self._cache.get("pun_orario") or hourly, [], today
        )
        self._cache["pun_orario"] = hourly
        data = {
            "pun": pun_series,
            "psv": psv_series,
            "pun_orario": hourly,
            "fonte_mese_corrente": fonte,
            "aggiornato": today.isoformat(),
            "scaricato_il": now.isoformat(timespec="seconds"),
            "errori": errors,
            "confronto": self._confronto(pun_series, psv_series),
            "scadenze": self._scadenze(today),
            "avvio": self.costo_avvio(hourly=hourly),
        }
        data["proposte"] = await self._proposte(
            data["confronto"], today,
            cached=last.get("proposte") if isinstance(last, dict) else None)
        self._attach_proposte(data)
        await self._notify_alerts(data)
        self._cache["last"] = data
        await self._store.async_save(self._cache)
        return data

    def costo_avvio(self, hourly=None, **overrides) -> dict:
        """Costo avvio ora vs ore successive (sensore e servizio).

        I parametri del servizio vincono sulla configurazione; senza
        potenza/durata/tariffa configurati il risultato dichiara il
        motivo invece di inventare valori.
        """
        cfg = self.config

        def pick(key, conf_key):
            value = overrides.get(key)
            return cfg.get(conf_key) if value is None else value

        if hourly is None:
            hourly = (self.data or {}).get("pun_orario") or []
        return compare.appliance_cost(
            hourly,
            dt_util.now().replace(tzinfo=None),
            power_w=pick("potenza_w", CONF_POTENZA_AVVIO),
            duration_minutes=pick("durata_minuti", CONF_DURATA_AVVIO),
            tariff_type=pick("tipo_tariffa", CONF_TIPO_TARIFFA_LUCE),
            fixed_price=pick("prezzo_luce", CONF_PREZZO_LUCE),
            spread=pick("spread_luce", CONF_SPREAD_LUCE),
            horizon_hours=pick(
                "ore_confronto", CONF_ORE_CONFRONTO_AVVIO
            ) or DEFAULT_ORE_CONFRONTO_AVVIO,
        )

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
                current_type=cfg.get(CONF_TIPO_TARIFFA_LUCE),
                withdrawal_penalty=cfg.get(CONF_PENALE_LUCE),
            ),
            "gas": compare.compare_offer(
                fixed_price=cfg.get(CONF_PREZZO_GAS),
                fixed_fee=cfg.get(CONF_QUOTA_GAS),
                indexed_fee=cfg.get(CONF_QUOTA_IND_GAS),
                spread=cfg.get(CONF_SPREAD_GAS),
                consumption=gas_info["consumo_mese"],
                series=psv_series, value_key="valore_smc",
                consumption_info=gas_info,
                current_type=cfg.get(CONF_TIPO_TARIFFA_GAS),
                withdrawal_penalty=cfg.get(CONF_PENALE_GAS),
            ),
        }

    def _annual_consumption(self, kind, confronto):
        explicit = self.config.get(
            CONF_CONSUMO_ANNUO_LUCE if kind == "luce"
            else CONF_CONSUMO_ANNUO_GAS)
        if explicit:
            return float(explicit), "configurato_annuo"
        monthly = (confronto or {}).get("consumo_mese")
        if monthly:
            return float(monthly) * 12, "mensile_x12"
        return None, None

    def _current_annual_total(self, kind, confronto):
        # Anche con confronto manuale incompleto (es. indicizzata
        # attuale senza prezzo fisso da valutare) il costo attuale
        # serve per classificare le proposte ARERA.
        if not confronto:
            return None
        annual, _ = self._annual_consumption(kind, confronto)
        if not annual:
            return None
        if confronto.get("tipo_attuale") == "fissa":
            price = confronto.get("prezzo_fisso")
        else:
            price = confronto.get("prezzo_indicizzato_media_12_mesi")
        return compare.annual_total(
            price, confronto.get("quota_attuale"), annual)

    def _proposte_fingerprint(self, confronto):
        cfg = self.config
        payload = {
            "comune": cfg.get(CONF_COMUNE), "cap": cfg.get(CONF_CAP),
            "tipo": cfg.get(CONF_TIPO_PROPOSTE),
            "annuo_luce": self._annual_consumption(
                "luce", confronto.get("luce"))[0],
            "annuo_gas": self._annual_consumption(
                "gas", confronto.get("gas"))[0],
            "attuale_luce": self._current_annual_total(
                "luce", confronto.get("luce")),
            "attuale_gas": self._current_annual_total(
                "gas", confronto.get("gas")),
            "penale_luce": cfg.get(CONF_PENALE_LUCE),
            "penale_gas": cfg.get(CONF_PENALE_GAS),
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]

    async def _fetch_offer_catalogs(self):
        """Scarica i cataloghi Open Data linkati dalla pagina ufficiale.

        Solo i file giornalieri offerte (PO_Offerte_E/G/D_PLACET/
        MLIBERO) alla giornata più recente per tipo: Parametri e
        prezzi storici linkati dalla stessa pagina non sono offerte
        e non vanno scaricati. Se la pagina cambia formato, errore
        dichiarato (mai scraping inventato).
        """
        page = await self._fetch(ARERA_OFFERTE_URL)
        html = page.decode("utf-8", "ignore")
        links = offers.select_catalog_links(html, ARERA_OFFERTE_URL)
        if not links:
            raise ValueError(
                "nessun catalogo offerte linkato dalla pagina Open Data")
        parsed = []
        for url, hint in links:
            payload = await self._fetch(url)
            if len(payload) > 40 * 1024 * 1024:
                _LOGGER.warning("Catalogo offerte troppo grande: %s", url)
                continue
            if payload[:2] == b"PK":
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    for name in archive.namelist():
                        if name.lower().endswith((".xml", ".json", ".csv")):
                            parsed.extend(await self.hass.async_add_executor_job(
                                offers.parse_offers,
                                archive.read(name), hint))
            else:
                parsed.extend(await self.hass.async_add_executor_job(
                    offers.parse_offers, payload, hint))
        if not parsed:
            raise ValueError("cataloghi offerte non leggibili")
        # Nel XML mercato libero il nome venditore manca: join col
        # CSV PLACET sulla P.IVA quando disponibile.
        names = {o["partita_iva"]: o["venditore"] for o in parsed
                 if o.get("partita_iva") and o.get("venditore")
                 and not o["venditore"].startswith("P.IVA")}
        for offer in parsed:
            if offer.get("partita_iva") in names:
                offer["venditore"] = names[offer["partita_iva"]]
        return parsed

    async def _proposte(self, confronto, today, cached=None):
        cfg = self.config
        active = cfg.get(CONF_PROPOSTE_ATTIVE, DEFAULT_PROPOSTE_ATTIVE)
        fingerprint = self._proposte_fingerprint(confronto)
        if cached and cached.get("aggiornato") == today.isoformat() \
                and cached.get("fingerprint") == fingerprint \
                and not cached.get("errore"):
            return cached
        if self._defer_proposte:
            self._defer_proposte = False
            if cached and cached.get("luce"):
                return cached
            result = {
                "aggiornato": today.isoformat(),
                "fingerprint": fingerprint,
                "fonte": "Open Data Portale Offerte (ARERA/Acquirente Unico)",
                "errore": None,
            }
            for kind in ("luce", "gas"):
                annual, annual_source = self._annual_consumption(
                    kind, confronto.get(kind))
                result[kind] = offers.rank_offers(
                    [], fornitura=kind, annual_consumption=annual,
                    index_mean=(confronto.get(kind) or {}).get(
                        "indice_media_12_mesi"),
                    current_annual_total=self._current_annual_total(
                        kind, confronto.get(kind)),
                    comune=cfg.get(CONF_COMUNE), cap=cfg.get(CONF_CAP),
                    tipo_preferito=cfg.get(CONF_TIPO_PROPOSTE)
                    or DEFAULT_TIPO_PROPOSTE,
                    today=today,
                    withdrawal_penalty=cfg.get(
                        CONF_PENALE_LUCE if kind == "luce"
                        else CONF_PENALE_GAS))
                result[kind]["consumo_annuo_fonte"] = annual_source
                result[kind].update(
                    disponibile=False, motivo="aggiornamento_in_corso")
            return result
        result = {
            "aggiornato": today.isoformat(),
            "fingerprint": fingerprint,
            "fonte": "Open Data Portale Offerte (ARERA/Acquirente Unico)",
            "errore": None,
        }
        for kind in ("luce", "gas"):
            annual, annual_source = self._annual_consumption(
                kind, confronto.get(kind))
            result[kind] = offers.rank_offers(
                [], fornitura=kind, annual_consumption=annual,
                index_mean=(confronto.get(kind) or {}).get(
                    "indice_media_12_mesi"),
                current_annual_total=self._current_annual_total(
                    kind, confronto.get(kind)),
                comune=cfg.get(CONF_COMUNE), cap=cfg.get(CONF_CAP),
                tipo_preferito=cfg.get(CONF_TIPO_PROPOSTE)
                or DEFAULT_TIPO_PROPOSTE,
                today=today,
                withdrawal_penalty=cfg.get(
                    CONF_PENALE_LUCE if kind == "luce"
                    else CONF_PENALE_GAS))
            result[kind]["consumo_annuo_fonte"] = annual_source
        if not active:
            for kind in ("luce", "gas"):
                result[kind].update(
                    disponibile=False, motivo="proposte_disattivate")
            return result
        if not (cfg.get(CONF_COMUNE) or cfg.get(CONF_CAP)):
            return result
        try:
            catalog = await self._fetch_offer_catalogs()
        except Exception as err:  # noqa: BLE001 - proposte opzionali
            detail = f"{type(err).__name__}: {err}"
            _LOGGER.warning("Proposte ARERA non disponibili: %s", detail)
            if cached and cached.get("luce"):
                cached = dict(cached)
                cached["errore"] = detail
                return cached
            result["errore"] = detail
            for kind in ("luce", "gas"):
                if result[kind].get("motivo") is None or \
                        result[kind].get("motivo") == \
                        "nessuna_proposta_leggibile":
                    result[kind].update(
                        disponibile=False,
                        motivo="catalogo_arera_non_disponibile")
            return result
        for kind in ("luce", "gas"):
            annual, annual_source = self._annual_consumption(
                kind, confronto.get(kind))
            result[kind] = offers.rank_offers(
                catalog, fornitura=kind, annual_consumption=annual,
                index_mean=(confronto.get(kind) or {}).get(
                    "indice_media_12_mesi"),
                current_annual_total=self._current_annual_total(
                    kind, confronto.get(kind)),
                comune=cfg.get(CONF_COMUNE), cap=cfg.get(CONF_CAP),
                tipo_preferito=cfg.get(CONF_TIPO_PROPOSTE)
                or DEFAULT_TIPO_PROPOSTE,
                today=today,
                withdrawal_penalty=cfg.get(
                    CONF_PENALE_LUCE if kind == "luce"
                    else CONF_PENALE_GAS))
            result[kind]["consumo_annuo_fonte"] = annual_source
        result["offerte_lette"] = len(catalog)
        return result

    @staticmethod
    def _attach_proposte(data):
        proposte = data.get("proposte") or {}
        for kind in ("luce", "gas"):
            confronto = (data.get("confronto") or {}).get(kind)
            if isinstance(confronto, dict):
                confronto["proposte"] = proposte.get(kind)
        return data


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
            "alternativa_luce": compare.expiry_status(
                self.config.get(CONF_SCADENZA_ALT_LUCE), today, anticipo
            ),
            "alternativa_gas": compare.expiry_status(
                self.config.get(CONF_SCADENZA_ALT_GAS), today, anticipo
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
                        f"{kind.capitalize()}: alternativa "
                        f"{confronto.get('tipo_alternativa')} stimata "
                        f"{confronto['prezzo_alternativa']:.3f} {unit} "
                        f"contro attuale {confronto.get('tipo_attuale')} "
                        f"{confronto['prezzo_attuale']:.3f} {unit} "
                        f"(indice {confronto['mese_indice']}). " + (
                            f"Penale recesso attuale inclusa: "
                            f"{confronto['penale_recesso_attuale_eur']:.2f} €; "
                            f"risparmio primo anno "
                            f"{confronto.get('risparmio_primo_anno_eur')} €."
                            if confronto.get(
                                "penale_recesso_attuale_eur") is not None
                            else "Penale recesso attuale non inserita."
                        )
                    ),
                )
        self._cache["alert"] = current
        # Proposte ARERA: una notifica alla transizione sopra soglia.
        soglia = self.config.get(CONF_SOGLIA_PROPOSTE)
        soglia = DEFAULT_SOGLIA_PROPOSTE if soglia is None else float(soglia)
        proposte_alert = self._cache.setdefault("proposte_alert", {})
        for kind in ("luce", "gas"):
            proposte = ((data.get("proposte") or {}).get(kind) or {})
            saving = proposte.get("miglior_risparmio_primo_anno_eur")
            best = (proposte.get("proposte") or [{}])[0]
            marker = [best.get("codice"), best.get("venditore"),
                      best.get("nome")]
            active = saving is not None and saving > soglia
            if service and active and proposte_alert.get(kind) != marker:
                if await self._send_notify(
                    service,
                    "💡 Indici Energia: proposta cambio offerta",
                    (
                        f"{kind.capitalize()}: {best.get('venditore') or ''} "
                        f"{best.get('nome') or ''} stimata "
                        f"{best.get('costo_totale_annuo_eur'):.2f} €/anno, "
                        f"risparmio primo anno {saving:.2f} € "
                        f"(penale attuale "
                        f"{best.get('penale_recesso_attuale_eur')} €, "
                        f"ammortamento "
                        f"{best.get('ammortamento_penale_mesi')} mesi)."
                    ),
                ):
                    proposte_alert[kind] = marker
            elif not active:
                proposte_alert.pop(kind, None)
        notified = self._cache.setdefault("scadenza_notificata", {})
        for kind in ("luce", "gas", "alternativa_luce", "alternativa_gas"):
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
                f"📅 Indici Energia: scadenza tariffa {kind.replace('_', ' ')}",
                (
                    f"La tariffa {kind.replace('_', ' ')} scade il "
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
