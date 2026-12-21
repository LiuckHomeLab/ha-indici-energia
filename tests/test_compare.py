"""Test logica confronto/statistiche/previsione/opzioni."""
import datetime as dt, pathlib, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "custom_components"))
pkg = types.ModuleType("indici_energia")
pkg.__path__ = [str(pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "indici_energia")]
sys.modules.setdefault("indici_energia", pkg)
from indici_energia import compare  # noqa: E402

SERIE = [
    {"mese": f"2026-{m:02d}", "valore_kwh": 0.10 + m / 100, "parziale": False}
    for m in range(1, 13)
] + [{"mese": "2027-01", "valore_kwh": 0.30, "parziale": True, "giorni": 10,
      "giornaliero": [{"giorno": f"2027-01-{d:02d}", "valore_kwh": 0.20}
                      for d in range(1, 11)]}]

def test_merge_clear_optional():
    eff = compare.merge_config({"prezzo_luce": 0.15, "months": 24},
                               {"prezzo_luce": None})
    assert "prezzo_luce" not in eff and eff["months"] == 24
    eff = compare.merge_config({"prezzo_luce": 0.15}, {"prezzo_luce": 0.12})
    assert eff["prezzo_luce"] == 0.12

def test_stats_closed_only():
    s = compare.series_stats(SERIE, "valore_kwh")
    assert s["mesi_media"] == 12
    assert s["minimo"] == {"mese": "2026-01", "valore": 0.11}
    assert s["massimo"]["valore"] == 0.22  # parziale escluso

def test_forecast_last7():
    f = compare.forecast_pun(SERIE, dt.date(2027, 1, 10))
    assert f["stima"] and f["giorni_mese"] == 31
    expected = (0.30 * 10 + 0.20 * 21) / 31
    assert abs(f["valore_kwh_stimato"] - expected) < 1e-6

def test_compare_alert_closed_month():
    # Ultimo chiuso 0.22 + spread 0.015 = 0.235 > fisso 0.1496: no alert.
    c = compare.compare_offer(fixed_price=0.1496, fixed_fee=6,
        indexed_fee=None, spread=0.015, consumption=270,
        series=SERIE, value_key="valore_kwh")
    assert c["mese_indice"] == "2026-12" and not c["conviene_valutare_cambio"]
    assert c["risparmio_mese_eur"] < 0
    # Fisso alto: alert e risparmio positivo.
    c2 = compare.compare_offer(fixed_price=0.30, fixed_fee=6,
        indexed_fee=8, spread=0.015, consumption=270,
        series=SERIE, value_key="valore_kwh")
    assert c2["conviene_valutare_cambio"] and c2["risparmio_mese_eur"] > 0
    c3 = compare.compare_offer(fixed_price=None, fixed_fee=None,
        indexed_fee=None, spread=0.015, consumption=270,
        series=SERIE, value_key="valore_kwh")
    assert c3["disponibile"] is False  # dichiarato, non inventato

def test_compare_unavailable_declared():
    base = dict(fixed_fee=6, indexed_fee=None, consumption=270,
                series=SERIE, value_key="valore_kwh")
    c = compare.compare_offer(fixed_price=None, spread=0.015, **base)
    assert c["disponibile"] is False
    assert c["motivo"] == "prezzo_fisso_non_configurato"
    c = compare.compare_offer(fixed_price=0.15, spread=None, **base)
    assert c["motivo"] == "spread_non_configurato"
    c = compare.compare_offer(fixed_price=0.15, spread=0.015,
                              **{**base, "series": []})
    assert c["motivo"] == "indice_mese_chiuso_non_disponibile"
    # Spread 0 è un valore valido, non "mancante".
    c = compare.compare_offer(fixed_price=0.30, spread=0, **base)
    assert c["disponibile"] and c["prezzo_indicizzato"] == 0.22

def test_compare_annual_and_zero_consumption():
    c = compare.compare_offer(fixed_price=0.30, fixed_fee=6, indexed_fee=8,
        spread=0.015, consumption=270, series=SERIE, value_key="valore_kwh")
    assert c["base_annuo"] == "ultimo_mese_chiuso_x12"
    assert abs(c["risparmio_annuo_eur"] - c["risparmio_mese_eur"] * 12) < 0.02
    assert abs(c["costo_annuo_fisso_eur"] - c["costo_mese_fisso_eur"] * 12) < 0.02
    # Consumo 0 dichiarato: costi = sole quote fisse.
    c0 = compare.compare_offer(fixed_price=0.30, fixed_fee=6, indexed_fee=8,
        spread=0.015, consumption=0, series=SERIE, value_key="valore_kwh")
    assert c0["costo_mese_fisso_eur"] == 6 and c0["risparmio_mese_eur"] == -2
    # Consumo non configurato: niente costi inventati.
    cn = compare.compare_offer(fixed_price=0.30, fixed_fee=6, indexed_fee=None,
        spread=0.015, consumption=None, series=SERIE, value_key="valore_kwh")
    assert cn["disponibile"] and "costo_mese_fisso_eur" not in cn
    assert cn["denominatore_consumo"] == "non configurato"

def test_resolve_consumption_priority():
    # Sensore reale vince sul manuale; denominatore dichiarato.
    i = compare.resolve_consumption(entity_value=312.5,
        entity_id="sensor.consumo_mensile", manual=270, unit="kWh")
    assert i["consumo_mese"] == 312.5
    assert i["consumo_fonte"] == "sensore:sensor.consumo_mensile"
    assert "312.5 kWh/mese" in i["denominatore_consumo"]
    # Sensore illeggibile: fallback manuale dichiarato.
    i = compare.resolve_consumption(entity_value=None,
        entity_id="sensor.consumo_mensile", manual=270, unit="kWh")
    assert i["consumo_mese"] == 270 and i["consumo_fonte"] == "manuale"
    assert i["sensore_consumo_non_disponibile"] is True
    # Niente sensore né manuale: nessun default inventato.
    i = compare.resolve_consumption(entity_value=None, entity_id=None,
                                    manual=None, unit="Smc")
    assert i["consumo_mese"] is None and i["consumo_fonte"] is None
    assert "non configurato" in i["denominatore_consumo"]

def test_expiry_status():
    today = dt.date(2026, 12, 19)
    assert compare.expiry_status(None, today, 30) is None
    assert compare.expiry_status("", today, 30) is None
    assert compare.expiry_status("non-una-data", today, 30) is None
    s = compare.expiry_status("2027-06-30", today, 30)
    assert s["giorni_alla_scadenza"] == (dt.date(2027, 6, 30) - today).days
    assert not s["promemoria_attivo"] and not s["scaduta"]
    s = compare.expiry_status("2027-01-18", today, 30)  # esattamente 30 giorni
    assert s["giorni_alla_scadenza"] == 30 and s["promemoria_attivo"]
    s = compare.expiry_status("2026-12-19", today, 30)
    assert s["giorni_alla_scadenza"] == 0 and s["promemoria_attivo"]
    s = compare.expiry_status("2026-12-01", today, 30)
    assert s["giorni_alla_scadenza"] == -18 and s["scaduta"]
    assert s["promemoria_attivo"]
    # Anticipo 0: promemoria solo dal giorno di scadenza.
    assert not compare.expiry_status("2026-12-20", today, 0)["promemoria_attivo"]
    assert compare.parse_date(dt.date(2027, 1, 1)) == dt.date(2027, 1, 1)

def test_clear_all_optional_keys():
    optional = [
        "prezzo_luce", "quota_luce", "quota_indicizzata_luce",
        "scadenza_tariffa_luce", "consumo_luce_entity", "consumo_luce_kwh",
        "spread_luce", "prezzo_gas", "quota_gas", "quota_indicizzata_gas",
        "scadenza_tariffa_gas", "consumo_gas_entity", "consumo_gas_smc",
        "spread_gas", "billy_entity", "notify_service",
        "tipo_tariffa_luce", "potenza_avvio_w", "durata_avvio_minuti",
    ]
    data = {k: "x" for k in optional} | {"months": 24}
    eff = compare.merge_config(data, {k: None for k in optional})
    assert all(k not in eff for k in optional) and eff["months"] == 24

def test_version_alignment():
    import json, re
    root = pathlib.Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "custom_components/indici_energia"
                           / "manifest.json").read_text())
    const = (root / "custom_components/indici_energia/const.py").read_text()
    card = (root / "custom_components/indici_energia/frontend"
            / "indici-energia-card.js").read_text()
    assert re.search(rf'VERSION = "{manifest["version"]}"', const)
    assert f'VERSION = "{manifest["version"]}"' in card
    assert (root / f'RELEASE-{manifest["version"]}.md').exists()
    for name in ("strings.json", "translations/it.json",
                 "translations/en.json"):
        json.loads((root / "custom_components/indici_energia" / name)
                   .read_text())

def test_compare_bidirectional_gas_indexed_to_fixed():
    serie = [{"mese": f"2026-{m:02d}", "valore_smc": 0.60, "parziale": False}
             for m in range(1, 12)] + [
        {"mese": "2026-12", "valore_smc": 0.964, "parziale": False}]
    c = compare.compare_offer(
        fixed_price=0.65, fixed_fee=4.5, indexed_fee=4.5, spread=0.045,
        consumption=80, series=serie, value_key="valore_smc",
        current_type="indicizzata")
    assert c["tipo_attuale"] == "indicizzata"
    assert c["tipo_alternativa"] == "fissa"
    assert abs(c["prezzo_attuale"] - 1.009) < 1e-9
    assert c["conviene_valutare_cambio"] is True
    assert c["risparmio_cambio_mese_eur"] > 0
    assert c["pareggio_prezzo_fisso"] == 1.009
    assert len(c["storico_confronto"]) == 6
    assert c["penali_recesso_considerate"] is False
    assert "penali" in c["nota_penali_recesso"]

def test_compare_total_cost_not_unit_price():
    # Alternativa indicizzata con prezzo unitario più basso ma quota
    # alta: a costo totale non conviene.
    c = compare.compare_offer(
        fixed_price=0.20, fixed_fee=0, indexed_fee=50, spread=0.0,
        consumption=100, series=SERIE, value_key="valore_kwh",
        current_type="fissa")
    # Ultimo chiuso 0,22 > 0,20: usa serie con indice basso.
    serie = [{"mese": "2026-12", "valore_kwh": 0.10, "parziale": False}]
    c = compare.compare_offer(
        fixed_price=0.20, fixed_fee=0, indexed_fee=50, spread=0.0,
        consumption=100, series=serie, value_key="valore_kwh",
        current_type="fissa")
    assert c["prezzo_alternativa"] < c["prezzo_attuale"]
    assert c["conviene_valutare_cambio"] is False

def test_compare_partial_indexed_without_fixed_alternative():
    # Caso Luca: gas indicizzato configurato, nessuna fissa manuale.
    # Il confronto manuale è incompleto, ma prezzo attuale, media e
    # pareggio devono restare disponibili per card e proposte ARERA.
    serie = [{"mese": "2025-12", "valore_smc": 0.60,
              "parziale": False}] + [
        {"mese": f"2026-{m:02d}", "valore_smc": 0.60,
         "parziale": False} for m in range(1, 11)] + [
        {"mese": "2026-11", "valore_smc": 0.964, "parziale": False}]
    c = compare.compare_offer(
        fixed_price=None, fixed_fee=None, indexed_fee=4.5, spread=0.05,
        consumption=55, series=serie, value_key="valore_smc",
        current_type="indicizzata")
    assert c["disponibile"] is False
    assert c["motivo"] == "prezzo_fisso_alternativo_non_configurato"
    assert c["prezzo_attuale"] == 1.014
    assert c["prezzo_alternativa"] is None
    assert c["quota_attuale"] == 4.5
    assert c["indice_media_12_mesi"] is not None
    assert c["prezzo_indicizzato_media_12_mesi"] is not None
    assert c["pareggio_prezzo_fisso"] is not None
