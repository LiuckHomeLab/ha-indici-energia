"""Parsing e aggregazione PUN/PSV. Nessuna dipendenza da Home Assistant.

PUN: ZIP GME con XML giornalieri (24 righe <Prezzi>, campo <PUN> €/MWh).
PSV mesi chiusi: tabella ARERA CMEM,m (€/MWh ed €/Smc).
PSV mese corrente: stima da ameconviene.it (media mensile in corso).
"""

from __future__ import annotations

import datetime as dt
import io
import re
import zipfile
from html import unescape

from .const import MONTHS_IT, PSV_SMC_FACTOR

# Festività nazionali italiane (giorno, mese); Pasquetta calcolata a parte.
_HOLIDAYS = {
    (1, 1), (6, 1), (25, 4), (1, 5), (2, 6), (15, 8),
    (1, 11), (8, 12), (25, 12), (26, 12),
}


def easter_monday(year: int) -> dt.date:
    """Lunedì dell'Angelo (algoritmo di Computus)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day) + dt.timedelta(days=1)


def is_holiday(day: dt.date) -> bool:
    return (day.day, day.month) in _HOLIDAYS or day == easter_monday(day.year)


def fascia(day: dt.date, hour: int) -> str:
    """Fascia oraria ARERA per l'ora che inizia a `hour` (0-23).

    F1: lun-ven 8-19. F2: lun-ven 7-8 e 19-23, sab 7-23.
    F3: resto, domeniche e festivi. Approssimazione: festività nazionali,
    niente feste patronali.
    """
    if is_holiday(day) or day.weekday() == 6:
        return "F3"
    if day.weekday() == 5:
        return "F2" if 7 <= hour < 23 else "F3"
    if 8 <= hour < 19:
        return "F1"
    if hour == 7 or 19 <= hour < 23:
        return "F2"
    return "F3"


def _num(text: str) -> float:
    return float(text.strip().replace(".", "").replace(",", ".")) \
        if re.search(r"\d\.\d{3},", text) else float(text.strip().replace(",", "."))


def parse_gme_xml(xml: str) -> list[tuple[dt.date, int, float]]:
    """Righe (data, ora_inizio 0-23, PUN €/MWh) da un XML giornaliero GME."""
    rows = []
    for block in re.findall(r"<Prezzi>(.*?)</Prezzi>", xml, re.S):
        data = re.search(r"<Data>(\d{8})</Data>", block)
        ora = re.search(r"<Ora>(\d+)</Ora>", block)
        pun = re.search(r"<PUN>([\d.,]+)</PUN>", block)
        if not (data and ora and pun):
            continue
        day = dt.datetime.strptime(data.group(1), "%Y%m%d").date()
        rows.append((day, int(ora.group(1)) - 1, _num(pun.group(1))))
    return rows


def parse_gme_zip(payload: bytes) -> list[tuple[dt.date, int, float]]:
    """Tutte le righe orarie dai file AAAAMMGGMGPPrezzi.xml dello ZIP GME."""
    rows: list[tuple[dt.date, int, float]] = []
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for name in archive.namelist():
            if re.search(r"\d{8}MGPPrezzi\.xml$", name):
                rows.extend(parse_gme_xml(archive.read(name).decode("utf-8", "ignore")))
    if not rows:
        raise ValueError("ZIP GME senza prezzi PUN riconoscibili")
    return rows


def aggregate_pun(rows: list[tuple[dt.date, int, float]], today: dt.date) -> dict:
    """Medie mensili PUN: {mese: {valore_mwh, giorni, parziale, fasce}}."""
    by_month: dict[str, dict] = {}
    for day, hour, value in rows:
        key = f"{day.year:04d}-{day.month:02d}"
        slot = by_month.setdefault(key, {"sum": 0.0, "n": 0, "days": set(),
                                         "fasce": {}, "daily": {}})
        slot["sum"] += value
        slot["n"] += 1
        slot["days"].add(day)
        d = slot["daily"].setdefault(day, [0.0, 0])
        d[0] += value
        d[1] += 1
        f = slot["fasce"].setdefault(fascia(day, hour), [0.0, 0])
        f[0] += value
        f[1] += 1
    result = {}
    current = f"{today.year:04d}-{today.month:02d}"
    for key, slot in sorted(by_month.items()):
        result[key] = {
            "mese": key,
            "valore_mwh": round(slot["sum"] / slot["n"], 4),
            "valore_kwh": round(slot["sum"] / slot["n"] / 1000, 6),
            "giorni": len(slot["days"]),
            "parziale": key >= current,
            # Dettaglio giornaliero solo per il mese in corso: serve
            # alla stima di chiusura, non gonfia lo storico in cache.
            "giornaliero": (
                [
                    {"giorno": day.isoformat(),
                     "valore_kwh": round(total / count / 1000, 6)}
                    for day, (total, count) in sorted(slot["daily"].items())
                ]
                if key >= current else []
            ),
            "fasce": {
                name: round(total / count / 1000, 6)
                for name, (total, count) in sorted(slot["fasce"].items())
            },
        }
    return result


def _strip_html(html: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text))


def parse_arera(html: str) -> dict:
    """Serie CMEM,m dalla tabella ARERA: {mese: {valore_mwh, valore_smc}}.

    La tabella elenca gli anni in sequenza ("2026 Euro/MWh ... novembre
    90,1233 25,034250 0,964319 ... gennaio ... 2025 dicembre ..."): si
    scorre il testo tenendo l'anno corrente.
    """
    text = _strip_html(html)
    start = text.find("Euro/MWh")
    if start >= 0:
        text = text[max(0, start - 20):]
    result: dict[str, dict] = {}
    year = None
    token = re.compile(
        r"\b(20\d{2})\b|\b(" + "|".join(MONTHS_IT) + r")\b\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)",
        re.I,
    )
    for m in token.finditer(text):
        if m.group(1):
            year = int(m.group(1))
            continue
        if year is None:
            continue
        month = MONTHS_IT.index(m.group(2).lower()) + 1
        key = f"{year:04d}-{month:02d}"
        result[key] = {
            "mese": key,
            "valore_mwh": _num(m.group(3)),
            "valore_smc": _num(m.group(5)),
            "parziale": False,
            "stima": False,
        }
    if not result:
        raise ValueError("Tabella ARERA CMEM,m non riconosciuta")
    return dict(sorted(result.items()))


def parse_ameconviene(html: str) -> dict:
    """Media PSV mensile in corso da ameconviene: {mese, valore_smc}."""
    text = _strip_html(html)
    m = re.search(
        r"(\w+)\s+(20\d{2})\s*\(in corso\)\s+([\d.,]+)", text, re.I
    )
    if not m or m.group(1).lower() not in MONTHS_IT:
        raise ValueError("Stima PSV mese corrente non riconosciuta")
    month = MONTHS_IT.index(m.group(1).lower()) + 1
    return {
        "mese": f"{int(m.group(2)):04d}-{month:02d}",
        "valore_smc": _num(m.group(3)),
        "valore_mwh": round(_num(m.group(3)) / PSV_SMC_FACTOR, 4),
        "parziale": True,
        "stima": True,
    }


def psv_smc_from_mwh(value_mwh: float) -> float:
    return round(value_mwh * PSV_SMC_FACTOR, 6)


def variations(series: list[dict], value_key: str) -> dict:
    """Variazione % mese precedente e anno precedente sull'ultimo punto."""
    if not series:
        return {"mese_precedente": None, "variazione_mese_pct": None,
                "variazione_anno_pct": None}
    last = series[-1]
    prev = series[-2] if len(series) > 1 else None
    year_ago_key = f"{int(last['mese'][:4]) - 1:04d}{last['mese'][4:]}"
    year_ago = next((s for s in series if s["mese"] == year_ago_key), None)

    def pct(new, old):
        if not old:
            return None
        return round((new - old) / old * 100, 2)

    return {
        "mese_precedente": prev,
        "variazione_mese_pct": pct(last[value_key], prev[value_key]) if prev else None,
        "variazione_anno_pct": (
            pct(last[value_key], year_ago[value_key]) if year_ago else None
        ),
    }


def hourly_series(
    rows: list[tuple[dt.date, int, float]],
    start_day: dt.date,
    end_day: dt.date,
) -> list[dict]:
    """Serie oraria PUN dai medesimi XML GME della media mensile.

    Solo i giorni in [start_day, end_day]: oggi e domani (domani è
    presente solo dopo la pubblicazione GME del pomeriggio; prima lo
    ZIP semplicemente non lo contiene e non viene inventato nulla).
    `inizio` è l'ora locale ingenua di inizio slot (Ora GME 1-24).
    """
    by_start: dict[str, dict] = {}
    for day, hour, value in rows:
        if not (start_day <= day <= end_day) or not (0 <= hour <= 23):
            continue
        start = dt.datetime.combine(day, dt.time(hour=hour))
        by_start[start.isoformat()] = {
            "inizio": start.isoformat(),
            "giorno": day.isoformat(),
            "ora": hour,
            "fascia": fascia(day, hour),
            "valore_kwh": round(value / 1000, 6),
            "valore_mwh": round(value, 4),
        }
    return [by_start[k] for k in sorted(by_start)]


def merge_hourly(existing: list[dict], fresh: list[dict],
                 today: dt.date) -> list[dict]:
    """Unisce la serie oraria in cache con quella fresca.

    I valori freschi vincono sullo stesso slot; gli slot prima di
    oggi sono potati (la cache oraria resta oggi+domani, ~48 punti).
    """
    floor = dt.datetime.combine(today, dt.time.min).isoformat()
    merged = {
        item["inizio"]: item
        for item in (existing or [])
        if isinstance(item, dict) and item.get("inizio", "") >= floor
    }
    for item in fresh or []:
        if item.get("inizio", "") >= floor:
            merged[item["inizio"]] = item
    return [merged[k] for k in sorted(merged)]
