"""Logica pura di confronto bolletta/indice. Nessuna dipendenza da HA."""

from __future__ import annotations

import calendar
import datetime as dt


def merge_config(data: dict, options: dict) -> dict:
    """Opzioni sopra i dati; un None esplicito cancella il valore.

    Così svuotare un campo opzionale nelle opzioni lo rimuove davvero
    invece di far riemergere il valore originale da entry.data.
    """
    merged = dict(data or {})
    for key, value in (options or {}).items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    return merged


def closed_months(series: list[dict]) -> list[dict]:
    return [s for s in series if not s.get("parziale") and not s.get("stima")]


def series_stats(series: list[dict], value_key: str) -> dict:
    """Media 12 mesi chiusi, min/max sullo storico chiuso disponibile."""
    closed = closed_months(series)
    if not closed:
        return {"media_12_mesi": None, "minimo": None, "massimo": None}
    last12 = closed[-12:]
    lo = min(closed, key=lambda s: s[value_key])
    hi = max(closed, key=lambda s: s[value_key])
    return {
        "media_12_mesi": round(
            sum(s[value_key] for s in last12) / len(last12), 6
        ),
        "mesi_media": len(last12),
        "minimo": {"mese": lo["mese"], "valore": lo[value_key]},
        "massimo": {"mese": hi["mese"], "valore": hi[value_key]},
    }


def forecast_pun(series: list[dict], today: dt.date) -> dict | None:
    """Stima chiusura mese PUN dal parziale e dagli ultimi giorni.

    I giorni restanti sono stimati alla media degli ultimi 7 giorni
    disponibili (o del parziale se manca il dettaglio giornaliero,
    es. cache vecchia). È una stima, etichettata come tale.
    """
    if not series:
        return None
    last = series[-1]
    if not last.get("parziale"):
        return None
    year, month = int(last["mese"][:4]), int(last["mese"][5:7])
    total_days = calendar.monthrange(year, month)[1]
    included = min(int(last.get("giorni") or 0), total_days)
    if included <= 0:
        return None
    daily = last.get("giornaliero") or []
    recent = [d["valore_kwh"] for d in daily[-7:]]
    remaining_rate = (
        sum(recent) / len(recent) if recent else last["valore_kwh"]
    )
    remaining = max(total_days - included, 0)
    estimate = (
        last["valore_kwh"] * included + remaining_rate * remaining
    ) / total_days
    return {
        "mese": last["mese"],
        "valore_kwh_stimato": round(estimate, 6),
        "giorni_inclusi": included,
        "giorni_mese": total_days,
        "base": "ultimi_7_giorni" if recent else "media_parziale",
        "stima": True,
    }


def parse_date(value) -> dt.date | None:
    """Data ISO (o date) configurata; None se assente/non valida."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return dt.date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def expiry_status(value, today: dt.date, advance_days: int) -> dict | None:
    """Stato scadenza tariffa; None senza data (entità assenti).

    `promemoria_attivo` da `advance_days` giorni prima in poi, anche a
    scadenza superata, finché la data non viene aggiornata/cancellata.
    """
    expiry = parse_date(value)
    if expiry is None:
        return None
    advance = max(int(advance_days or 0), 0)
    days = (expiry - today).days
    return {
        "scadenza": expiry.isoformat(),
        "giorni_alla_scadenza": days,
        "anticipo_giorni": advance,
        "promemoria_attivo": days <= advance,
        "scaduta": days < 0,
    }


def resolve_consumption(*, entity_value, entity_id, manual, unit) -> dict:
    """Consumo mensile reale: sensore se leggibile, altrimenti manuale.

    Nessun default inventato: senza sensore né valore manuale il
    denominatore è dichiarato non configurato e i costi mensili non
    vengono calcolati.
    """
    sensor_unavailable = bool(entity_id) and entity_value is None
    if entity_value is not None:
        value, source = float(entity_value), f"sensore:{entity_id}"
    elif manual is not None:
        value, source = float(manual), "manuale"
    else:
        return {
            "consumo_mese": None,
            "consumo_fonte": None,
            "denominatore_consumo": f"non configurato ({unit}/mese)",
            "sensore_consumo_non_disponibile": sensor_unavailable,
        }
    return {
        "consumo_mese": value,
        "consumo_fonte": source,
        "denominatore_consumo": f"{value:g} {unit}/mese ({source})",
        "sensore_consumo_non_disponibile": sensor_unavailable,
    }


def compare_offer(
    *,
    fixed_price: float | None,
    fixed_fee: float | None,
    indexed_fee: float | None,
    spread: float | None,
    consumption: float | None,
    series: list[dict],
    value_key: str,
    consumption_info: dict | None = None,
) -> dict:
    """Confronto prezzo fisso utente vs indicizzato (indice+spread).

    Usa l'ultimo mese chiuso: un mese parziale/stimato non deve far
    scattare l'alert cambio offerta. `risparmio_mese_eur` positivo =
    l'indicizzato costa meno al consumo dichiarato. Se manca prezzo
    fisso, spread o mese chiuso il confronto è dichiarato non
    disponibile con motivo, senza valori inventati. La proiezione
    annua è ultimo mese chiuso x 12 (etichettata: non tiene conto
    della stagionalità, specie gas).
    """
    info = consumption_info or {
        "consumo_mese": consumption,
        "consumo_fonte": "manuale" if consumption is not None else None,
        "denominatore_consumo": (
            f"{consumption:g}/mese (manuale)"
            if consumption is not None else "non configurato"
        ),
        "sensore_consumo_non_disponibile": False,
    }
    closed = closed_months(series)
    motivo = None
    if fixed_price is None:
        motivo = "prezzo_fisso_non_configurato"
    elif spread is None:
        motivo = "spread_non_configurato"
    elif not closed:
        motivo = "indice_mese_chiuso_non_disponibile"
    if motivo:
        return {
            "disponibile": False,
            "motivo": motivo,
            "prezzo_fisso": fixed_price,
            "spread_tipico": spread,
            "conviene_valutare_cambio": False,
            **info,
        }
    index_month = closed[-1]
    indexed_price = index_month[value_key] + spread
    fee_fixed = fixed_fee or 0.0
    fee_indexed = fee_fixed if indexed_fee is None else indexed_fee
    result = {
        "disponibile": True,
        "motivo": None,
        "mese_indice": index_month["mese"],
        "indice": index_month[value_key],
        "spread_tipico": spread,
        "prezzo_indicizzato": round(indexed_price, 6),
        "prezzo_fisso": fixed_price,
        "differenza_unitaria": round(fixed_price - indexed_price, 6),
        "quota_fissa": fee_fixed,
        "quota_indicizzata": fee_indexed,
        "conviene_valutare_cambio": indexed_price < fixed_price,
        "base_annuo": "ultimo_mese_chiuso_x12",
        **info,
    }
    if consumption is not None:
        fixed_total = fixed_price * consumption + fee_fixed
        indexed_total = indexed_price * consumption + fee_indexed
        result["costo_mese_fisso_eur"] = round(fixed_total, 2)
        result["costo_mese_indicizzato_eur"] = round(indexed_total, 2)
        result["risparmio_mese_eur"] = round(fixed_total - indexed_total, 2)
        result["costo_annuo_fisso_eur"] = round(fixed_total * 12, 2)
        result["costo_annuo_indicizzato_eur"] = round(indexed_total * 12, 2)
        result["risparmio_annuo_eur"] = round(
            (fixed_total - indexed_total) * 12, 2
        )
    return result


def resolve_tariff(tipo, fixed_price, spread) -> dict:
    """Tipo tariffa luce per il costo avvio, senza default personali.

    Il tipo esplicito in configurazione vince. Se manca, si deduce
    solo quando è inequivocabile (solo prezzo fisso -> fissa, solo
    spread -> indicizzata) dichiarandolo in `fonte`; con entrambi o
    nessuno il risultato è dichiarato non disponibile.
    """
    if tipo in ("fissa", "indicizzata"):
        return {"tipo": tipo, "fonte": "configurazione", "motivo": None}
    if tipo:
        return {"tipo": None, "fonte": None,
                "motivo": "tipo_tariffa_non_valido"}
    if fixed_price is not None and spread is None:
        return {"tipo": "fissa", "fonte": "dedotto_da_prezzo_fisso",
                "motivo": None}
    if spread is not None and fixed_price is None:
        return {"tipo": "indicizzata", "fonte": "dedotto_da_spread",
                "motivo": None}
    return {"tipo": None, "fonte": None,
            "motivo": "tipo_tariffa_non_configurato"}


def _window_cost(prices: dict, start: dt.datetime, end: dt.datetime,
                 power_kw: float, spread: float) -> float | None:
    """Costo materia prima in [start, end) a potenza costante.

    Ogni slot orario contribuisce in proporzione ai minuti coperti;
    se anche un minuto non ha prezzo pubblicato, None (niente stime
    su dati mancanti).
    """
    total = 0.0
    cursor = start
    while cursor < end:
        slot = cursor.replace(minute=0, second=0, microsecond=0)
        price = prices.get(slot)
        if price is None:
            return None
        segment_end = min(end, slot + dt.timedelta(hours=1))
        hours = (segment_end - cursor).total_seconds() / 3600
        total += power_kw * hours * (price + spread)
        cursor = segment_end
    return total


def appliance_cost(
    hourly: list[dict],
    now: dt.datetime,
    *,
    power_w,
    duration_minutes,
    tariff_type=None,
    fixed_price=None,
    spread=None,
    horizon_hours: int = 24,
) -> dict:
    """Costo di avvio ora vs avvii nelle ore successive.

    Ipotesi dichiarate: potenza media costante per tutta la durata,
    solo materia prima (PUN orario + spread se indicizzata, prezzo
    fisso se fissa); oneri, imposte e quota fissa esclusi perché non
    cambiano con l'ora di avvio. Con tariffa fissa il costo è lo
    stesso a ogni ora: risparmio 0, dichiarato. Gli avvii confrontati
    sono ora e ogni ora piena successiva entro l'orizzonte, solo se
    l'intera durata è coperta da prezzi pubblicati (domani entra
    dopo la pubblicazione GME; prima l'orizzonte finisce a fine oggi).
    """
    base = {
        "disponibile": False,
        "motivo": None,
        "potenza_w": power_w,
        "durata_minuti": duration_minutes,
        "orizzonte_ore": horizon_hours,
        "ipotesi": (
            "potenza media costante; solo materia prima "
            "(PUN+spread o prezzo fisso), oneri/imposte/quota "
            "fissa esclusi"
        ),
    }
    try:
        power = float(power_w) if power_w is not None else None
        duration = float(duration_minutes) \
            if duration_minutes is not None else None
    except (TypeError, ValueError):
        power = duration = None
    if not power or power <= 0 or not duration or duration <= 0:
        return {**base, "motivo": "potenza_o_durata_non_configurata"}
    horizon = max(1, min(int(horizon_hours or 24), 48))
    base["orizzonte_ore"] = horizon
    energy_kwh = power / 1000 * duration / 60
    tariff = resolve_tariff(tariff_type, fixed_price, spread)
    base.update({
        "tariffa": tariff["tipo"],
        "tariffa_fonte": tariff["fonte"],
        "energia_kwh": round(energy_kwh, 4),
    })
    if tariff["tipo"] is None:
        return {**base, "motivo": tariff["motivo"]}

    starts = [now]
    boundary = now.replace(minute=0, second=0, microsecond=0) \
        + dt.timedelta(hours=1)
    while boundary <= now + dt.timedelta(hours=horizon):
        starts.append(boundary)
        boundary += dt.timedelta(hours=1)

    if tariff["tipo"] == "fissa":
        if fixed_price is None:
            return {**base, "motivo": "prezzo_fisso_non_configurato"}
        cost = energy_kwh * float(fixed_price)
        options = [{
            "inizio": start.isoformat(),
            "costo_eur": round(cost, 4),
            "risparmio_vs_ora_eur": 0.0,
        } for start in starts]
        return {
            **base,
            "disponibile": True,
            "prezzo_fisso_kwh": fixed_price,
            "costo_ora_eur": round(cost, 4),
            "ora_migliore": now.isoformat(),
            "costo_migliore_eur": round(cost, 4),
            "risparmio_eur": 0.0,
            "risparmio_pct": 0.0,
            "attesa_ore": 0.0,
            "messaggio": (
                "Tariffa fissa: nessuna differenza di costo tra "
                "avviare ora o nelle ore successive."
            ),
            "confronto": options,
            "dati_fino_a": None,
        }

    if spread is None:
        return {**base, "motivo": "spread_non_configurato"}
    prices: dict[dt.datetime, float] = {}
    for item in hourly or []:
        try:
            start = dt.datetime.fromisoformat(item["inizio"])
            prices[start.replace(tzinfo=None)] = float(item["valore_kwh"])
        except (KeyError, TypeError, ValueError):
            continue
    if not prices:
        return {**base, "motivo": "dati_orari_non_disponibili",
                "dati_fino_a": None}
    data_until = max(prices) + dt.timedelta(hours=1)
    base["dati_fino_a"] = data_until.isoformat()
    base["spread_kwh"] = spread
    span = dt.timedelta(minutes=duration)
    options = []
    for start in starts:
        cost = _window_cost(prices, start, start + span,
                            power / 1000, float(spread))
        if cost is not None:
            options.append({"inizio": start.isoformat(),
                            "costo_eur": round(cost, 4)})
    if not options or options[0]["inizio"] != now.isoformat():
        # Avvio ora non coperto dai prezzi pubblicati: dichiarato,
        # con le eventuali opzioni successive già calcolabili.
        return {**base, "motivo": "dati_orari_mancanti",
                "confronto": options}
    cost_now = options[0]["costo_eur"]
    for option in options:
        option["risparmio_vs_ora_eur"] = round(
            cost_now - option["costo_eur"], 4
        )
    best = min(options, key=lambda o: o["costo_eur"])
    saving = round(cost_now - best["costo_eur"], 4)
    wait = (
        dt.datetime.fromisoformat(best["inizio"]) - now
    ).total_seconds() / 3600
    return {
        **base,
        "disponibile": True,
        "costo_ora_eur": cost_now,
        "prezzo_medio_ora_kwh": round(cost_now / energy_kwh, 6),
        "ora_migliore": best["inizio"],
        "costo_migliore_eur": best["costo_eur"],
        "risparmio_eur": saving,
        "risparmio_pct": (
            round(saving / cost_now * 100, 1) if cost_now else 0.0
        ),
        "attesa_ore": round(wait, 2),
        "messaggio": (
            "Avviare ora è già l'opzione più economica "
            "nell'orizzonte con prezzi pubblicati."
            if saving <= 0 else
            "Aspettare l'ora migliore fa risparmiare "
            "sulla sola materia prima."
        ),
        "confronto": options,
    }
