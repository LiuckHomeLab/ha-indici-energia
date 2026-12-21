"""Proposte cambio offerta da Open Data Portale Offerte (logica pura).

Il parser è volutamente tollerante sui nomi dei tag XML/JSON dei
cataloghi giornalieri (mercato libero e PLACET): cerca gli elementi
offerta e ne estrae i campi per sinonimi normalizzati. Un'offerta
entra in classifica solo se prezzo/spread e quota fissa sono leggibili:
il costo totale annuo è consumo annuo × prezzo + quota fissa × 12,
mai il solo prezzo unitario. Penale del contratto attuale inclusa solo se inserita
manualmente; onere della nuova offerta mostrato se negli Open Data.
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
    "penali o costi di recesso dal contratto attuale inclusa solo se "
    "inserita manualmente nelle opzioni; vuoto = non considerata."
)
NOTE_PENALI_NUOVE = (
    "Onere di recesso della nuova offerta mostrato quando presente "
    "negli Open Data; verificare sempre scheda sintetica/CTE."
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
    # Tracciato SII: "31/01/2027_23:59:59"; PLACET: "31/01/2027".
    text = str(value).strip().split("_")[0].split(" ")[0][:10]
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
                  "tipo_servizio"),
    "tipo_prezzo": ("tipo_prezzo", "tipologia_prezzo", "prezzo_tipo",
                    "modalita_prezzo", "tipo_offerta", "price_type"),
    "prezzo": ("pvol", "prezzo_fisso", "prezzo_energia", "prezzo_materia_prima",
               "corrispettivo_energia", "prezzo_unitario", "prezzo",
               "price", "costo_consumo"),
    "spread": ("pvol", "spread", "margine", "corrispettivo_spread",
               "componente_spread", "delta"),
    "indice": ("indice", "indice_riferimento", "idx_prezzo_energia",
               "index"),
    "quota_annua": ("pfix", "quota_fissa_annua", "corrispettivo_fisso_annuo",
                    "quota_annua", "cvs_annuo", "quota_fissa_anno",
                    "fixed_fee_year"),
    "quota_mese": ("quota_fissa_mese", "quota_fissa_mensile",
                   "corrispettivo_fisso_mese", "quota_mese",
                   "fixed_fee_month"),
    "quota": ("quota_fissa", "corrispettivo_fisso", "cvs",
              "componente_fissa", "fixed_fee"),
    "validita": ("data_fine", "data_fine_sottoscrivibilita", "fine_sottoscrivibilita", "validita_fino", "data_fine_validita", "fine_validita",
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
    "penale_nuova": ("onere_recesso_anticipato", "penale_recesso",
                     "costo_recesso", "importo_recesso",
                     "onere_recesso", "recesso_anticipato"),
}


def _pick(fields: dict, key: str):
    for name in _SYNONYMS[key]:
        if fields.get(name) not in (None, ""):
            return fields[name]
    # Match parziale: tag contenente il sinonimo più specifico.
    # Sinonimi corti esclusi: "area" matcherebbe MACROAREA,
    # "cap"/"url" tag estranei del tracciato SII.
    for name in _SYNONYMS[key]:
        if len(name) < 6:
            continue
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


# Codici tracciato SII "Trasmissione Offerte Mercato Retail".
_TIPO_MERCATO = {"01": "luce", "02": "gas", "03": "dual"}
_TIPO_CLIENTE = {"01": "domestico", "02": "altri usi",
                 "03": "condominio uso domestico"}
_INDICI = {"01": "PUN", "08": "PUN", "12": "PUN", "02": "TTF",
           "09": "TTF", "14": "TTF", "03": "PSV", "10": "PSV",
           "13": "PSV", "04": "Psbil", "11": "Psbil", "15": "Psbil",
           "05": "PE", "06": "CMEM", "07": "Pfor", "99": "altro"}


def _piva(fields):
    for key in ("piva_utente", "p_iva", "partita_iva", "partitaiva",
                "piva", "codice_fiscale_venditore"):
        if fields.get(key) not in (None, ""):
            return str(fields[key]).strip()
    return None


def _withdrawal_info(fields: dict) -> dict:
    """Onere recesso nuova offerta da campo strutturato o descrizione.

    Gli Open Data lo espongono spesso solo nel testo descrittivo
    comunicato dal venditore: si conserva un estratto fedele e si
    estrae un massimo solo con formulazioni inequivocabili.
    """
    raw = _pick(fields, "penale_nuova")
    amount = _num(raw)
    text = str(raw or "").strip()
    if amount is not None and 0 <= amount <= 10000:
        return {"onere_recesso_nuova_eur": round(amount, 2),
                "onere_recesso_nuova_testo": text or None,
                "onere_recesso_nuova_presente": amount > 0}
    candidates = [str(v).strip() for v in fields.values()
                  if isinstance(v, str) and len(v.strip()) >= 40]
    for candidate in candidates:
        low = candidate.lower()
        if "recesso anticipato" not in low and "penale" not in low:
            continue
        start = max(0, min([i for i in (low.find("recesso anticipato"),
                                        low.find("penale")) if i >= 0]) - 80)
        excerpt = re.sub(r"\s+", " ", candidate[start:start + 700]).strip()
        patterns = [
            r"(?:massimo|fino a|non (?:potr[aà]|superare))[^€0-9]{0,60}(?:€|euro)?\s*([0-9]+(?:[.,][0-9]{1,2})?)\s*(?:€|euro)",
            r"penale(?:\s+di|\s+pari a)?\s*(?:€|euro)?\s*([0-9]+(?:[.,][0-9]{1,2})?)\s*(?:€|euro)",
            r"([0-9]+(?:[.,][0-9]{1,2})?)\s*(?:€|euro)\s*(?:×|x|per)\s*(?:n[°ºo.]?\s*)?mesi",
        ]
        found = None
        for pattern in patterns:
            match = re.search(pattern, excerpt, re.I)
            if match:
                found = _num(match.group(1))
                break
        return {"onere_recesso_nuova_eur": found,
                "onere_recesso_nuova_testo": excerpt,
                "onere_recesso_nuova_presente": True}
    return {"onere_recesso_nuova_eur": None,
            "onere_recesso_nuova_testo": None,
            "onere_recesso_nuova_presente": False}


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
    mercato = _TIPO_MERCATO.get(
        str(fields.get("tipo_mercato") or "").strip().zfill(2))
    cliente_raw = _pick(fields, "cliente")
    cliente = _TIPO_CLIENTE.get(
        str(cliente_raw or "").strip().zfill(2),
        str(cliente_raw).strip() if cliente_raw else None)
    indice_raw = _pick(fields, "indice")
    indice = _INDICI.get(
        str(indice_raw or "").strip().zfill(2),
        str(indice_raw).strip() if indice_raw else None)
    durata = _num(_pick(fields, "durata"))
    return {
        "venditore": str(venditore or "").strip() or None,
        "nome": str(nome or "").strip() or None,
        "codice": (str(_pick(fields, "codice")).strip()
                   if _pick(fields, "codice") else None),
        "partita_iva": _piva(fields),
        "fornitura": (mercato if mercato in ("luce", "gas")
                      else _commodity(_pick(fields, "fornitura"), hint)),
        "tipo_prezzo": tipo,
        "prezzo": prezzo if tipo == "fissa" else None,
        "spread": spread if tipo == "indicizzata" else None,
        "indice": indice,
        "quota_annua_eur": quota_annua,
        "quota_mese_eur": (
            round(quota_annua / 12, 4) if quota_annua is not None else None),
        "validita_fino": _date(_pick(fields, "validita")),
        # DURATA -1 nel tracciato SII = prezzo senza scadenza fissa.
        "durata_mesi": durata if durata and durata > 0 else None,
        "link": (str(_pick(fields, "link")).strip()
                 if _pick(fields, "link") else None),
        "zona": (str(_pick(fields, "zona")).strip()
                 if _pick(fields, "zona") else None),
        "zone_regioni": None,
        "zone_province": None,
        "zone_comuni": None,
        "cliente": cliente,
        "dual_fuel": mercato == "dual" or _norm(
            _pick(fields, "dual")) in (
            "1", "true", "si", "yes", "dual", "dual_fuel"),
        **_withdrawal_info(fields),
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
    # Fasce SII: 01=F1/mono, 02=F2, 03=F3, 91=F2+F3, 92=F1+F3,
    # 93=F1+F2. Pesi domestici convenzionali F1 33/F2 31/F3 36.
    # Più righe stessa fascia = periodi successivi: vale la prima.
    by_band: dict[str, float] = {}
    for fields, value in chosen:
        band = str(fields.get("fascia_componente") or "").strip().zfill(2)
        by_band.setdefault(band, value)
    weights = {"01": .33, "02": .31, "03": .36,
               "91": .67, "92": .69, "93": .64}
    if len(by_band) == 1:
        return next(iter(by_band.values()))
    if set(by_band) in ({"01", "02", "03"}, {"01", "91"},
                        {"02", "93"}, {"03", "92"}):
        return sum(by_band[b] * weights[b] for b in by_band)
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
        # TIPOLOGIA 02 = componente opzionale: non nel costo base.
        if str(cfields.get("tipologia") or "").strip().zfill(2) == "02":
            continue
        macro = str(cfields.get("macroarea") or "").strip().zfill(2)
        unit = str(cfields.get("unita_misura") or "").strip().zfill(2)
        value = _component_value(comp)
        if value is None:
            continue
        # Macroarea 01 = commercializzazione quota fissa (€/anno,
        # unità 01; unità 05 € è una tantum, esclusa). 02/04/06 =
        # quota energia/spread/FER in €/kWh (03) o €/Smc (04).
        if macro == "01" and unit == "01":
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
            "partita_iva": _piva(fields),
            "fornitura": _commodity(_pick(fields, "fornitura"), hint),
            "tipo_prezzo": tipo, "prezzo": None, "spread": None,
            "indice": None, "quota_annua_eur": None,
            "quota_mese_eur": None, "validita_fino": None,
            "durata_mesi": None, "link": None, "zona": None,
            "zone_regioni": None, "zone_province": None,
            "zone_comuni": None,
            "cliente": None, "dual_fuel": False,
            **_withdrawal_info(fields),
        }
    offer["tipo_prezzo"] = tipo
    offer["prezzo"] = unit_price if tipo == "fissa" else None
    offer["spread"] = unit_price if tipo == "indicizzata" else None
    if quota_annua is not None:
        offer["quota_annua_eur"] = quota_annua
        offer["quota_mese_eur"] = round(quota_annua / 12, 4)
    piva = offer.get("partita_iva") or _piva(fields)
    offer["partita_iva"] = piva
    if not offer.get("venditore") and piva:
        offer["venditore"] = f"P.IVA {piva}"
    if not offer.get("nome"):
        offer["nome"] = fields.get("nome_offerta") or \
            fields.get("denominazione_offerta")
    # ZoneOfferta: elenchi di codici regione/provincia/comune ISTAT.
    # Assente/vuota = offerta nazionale.
    for key, tag in (("zone_regioni", "regione"),
                     ("zone_province", "provincia"),
                     ("zone_comuni", "comune")):
        values = [(e.text or "").strip() for e in elem.iter()
                  if _norm(e.tag.split("}")[-1]) == tag
                  and (e.text or "").strip()]
        # REGIONE/PROVINCIA/COMUNE compaiono solo in ZoneOfferta.
        offer[key] = sorted(set(values)) or None
    if any(offer[k] for k in
           ("zone_regioni", "zone_province", "zone_comuni")):
        offer["zona"] = None  # conta la verifica strutturata
    return offer


def _placet_offer(fields, hint=None):
    """CSV PLACET reale: p_fix_f/p_fix_v (€/anno), p_vol_* / p_vol,
    alpha = spread delle variabili. Gli zeri sono segnaposto delle
    colonne non applicabili (fasce alternative, fisso/variabile)."""
    if "p_fix_f" not in fields and "p_fix_v" not in fields:
        return None
    tipo_text = _norm(fields.get("tipo_offerta"))
    if "variabil" in tipo_text:
        tipo = "indicizzata"
    elif "fiss" in tipo_text:
        tipo = "fissa"
    else:
        return None
    fornitura = hint
    if fornitura not in ("luce", "gas"):
        # Schema gas: colonna p_vol singola; luce: p_vol_f1 & co.
        fornitura = "gas" if "p_vol" in fields else "luce"
    quota = _num(fields.get("p_fix_v" if tipo == "indicizzata"
                            else "p_fix_f"))
    prezzo = spread = None
    if tipo == "indicizzata":
        spread = _num(fields.get("alpha"))
    elif fornitura == "gas":
        prezzo = _num(fields.get("p_vol"))
    else:
        mono = _num(fields.get("p_vol_mono"))
        bf1, bf23 = _num(fields.get("p_vol_bf1")), \
            _num(fields.get("p_vol_bf23"))
        bands = [_num(fields.get(k)) for k in
                 ("p_vol_f1", "p_vol_f2", "p_vol_f3")]
        if mono:
            prezzo = mono
        elif bf1 and bf23:
            prezzo = bf1 * .33 + bf23 * .67
        elif all(bands):
            prezzo = bands[0] * .33 + bands[1] * .31 + bands[2] * .36
    def _list(key):
        values = [v.strip() for v in
                  str(fields.get(key) or "").split(";") if v.strip()]
        return sorted(set(values)) or None
    return {
        "venditore": (fields.get("denominazione") or "").strip() or None,
        "nome": (fields.get("nome_offerta") or "").strip() or None,
        "codice": (fields.get("cod_offerta") or "").strip() or None,
        "partita_iva": _piva(fields),
        "fornitura": fornitura,
        "tipo_prezzo": tipo,
        "prezzo": prezzo,
        "spread": spread,
        "indice": None,  # PLACET variabile: PUN (luce) / PSV (gas)
        "quota_annua_eur": quota,
        "quota_mese_eur": (round(quota / 12, 4)
                           if quota is not None else None),
        "validita_fino": _date(fields.get("data_fine")),
        "durata_mesi": 12,
        "link": (fields.get("url_offerta") or "").strip() or None,
        "zona": None,
        "zone_regioni": _list("regione"),
        "zone_province": _list("provincia"),
        "zone_comuni": _list("comune"),
        "cliente": (fields.get("tipo_cliente") or "").strip() or None,
        "dual_fuel": False,
        # PLACET: onere recesso non ammesso/non esposto.
        "onere_recesso_nuova_eur": None,
        "onere_recesso_nuova_testo": None,
        "onere_recesso_nuova_presente": False,
    }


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
        offer = _placet_offer(fields, hint) or _normalize(fields, hint)
        if offer:
            offer["partita_iva"] = offer.get("partita_iva") or _piva(fields)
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
    # Solo gli elementi <offerta> veri: il contenitore radice
    # (ListaOfferteMercatoLibero) sommerebbe tutte le componenti.
    sii_elems = [e for e in root.iter()
                 if _norm(e.tag.split("}")[-1]) == "offerta"]
    if not sii_elems:
        sii_elems = [e for e in root.iter()
                     if "offert" in _norm(e.tag.split("}")[-1])]
    sii = []
    for elem in sii_elems:
        if _find_all(elem, "componenteimpresa"):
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


# File giornalieri Open Data: PO_Offerte_{E|G|D}_{PLACET|MLIBERO}_
# AAAAMMGG.{csv|xml}. Parametri e prezzi storici non sono offerte.
_CATALOG_RE = re.compile(
    r"PO_Offerte_([EGD])_(PLACET|MLIBERO)_(\d{8})\.(?:csv|xml)$",
    re.IGNORECASE)


def select_catalog_links(html: str, base_url: str) -> list[tuple[str, str | None]]:
    """(url, hint fornitura) dei cataloghi più recenti per tipo.

    La pagina può elencare più giornate e file non-offerta: si tiene
    solo la giornata più recente per ciascun tipo (E/G/D ×
    PLACET/MLIBERO). Lista vuota se il formato cambia: il chiamante
    dichiara l'errore invece di scaricare file a caso.
    """
    from urllib.parse import urljoin

    best: dict[tuple[str, str], tuple[str, str]] = {}
    for href in re.findall(r'href=["\']([^"\']+)["\']', html or "", re.I):
        match = _CATALOG_RE.search(href.split("?")[0])
        if not match:
            continue
        commodity, kind, day = (match.group(1).upper(),
                                match.group(2).upper(), match.group(3))
        key = (commodity, kind)
        if key not in best or day > best[key][1]:
            best[key] = (urljoin(base_url, href), day)
    hints = {"E": "luce", "G": "gas", "D": None}
    return [(url, hints[commodity])
            for (commodity, _kind), (url, _day) in sorted(best.items())]


def _zone_ok(offer, comune, cap) -> bool:
    regioni = offer.get("zone_regioni") or []
    province = offer.get("zone_province") or []
    comuni = offer.get("zone_comuni") or []
    if regioni or province or comuni:
        # Elenchi quasi completi = offerta di fatto nazionale.
        if len(regioni) >= 15 or len(province) >= 50 \
                or len(comuni) >= 1000:
            return True
        declared = [_norm(v) for v in regioni + province + comuni]
        if comune and _norm(comune) in declared:
            return True
        if cap and str(cap).strip() in (regioni + province + comuni):
            return True
        # Solo codici ISTAT/regione: senza tabella comune→codice non
        # è verificabile che il comune configurato sia incluso.
        # Meglio escludere e contare che proporre non attivabili.
        return False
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
                tipo_preferito="tutte", today=None, limit=3,
                withdrawal_penalty=None) -> dict:
    """Classifica per costo totale annuo materia prima.

    Indicizzate stimate su indice medio 12 mesi + spread. Escluse e
    contate: dual fuel, non domestiche dichiarate, scadute, fuori zona,
    senza quota fissa leggibile (totale non calcolabile onestamente).
    """
    today = today or dt.date.today()
    penalty = (round(float(withdrawal_penalty), 2)
               if withdrawal_penalty is not None else None)
    base = {
        "disponibile": False,
        "motivo": None,
        "fornitura": fornitura,
        "consumo_annuo": annual_consumption,
        "indice_medio_12_mesi": index_mean,
        "costo_annuo_attuale_eur": current_annual_total,
        "formula": "consumo annuo × prezzo + quota fissa × 12",
        "penali_recesso_considerate": penalty is not None,
        "penale_recesso_attuale_eur": penalty,
        "nota_penali_recesso": NOTE_PENALI,
        "nota_onere_recesso_nuove": NOTE_PENALI_NUOVE,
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
        if offer.get("fornitura") is None and not offer.get("dual_fuel"):
            # Commodity ignota: non proporla sia come luce sia gas.
            drop("fornitura_non_leggibile")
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
        if not 0 <= offer["quota_annua_eur"] <= 1000:
            drop("quota_fuori_scala")
            continue
        if offer["tipo_prezzo"] == "indicizzata" and \
                offer.get("indice") not in (None, "PUN", "PSV"):
            # TTF/Psbil/PE/CMEM: nessuna media 12 mesi disponibile,
            # stimarla col PUN/PSV sarebbe un numero inventato.
            drop("indice_non_supportato")
            continue
        raw = offer.get("prezzo") if offer["tipo_prezzo"] == "fissa" \
            else offer.get("spread")
        # Prezzo fisso 0 = segnaposto, non un'offerta gratuita.
        limits = (0.001, 1.5) if fornitura == "luce" else (0.001, 3)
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
        saving = (current_annual_total - total
                  if current_annual_total is not None else None)
        first_year = total + (penalty or 0)
        ranked.append({
            **offer,
            "prezzo_stimato": round(price, 6),
            "parte_variabile_annua_eur": round(variable, 2),
            "costo_totale_annuo_eur": round(total, 2),
            "differenza_vs_attuale_eur": (
                round(total - current_annual_total, 2)
                if current_annual_total is not None else None),
            "risparmio_annuo_eur": (
                round(saving, 2) if saving is not None else None),
            "penale_recesso_attuale_eur": penalty,
            "costo_primo_anno_eur": round(first_year, 2),
            "risparmio_primo_anno_eur": (
                round(current_annual_total - first_year, 2)
                if current_annual_total is not None else None),
            "ammortamento_penale_mesi": (
                round(penalty / (saving / 12), 1)
                if penalty and saving and saving > 0 else None),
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
        "miglior_risparmio_primo_anno_eur": (
            deduped[0]["risparmio_primo_anno_eur"] if deduped else None),
    }
