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
    assert compare.compare_offer(fixed_price=None, fixed_fee=None,
        indexed_fee=None, spread=0.015, consumption=270,
        series=SERIE, value_key="valore_kwh") is None
