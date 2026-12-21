"""Proposte cambio offerta da Open Data Portale Offerte (logica pura).

Il parser è volutamente tollerante sui nomi dei tag XML/JSON dei
cataloghi giornalieri (mercato libero e PLACET): cerca gli elementi
offerta e ne estrae i campi per sinonimi normalizzati. Un'offerta
entra in classifica solo se prezzo/spread e quota fissa sono leggibili:
il costo totale annuo è consumo annuo × prezzo + quota fissa × 12,
mai il solo prezzo unitario. Penali/costi di recesso dal contratto
attuale non sono considerati, ed è dichiarato in ogni risultato.
"""

from __future__ import annotations

import datetime as dt
import csv
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET

NOTE_PENALI = (
    "Eventuali penali o costi di recesso dal contratto attuale "
    "non sono considerati nel confronto."
)


def _norm(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _num(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("€", "").replace(" ", "")
    if not text:
        return None
    # Formati IT (1.234,56) e EN (1234.56 / 0,1496).
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".") \
            if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _date(value):
    if not value:
        return None
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y%m%d"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


_SYNONYMS = {
    "venditore": ("denominazione", "venditore", "denominazione_venditore", "nome_venditore",
                  "ragione_sociale", "fornitore", "seller", "vendor"),
    "nome": ("nome_offerta", "offerta", "denominazione_offerta",
             "nome_commerciale", "name", "titolo"),
    "codice": ("codice_offerta", "cod_offerta", "id_offerta", "codice",
               "code", "offer_code"),
    "fornitura": ("tipo_fornitura", "fornitura", "commodity", "settore",
                  "tipo_servizio", "energia"),
    "tipo_prezzo": ("tipo_prezzo", "tipologia_prezzo", "prezzo_tipo",
                    "modalita_prezzo", "tipo_offerta", "price_type"),
    "prezzo": ("pvol", "prezzo_fisso", "prezzo_energia", "prezzo_materia_prima",
               "corrispettivo_energia", "prezzo_unitario", "prezzo",
               "price", "costo_consumo"),
    "spread": ("pvol", "spread", "margine", "corrispettivo_spread",
               "componente_spread", "delta"),
    "indice": ("indice", "indice_riferimento", "index"),
    "quota_annua": ("pfix", "quota_fissa_annua", "corrispettivo_fisso_annuo",
                    "quota_annua", "cvs_annuo", "quota_fissa_anno",
                    "fixed_fee_year"),
    "quota_mese": ("quota_fissa_mese", "quota_fissa_mensile",
                   "corrispettivo_fisso_mese", "quota_mese",
                   "fixed_fee_month"),
    "quota": ("quota_fissa", "corrispettivo_fisso", "cvs",
              "componente_fissa", "fixed_fee"),
    "validita": ("data_fine_sottoscrivibilita", "fine_sottoscrivibilita", "validita_fino", "data_fine_validita", "fine_validita",
                 "scadenza_offerta", "valida_fino_al", "data_scadenza",
                 "valid_to", "end_date"),
    "durata": ("durata_mesi", "durata_prezzo_mesi", "durata",
               "mesi_durata", "duration_months"),
    "link": ("link_offerta", "url_offerta", "link", "url", "scheda_url"),
    "zona": ("comune", "comuni", "zona", "ambito_territoriale",
             "territorio", "area", "cap", "codice_comune"),
    "cliente": ("tipo_cliente", "cliente", "segmento", "destinatari",
                "tipologia_cliente"),
    "dual": ("dual_fuel", "dual", "offerta_dual"),
}


def _pick(fields: dict, key: str):
    for name in _SYNONYMS[key]:
        if fields.get(name) not in (None, ""):
            return fields[name]
    # Match parziale: tag contenente il sinonimo più specifico.
    for name in _SYNONYMS[key]:
        for tag, value in fields.items():
            if name in tag and value not in (None, ""):
                return value
    return None


def _commodity(value, hint=None):
    text = _norm(value)
    if any(k in text for k in ("gas", "metano", "smc")):
        return "gas"
    if any(k in text for k in ("elettr", "luce", "kwh", "energia_elettrica")):
        return "luce"
    return hint


def _price_type(fields, prezzo, spread):
    text = _norm(_pick(fields, "tipo_prezzo"))
    if any(k in text for k in ("variabile", "indicizz", "index", "pun", "psv")):
        return "indicizzata"
    if "fiss" in text or "fixed" in text:
        return "fissa"
    if spread is not None and prezzo is None:
        return "indicizzata"
    if prezzo is not None:
        return "fissa"
    return None


def _normalize(fields: dict, hint=None) -> dict | None:
    venditore = _pick(fields, "venditore")
    nome = _pick(fields, "nome")
    prezzo = _num(_pick(fields, "prezzo"))
    spread = _num(_pick(fields, "spread"))
    tipo = _price_type(fields, prezzo, spread)
    if not venditore and not nome:
        return None
    if tipo is None:
        return None
    quota_annua = _num(_pick(fields, "quota_annua"))
    quota_mese = _num(_pick(fields, "quota_mese"))
    if quota_annua is None and quota_mese is not None:
        quota_annua = quota_mese * 12
    if quota_annua is None:
        quota = _num(_pick(fields, "quota"))
        # Una quota generica sopra 30 € è quasi certamente annua
        # (CVS ARERA è espresso in €/anno); sotto, mensile.
        if quota is not None:
            quota_annua = quota if quota > 30 else quota * 12
    return {
        "venditore": str(venditore or "").strip() or None,
        "nome": str(nome or "").strip() or None,
        "codice": (str(_pick(fields, "codice")).strip()
                   if _pick(fields, "codice") else None),
        "fornitura": _commodity(_pick(fields, "fornitura"), hint),
        "tipo_prezzo": tipo,
        "prezzo": prezzo if tipo == "fissa" else None,
        "spread": spread if tipo == "indicizzata" else None,
        "indice": (str(_pick(fields, "indice")).strip()
                   if _pick(fields, "indice") else None),
        "quota_annua_eur": quota_annua,
        "quota_mese_eur": (
            round(quota_annua / 12, 4) if quota_annua is not None else None),
        "validita_fino": _date(_pick(fields, "validita")),
        "durata_mesi": _num(_pick(fields, "durata")),
        "link": (str(_pick(fields, "link")).strip()
                 if _pick(fields, "link") else None),
        "zona": (str(_pick(fields, "zona")).strip()
                 if _pick(fields, "zona") else None),
        "cliente": (str(_pick(fields, "cliente")).strip()
                    if _pick(fields, "cliente") else None),
        "dual_fuel": _norm(_pick(fields, "dual")) in (
            "1", "true", "si", "yes", "dual", "dual_fuel"),
    }


def _flatten(elem, prefix=""):
    fields = {}
    tag = _norm(elem.tag.split("}")[-1])
    text = (elem.text or "").strip()
    if text:
        fields[tag] = text
    for key, value in elem.attrib.items():
        fields[_norm(key)] = value
    for child in elem:
        fields.update(_flatten(child, prefix))
    return fields


def _children_fields(elem):
    return {_norm(c.tag.split("}")[-1]): (c.text or "").strip()
            for c in elem if (c.text or "").strip()}


def _find_all(elem, needle):
    return [e for e in elem.iter()
            if needle in _norm(e.tag.split("}")[-1])]


def _component_rows(comp):
    rows = []
    for row in _find_all(comp, "intervalloprezzi"):
        fields = _flatten(row)
        price = None
        for key in ("prezzo", "valore", "importo", "corrispettivo"):
            price = _num(fields.get(key))
            if price is not None:
                break
        if price is None:
            # Prezzi per fascia in campi separati: media pesata
            # convenzionale domestica F1 33% / F2 31% / F3 36%.
            bands = [_num(fields.get(k)) for k in
                     ("prezzo_f1", "prezzo_f2", "prezzo_f3")]
            if all(v is not None for v in bands):
                price = bands[0] * .33 + bands[1] * .31 + bands[2] * .36
        if price is not None:
            rows.append((fields, price))
    return rows


def _component_value(comp):
    """Valore di una ComponenteImpresa senza sommare le fasce.

    Le righe IntervalloPrezzi sono alternative (fasce/scaglioni):
    si preferisce la riga standard senza scaglione; più righe
    standard = fasce, pesate 33/31/36 (o 33/67 bioraria).
    """
    rows = _component_rows(comp)
    if not rows:
        fields = _flatten(comp)
        for key in ("prezzo", "valore", "importo"):
            value = _num(fields.get(key))
            if value is not None:
                return value
        return None
    standard = [(f, v) for f, v in rows
                if not f.get("consumo_da") and not f.get("consumo_a")]
    chosen = standard or rows[:1]
    values = [v for _, v in chosen]
    if len(values) == 3:
        return values[0] * .33 + values[1] * .31 + values[2] * .36
    if len(values) == 2:
        return values[0] * .33 + values[1] * .67
    return values[0]


def _parse_sii_offer(elem, hint=None):
    fields = _flatten(elem)
    components = _find_all(elem, "componenteimpresa")
    if not components:
        return None
    tipo_code = str(fields.get("tipo_offerta") or "").strip()
    if tipo_code == "01":
        tipo = "fissa"
    elif tipo_code == "02":
        tipo = "indicizzata"
    elif tipo_code:
        return None  # miste/onnicomprensive: formula diversa, escluse
    else:
        tipo = _price_type(fields, None, None)
        if tipo is None:
            return None
    quota_annua = None
    unit_price = 0.0
    has_unit = False
    for comp in components:
        cfields = _flatten(comp)
        macro = str(cfields.get("macroarea") or "").strip().zfill(2)
        unit = str(cfields.get("unita_misura") or "").strip().zfill(2)
        value = _component_value(comp)
        if value is None:
            continue
        if macro == "01" and unit in ("01", "05"):
            quota_annua = (quota_annua or 0.0) + value
        elif macro in ("02", "04", "06") and unit in ("03", "04"):
            unit_price += value
            has_unit = True
    if not has_unit:
        return None
    offer = _normalize(fields, hint)
    if offer is None:
        offer = {
            "venditore": None, "nome": None, "codice": None,
            "fornitura": _commodity(_pick(fields, "fornitura"), hint),
            "tipo_prezzo": tipo, "prezzo": None, "spread": None,
            "indice": None, "quota_annua_eur": None,
            "quota_mese_eur": None, "validita_fino": None,
            "durata_mesi": None, "link": None, "zona": None,
            "cliente": None, "dual_fuel": False,
        }
    offer["tipo_prezzo"] = tipo
    offer["prezzo"] = unit_price if tipo == "fissa" else None
    offer["spread"] = unit_price if tipo == "indicizzata" else None
    if quota_annua is not None:
        offer["quota_annua_eur"] = quota_annua
        offer["quota_mese_eur"] = round(quota_annua / 12, 4)
    piva = fields.get("partita_iva") or fields.get("partitaiva") or \
        fields.get("piva") or fields.get("codice_fiscale_venditore")
    offer["partita_iva"] = str(piva).strip() if piva else None
    if not offer.get("venditore") and piva:
        offer["venditore"] = f"P.IVA {str(piva).strip()}"
    if not offer.get("nome"):
        offer["nome"] = fields.get("nome_offerta") or \
            fields.get("denominazione_offerta")
    return offer


def _parse_csv(text, hint=None):
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    offers = []
    for row in csv.DictReader(io.StringIO(text), dialect=dialect):
        fields = {_norm(k): v for k, v in row.items() if k}
        offer = _normalize(fields, hint)
        if offer:
            piva = fields.get("partita_iva") or fields.get("partitaiva") or fields.get("piva")
            offer["partita_iva"] = str(piva).strip() if piva else None
            offers.append(offer)
    return offers



def parse_offers(payload, hint=None) -> list[dict]:
    """Estrae offerte da XML o JSON dei cataloghi Open Data."""
    if isinstance(payload, (bytes, bytearray)):
        text = payload.decode("utf-8", "ignore").lstrip()
    else:
        text = str(payload or "").lstrip()
    offers: list[dict] = []
    if text.startswith(("{", "[")):
        try:
            data = json.loads(text)
        except ValueError:
            return []
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                fields = {_norm(k): v for k, v in item.items()
                          if not isinstance(v, (dict, list))}
                offer = _normalize(fields, hint)
                if offer:
                    offers.append(offer)
                stack.extend(v for v in item.values()
                             if isinstance(v, (dict, list)))
            elif isinstance(item, list):
                stack.extend(item)
        return offers
    if not text.startswith("<"):
        return _parse_csv(text, hint)
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    # Tracciato SII strutturato (ComponenteImpresa/IntervalloPrezzi).
    sii = []
    for elem in root.iter():
        if "offert" in _norm(elem.tag.split("}")[-1]) and \
                _find_all(elem, "componenteimpresa"):
            offer = _parse_sii_offer(elem, hint)
            if offer:
                sii.append(offer)
    if sii:
        # Tenere solo gli elementi più interni (niente contenitori).
        deduped, seen = [], set()
        for offer in sii:
            key = (offer.get("codice"), offer.get("partita_iva"),
                   offer.get("nome"), offer.get("prezzo"),
                   offer.get("spread"), offer.get("quota_annua_eur"))
            if key not in seen:
                seen.add(key)
                deduped.append(offer)
        return deduped
    # Elementi offerta generici; fallback: figli root.
    candidates = [
        e for e in root.iter()
        if "offert" in _norm(e.tag.split("}")[-1]) and len(e)
    ]
    if not candidates:
        candidates = list(root)
    seen = set()
    for elem in candidates:
        offer = _normalize(_flatten(elem), hint)
        if not offer:
            continue
        key = (offer["codice"], offer["venditore"], offer["nome"],
               offer["fornitura"], offer["tipo_prezzo"],
               offer["prezzo"], offer["spread"])
        if key in seen:
            continue
        seen.add(key)
        offers.append(offer)
    return offers


def _zone_ok(offer, comune, cap) -> bool:
    zona = _norm(offer.get("zona"))
    if not zona:
        return True
    if any(k in zona for k in ("nazionale", "italia", "tutto", "all")):
        return True
    if comune and _norm(comune) in zona:
        return True
    if cap and str(cap).strip() in str(offer.get("zona")):
        return True
    # Zona dichiarata ma comune non configurato/confrontabile: non
    # proporre offerte che potrebbero non essere attivabili.
    return False


def rank_offers(offers, *, fornitura, annual_consumption, index_mean,
                current_annual_total=None, comune=None, cap=None,
                tipo_preferito="tutte", today=None, limit=3) -> dict:
    """Classifica per costo totale annuo materia prima.

    Indicizzate stimate su indice medio 12 mesi + spread. Escluse e
    contate: dual fuel, non domestiche dichiarate, scadute, fuori zona,
    senza quota fissa leggibile (totale non calcolabile onestamente).
    """
    today = today or dt.date.today()
    base = {
        "disponibile": False,
        "motivo": None,
        "fornitura": fornitura,
        "consumo_annuo": annual_consumption,
        "indice_medio_12_mesi": index_mean,
        "costo_annuo_attuale_eur": current_annual_total,
        "formula": "consumo annuo × prezzo + quota fissa × 12",
        "penali_recesso_considerate": False,
        "nota_penali_recesso": NOTE_PENALI,
        "proposte": [],
        "escluse": {},
    }
    if not annual_consumption:
        return {**base, "motivo": "consumo_annuo_non_configurato"}
    if not comune and not cap:
        return {**base, "motivo": "comune_non_configurato"}
    excluded: dict[str, int] = {}
    ranked = []
    for offer in offers or []:
        def drop(reason):
            excluded[reason] = excluded.get(reason, 0) + 1

        if offer.get("fornitura") not in (None, fornitura):
            continue
        if offer.get("dual_fuel"):
            drop("dual_fuel")
            continue
        cliente = _norm(offer.get("cliente"))
        if cliente and not any(k in cliente for k in (
                "domestic", "residen", "famigli", "privat")):
            drop("non_domestica")
            continue
        if offer.get("validita_fino") and \
                offer["validita_fino"] < today.isoformat():
            drop("scaduta")
            continue
        if not _zone_ok(offer, comune, cap):
            drop("fuori_zona")
            continue
        if tipo_preferito == "fisse" and offer["tipo_prezzo"] != "fissa":
            continue
        if tipo_preferito == "indicizzate" and \
                offer["tipo_prezzo"] != "indicizzata":
            continue
        if offer.get("quota_annua_eur") is None:
            drop("quota_fissa_non_leggibile")
            continue
        raw = offer.get("prezzo") if offer["tipo_prezzo"] == "fissa" \
            else offer.get("spread")
        limits = (0, 1.5) if fornitura == "luce" else (0, 3)
        if offer["tipo_prezzo"] == "indicizzata":
            limits = (-0.2, 0.5) if fornitura == "luce" else (-0.5, 1)
        if raw is None or not limits[0] <= raw <= limits[1]:
            drop("prezzo_fuori_scala")
            continue
        if offer["tipo_prezzo"] == "fissa":
            price = offer.get("prezzo")
        else:
            if index_mean is None or offer.get("spread") is None:
                drop("spread_o_indice_mancante")
                continue
            price = index_mean + offer["spread"]
        if price is None:
            drop("prezzo_non_leggibile")
            continue
        variable = price * annual_consumption
        total = variable + offer["quota_annua_eur"]
        ranked.append({
            **offer,
            "prezzo_stimato": round(price, 6),
            "parte_variabile_annua_eur": round(variable, 2),
            "costo_totale_annuo_eur": round(total, 2),
            "differenza_vs_attuale_eur": (
                round(total - current_annual_total, 2)
                if current_annual_total is not None else None),
            "risparmio_annuo_eur": (
                round(current_annual_total - total, 2)
                if current_annual_total is not None else None),
        })
    ranked.sort(key=lambda o: o["costo_totale_annuo_eur"])
    deduped, seen = [], set()
    for offer in ranked:
        key = (_norm(offer.get("venditore")), _norm(offer.get("nome")),
               offer["tipo_prezzo"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(offer)
        if len(deduped) >= limit:
            break
    return {
        **base,
        "disponibile": bool(deduped),
        "motivo": None if deduped else "nessuna_proposta_leggibile",
        "proposte": deduped,
        "escluse": excluded,
        "miglior_risparmio_annuo_eur": (
            deduped[0]["risparmio_annuo_eur"] if deduped else None),
    }
