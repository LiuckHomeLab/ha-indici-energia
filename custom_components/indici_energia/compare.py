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
