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

def test_parse_sii_xml_components_not_bands():
    xml = """<Offerte><Offerta>
      <CodiceOfferta>ABC</CodiceOfferta><NomeOfferta>Flex Gas</NomeOfferta>
      <PartitaIva>01234567890</PartitaIva>
      <DettaglioOfferta><TIPO_OFFERTA>02</TIPO_OFFERTA></DettaglioOfferta>
      <ComponenteImpresa><MACROAREA>01</MACROAREA><UNITA_MISURA>05</UNITA_MISURA>
        <IntervalloPrezzi><PREZZO>72</PREZZO></IntervalloPrezzi></ComponenteImpresa>
      <ComponenteImpresa><MACROAREA>04</MACROAREA><UNITA_MISURA>04</UNITA_MISURA>
        <IntervalloPrezzi><PREZZO>0,045</PREZZO></IntervalloPrezzi></ComponenteImpresa>
    </Offerta></Offerte>"""
    parsed = offers.parse_offers(xml, hint="gas")
    assert len(parsed) == 1
    assert parsed[0]["tipo_prezzo"] == "indicizzata"
    assert parsed[0]["spread"] == 0.045
    assert parsed[0]["quota_annua_eur"] == 72
    assert parsed[0]["partita_iva"] == "01234567890"

def test_parse_placet_csv():
    csv_text = ("Denominazione;CodiceOfferta;PFIX;PVOL;TipoPrezzo\n"
                "Venditore X;XYZ;72;0,65;fisso\n")
    parsed = offers.parse_offers(csv_text, hint="gas")
    assert len(parsed) == 1
    assert parsed[0]["venditore"] == "Venditore X"
    assert parsed[0]["prezzo"] == 0.65
    assert parsed[0]["quota_annua_eur"] == 72
