"""Test proposte ARERA: ranking costo totale, parser SII/PLACET."""
import datetime as dt, pathlib, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "custom_components"))
pkg = types.ModuleType("indici_energia")
pkg.__path__ = [str(pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "indici_energia")]
sys.modules.setdefault("indici_energia", pkg)
from indici_energia import offers  # noqa: E402

def _offer(nome, tipo, prezzo=None, spread=None, quota=72, **kw):
    return {"venditore": "Venditore", "nome": nome, "codice": nome,
            "fornitura": "gas", "tipo_prezzo": tipo, "prezzo": prezzo,
            "spread": spread, "indice": None, "quota_annua_eur": quota,
            "quota_mese_eur": quota / 12 if quota is not None else None, "validita_fino": None,
            "durata_mesi": None, "link": None, "zona": None,
            "cliente": "domestico", "dual_fuel": False, **kw}

def test_rank_total_cost_and_penalties_note():
    ranked = offers.rank_offers([
        _offer("prezzo-basso-quota-alta", "fissa", prezzo=0.58, quota=216),
        _offer("prezzo-alto-quota-bassa", "fissa", prezzo=0.65, quota=54),
        _offer("indicizzata", "indicizzata", spread=0.045, quota=54),
    ], fornitura="gas", annual_consumption=960, index_mean=0.601,
        current_annual_total=700, comune="Mozzecane",
        today=dt.date(2026, 12, 21))
    names = [o["nome"] for o in ranked["proposte"]]
    assert names[0] == "indicizzata"  # (0,601+0,045)*960+54 = 674,16
    assert names[1] == "prezzo-alto-quota-bassa"  # 678 < 772,80
    assert ranked["proposte"][1]["costo_totale_annuo_eur"] == 678.0
    assert ranked["penali_recesso_considerate"] is False
    assert "penali" in ranked["nota_penali_recesso"]
    assert "quota fissa × 12" in ranked["formula"]

def test_rank_exclusions_declared():
    ranked = offers.rank_offers([
        _offer("scaduta", "fissa", prezzo=0.5, validita_fino="2026-01-01"),
        _offer("dual", "fissa", prezzo=0.5, dual_fuel=True),
        _offer("fuori", "fissa", prezzo=0.5, zona="Roma"),
        _offer("senza-quota", "fissa", prezzo=0.5, quota=None),
    ], fornitura="gas", annual_consumption=960, index_mean=0.6,
        comune="Mozzecane", today=dt.date(2026, 12, 21))
    assert ranked["disponibile"] is False
    assert ranked["escluse"]["scaduta"] == 1
    assert ranked["escluse"]["dual_fuel"] == 1
    assert ranked["escluse"]["fuori_zona"] == 1

def test_parse_sii_xml_real_schema():
    # Tracciato SII reale (namespace, codici, DATA_FINE con ora):
    # campione ridotto costruito sullo schema documentato, valori
    # di esempio. Prima della 0.6.1 questa offerta veniva esclusa
    # come non domestica (TIPO_CLIENTE=01 non decodificato).
    xml = """<?xml version="1.0"?>
    <ListaOfferteMercatoLibero
      xmlns="http://www.acquirenteunico.it/schemas/SII_AU/OffertaRetail/01">
    <offerta>
      <IdentificativiOfferta><PIVA_UTENTE>01234567890</PIVA_UTENTE>
        <COD_OFFERTA>CODML1</COD_OFFERTA></IdentificativiOfferta>
      <DettaglioOfferta><TIPO_MERCATO>02</TIPO_MERCATO>
        <TIPO_CLIENTE>01</TIPO_CLIENTE><TIPO_OFFERTA>02</TIPO_OFFERTA>
        <NOME_OFFERTA>Flex Gas</NOME_OFFERTA><DURATA>12</DURATA>
        <Contatti><URL_OFFERTA>https://example.it/gas</URL_OFFERTA>
        </Contatti></DettaglioOfferta>
      <RiferimentiPrezzoEnergia><IDX_PREZZO_ENERGIA>13</IDX_PREZZO_ENERGIA>
      </RiferimentiPrezzoEnergia>
      <ValiditaOfferta><DATA_INIZIO>01/12/2026_00:00:00</DATA_INIZIO>
        <DATA_FINE>31/01/2027_23:59:59</DATA_FINE></ValiditaOfferta>
      <ComponenteImpresa><NOME>Quota fissa</NOME><TIPOLOGIA>01</TIPOLOGIA>
        <MACROAREA>01</MACROAREA>
        <IntervalloPrezzi><FASCIA_COMPONENTE>01</FASCIA_COMPONENTE>
          <PREZZO>72</PREZZO><UNITA_MISURA>01</UNITA_MISURA>
        </IntervalloPrezzi></ComponenteImpresa>
      <ComponenteImpresa><NOME>Spread</NOME><TIPOLOGIA>01</TIPOLOGIA>
        <MACROAREA>04</MACROAREA>
        <IntervalloPrezzi><FASCIA_COMPONENTE>01</FASCIA_COMPONENTE>
          <PREZZO>0.045</PREZZO><UNITA_MISURA>04</UNITA_MISURA>
        </IntervalloPrezzi></ComponenteImpresa>
      <ComponenteImpresa><NOME>Opzionale</NOME><TIPOLOGIA>02</TIPOLOGIA>
        <MACROAREA>04</MACROAREA>
        <IntervalloPrezzi><FASCIA_COMPONENTE>01</FASCIA_COMPONENTE>
          <PREZZO>0.5</PREZZO><UNITA_MISURA>04</UNITA_MISURA>
        </IntervalloPrezzi></ComponenteImpresa>
    </offerta></ListaOfferteMercatoLibero>"""
    parsed = offers.parse_offers(xml)  # nessun hint: decide TIPO_MERCATO
    assert len(parsed) == 1
    offer = parsed[0]
    assert offer["fornitura"] == "gas"
    assert offer["cliente"] == "domestico"
    assert offer["tipo_prezzo"] == "indicizzata"
    assert offer["spread"] == 0.045  # opzionale esclusa
    assert offer["quota_annua_eur"] == 72
    assert offer["partita_iva"] == "01234567890"
    assert offer["indice"] == "PSV"
    assert offer["validita_fino"] == "2027-01-31"
    ranked = offers.rank_offers(
        parsed, fornitura="gas", annual_consumption=960,
        index_mean=0.601, comune="Mozzecane", cap="37060",
        today=dt.date(2026, 12, 21))
    assert ranked["disponibile"] is True
    # (0,601+0,045)*960+72 = 692,16
    assert ranked["proposte"][0]["costo_totale_annuo_eur"] == 692.16
    # La stessa offerta non deve comparire tra le proposte luce.
    ranked_luce = offers.rank_offers(
        parsed, fornitura="luce", annual_consumption=3240,
        index_mean=0.158, comune="Mozzecane", cap="37060",
        today=dt.date(2026, 12, 21))
    assert ranked_luce["disponibile"] is False

_PLACET_HEAD_LUCE = (
    "denominazione,codice_fiscale,p_iva,url_sito_venditore,telefono,"
    "nome_offerta,cod_offerta,url_offerta,modalita_attivazione,"
    "modalita_pagamento,data_inizio,data_fine,tipo_cliente,tipo_offerta,"
    "p_fix_f,p_fix_v,p_vol_f1,p_vol_f2,p_vol_f3,p_vol_bf1,p_vol_bf23,"
    "p_vol_mono,alpha,regione,provincia,comune\n")
_PLACET_HEAD_GAS = (
    "denominazione,codice_fiscale,p_iva,url_sito_venditore,telefono,"
    "nome_offerta,cod_offerta,url_offerta,modalita_attivazione,"
    "modalita_pagamento,data_inizio,data_fine,tipo_cliente,tipo_offerta,"
    "p_fix_f,p_fix_v,p_vol,alpha,regione,provincia,comune\n")

def test_parse_placet_csv_real_schema():
    # Colonne reali PLACET: prima della 0.6.1 quota/prezzo risultavano
    # non leggibili (p_fix_*/p_vol_*/alpha ignorati) e tutte le
    # PLACET venivano escluse.
    luce = _PLACET_HEAD_LUCE + (
        "Venditore X,0123,01234567890,https://x.it,,PLACET Fissa Luce,"
        "CODPL1,https://x.it/p,qualsiasi,Domiciliazione,01/12/2026,"
        "31/01/2027,domestico,prezzo fisso,85,0,0,0,0,0.13,0.12,"
        "0.125,0,,,\n")
    parsed = offers.parse_offers(luce, hint="luce")
    assert len(parsed) == 1
    assert parsed[0]["venditore"] == "Venditore X"
    assert parsed[0]["partita_iva"] == "01234567890"
    assert parsed[0]["fornitura"] == "luce"
    assert parsed[0]["prezzo"] == 0.125  # monorario, zeri segnaposto
    assert parsed[0]["quota_annua_eur"] == 85
    assert parsed[0]["validita_fino"] == "2027-01-31"
    ranked = offers.rank_offers(
        parsed, fornitura="luce", annual_consumption=3240,
        index_mean=0.158, comune="Mozzecane", cap="37060",
        today=dt.date(2026, 12, 21))
    assert ranked["proposte"][0]["costo_totale_annuo_eur"] == 490.0

    gas = _PLACET_HEAD_GAS + (
        "Venditore X,0123,01234567890,https://x.it,,PLACET Variabile Gas,"
        "CODPG1,https://x.it/g,qualsiasi,Domiciliazione,01/12/2026,"
        "31/01/2027,domestico,prezzo variabile,0,60,0,0.05,,,\n")
    parsed_gas = offers.parse_offers(gas, hint="gas")
    assert parsed_gas[0]["fornitura"] == "gas"
    assert parsed_gas[0]["tipo_prezzo"] == "indicizzata"
    assert parsed_gas[0]["spread"] == 0.05  # alpha
    assert parsed_gas[0]["quota_annua_eur"] == 60  # p_fix_v

def test_placet_zone_codes_excluded_counted():
    gas = _PLACET_HEAD_GAS + (
        "Venditore Locale,0123,01234567890,https://x.it,,PLACET Gas,"
        "CODPG2,https://x.it/g,qualsiasi,Domiciliazione,01/12/2026,"
        "31/01/2027,domestico,prezzo variabile,0,60,0,0.05,05,,\n")
    ranked = offers.rank_offers(
        offers.parse_offers(gas, hint="gas"), fornitura="gas",
        annual_consumption=960, index_mean=0.601,
        comune="Mozzecane", cap="37060", today=dt.date(2026, 12, 21))
    # Zona dichiarata solo con codice regione: non verificabile.
    assert ranked["disponibile"] is False
    assert ranked["escluse"]["fuori_zona"] == 1

def test_select_catalog_links_latest_day_only():
    html = """
    <a href="/portaleOfferte/resources/cms/documents/abc123.csv">storici</a>
    <a href="/x/PO_Parametri_E_20261221.csv">parametri</a>
    <a href="/x/PO_Offerte_E_PLACET_20261220.csv">ieri</a>
    <a href="/x/PO_Offerte_E_PLACET_20261221.csv">oggi</a>
    <a href="/x/PO_Offerte_G_MLIBERO_20261221.xml">gas ml</a>
    <a href="/x/PO_Offerte_D_MLIBERO_20261221.xml">dual ml</a>
    """
    links = offers.select_catalog_links(
        html, "https://www.ilportaleofferte.it/portaleOfferte/it/open-data.page")
    assert links == [
        ("https://www.ilportaleofferte.it/x/PO_Offerte_D_MLIBERO_20261221.xml", None),
        ("https://www.ilportaleofferte.it/x/PO_Offerte_E_PLACET_20261221.csv", "luce"),
        ("https://www.ilportaleofferte.it/x/PO_Offerte_G_MLIBERO_20261221.xml", "gas"),
    ]

def test_rank_withdrawal_penalty_first_year_and_new_offer_charge():
    offer = _offer("fissa", "fissa", prezzo=0.65, quota=54,
                   onere_recesso_nuova_presente=True,
                   onere_recesso_nuova_eur=90,
                   onere_recesso_nuova_testo="onere massimo 90 euro")
    ranked = offers.rank_offers(
        [offer], fornitura="gas", annual_consumption=960,
        index_mean=0.601, current_annual_total=778,
        comune="Mozzecane", today=dt.date(2026, 12, 21),
        withdrawal_penalty=50)
    proposal = ranked["proposte"][0]
    assert ranked["penali_recesso_considerate"] is True
    assert proposal["costo_totale_annuo_eur"] == 678.0
    assert proposal["costo_primo_anno_eur"] == 728.0
    assert proposal["risparmio_annuo_eur"] == 100.0
    assert proposal["risparmio_primo_anno_eur"] == 50.0
    assert proposal["ammortamento_penale_mesi"] == 6.0
    assert proposal["onere_recesso_nuova_eur"] == 90

def test_parse_new_offer_withdrawal_from_description():
    xml = """<ListaOfferteMercatoLibero><offerta>
      <DettaglioOfferta><TIPO_MERCATO>01</TIPO_MERCATO>
      <TIPO_CLIENTE>01</TIPO_CLIENTE><TIPO_OFFERTA>01</TIPO_OFFERTA>
      <NOME_OFFERTA>Fissa Luce</NOME_OFFERTA><DURATA>24</DURATA>
      <DESCRIZIONE>Offerta domestica. Onere di recesso anticipato:
      importo massimo pari a 90,00 euro, riducibile in ragione della
      perdita economica diretta.</DESCRIZIONE></DettaglioOfferta>
      <ComponenteImpresa><TIPOLOGIA>01</TIPOLOGIA><MACROAREA>01</MACROAREA>
      <IntervalloPrezzi><FASCIA_COMPONENTE>01</FASCIA_COMPONENTE>
      <PREZZO>72</PREZZO><UNITA_MISURA>01</UNITA_MISURA>
      </IntervalloPrezzi></ComponenteImpresa>
      <ComponenteImpresa><TIPOLOGIA>01</TIPOLOGIA><MACROAREA>02</MACROAREA>
      <IntervalloPrezzi><FASCIA_COMPONENTE>01</FASCIA_COMPONENTE>
      <PREZZO>0.15</PREZZO><UNITA_MISURA>03</UNITA_MISURA>
      </IntervalloPrezzi></ComponenteImpresa>
    </offerta></ListaOfferteMercatoLibero>"""
    parsed = offers.parse_offers(xml)
    assert parsed[0]["onere_recesso_nuova_presente"] is True
    assert parsed[0]["onere_recesso_nuova_eur"] == 90.0
    assert "recesso anticipato" in parsed[0]["onere_recesso_nuova_testo"]
