"""Test PUN orario e costo avvio elettrodomestico (fixture GME reale)."""
import datetime as dt
import pathlib
import sys
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "custom_components"))
pkg = types.ModuleType("indici_energia")
pkg.__path__ = [str(pathlib.Path(__file__).resolve().parents[1]
                    / "custom_components" / "indici_energia")]
sys.modules.setdefault("indici_energia", pkg)
from indici_energia import compare, sources  # noqa: E402

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent


def _hourly(day=dt.date(2026, 12, 19), prices=None):
    prices = prices if prices is not None else [0.20] * 24
    return sources.hourly_series(
        [(day, h, p * 1000) for h, p in enumerate(prices)], day, day
    )


def test_hourly_series_da_fixture_gme():
    rows = sources.parse_gme_xml((HERE / "fixture_gme.xml").read_text())
    hourly = sources.hourly_series(
        rows, dt.date(2026, 12, 1), dt.date(2026, 12, 2)
    )
    assert len(hourly) == 24
    assert hourly[0] == {
        "inizio": "2026-12-01T00:00:00", "giorno": "2026-12-01",
        "ora": 0, "fascia": "F3", "valore_kwh": 0.216146,
        "valore_mwh": 216.146,
    }
    # Domani non pubblicato: nessuno slot inventato.
    assert all(i["giorno"] == "2026-12-01" for i in hourly)


def test_merge_hourly_potatura_e_fresh_vince():
    today = dt.date(2026, 12, 19)
    old = _hourly(dt.date(2026, 12, 18)) + _hourly(today, [0.30] * 24)
    fresh = _hourly(today, [0.10] * 24)
    merged = sources.merge_hourly(old, fresh, today)
    assert len(merged) == 24
    assert all(i["giorno"] == "2026-12-19" for i in merged)
    assert merged[0]["valore_kwh"] == 0.10


def test_avvio_indicizzata_ora_migliore_e_risparmio():
    # Prezzo alto ora (0,30), basso dalle 22 (0,10): 1 kW x 2 h.
    prices = [0.30] * 22 + [0.10, 0.10]
    hourly = _hourly(prices=prices) + _hourly(
        dt.date(2026, 12, 20), [0.10] * 24
    )
    r = compare.appliance_cost(
        hourly, dt.datetime(2026, 12, 19, 20, 0),
        power_w=1000, duration_minutes=120,
        tariff_type="indicizzata", spread=0.02, horizon_hours=12,
    )
    assert r["disponibile"] and r["energia_kwh"] == 2.0
    assert r["costo_ora_eur"] == round(2 * 0.32, 4)
    assert r["ora_migliore"] == "2026-12-19T22:00:00"
    assert r["costo_migliore_eur"] == round(2 * 0.12, 4)
    assert r["risparmio_eur"] == round(2 * 0.20, 4)
    assert r["attesa_ore"] == 2.0
    assert r["confronto"][0]["risparmio_vs_ora_eur"] == 0.0
    assert r["dati_fino_a"] == "2026-12-21T00:00:00"


def test_avvio_partenza_a_meta_ora_pesata():
    # 20:30, 60 minuti: metà slot 0,30 + metà slot 0,10, 1 kW, spread 0.
    prices = [0.20] * 20 + [0.30, 0.10] + [0.20] * 2
    r = compare.appliance_cost(
        _hourly(prices=prices), dt.datetime(2026, 12, 19, 20, 30),
        power_w=1000, duration_minutes=60,
        tariff_type="indicizzata", spread=0, horizon_hours=3,
    )
    assert r["disponibile"]
    assert r["costo_ora_eur"] == 0.20
    assert r["ora_migliore"] == "2026-12-19T21:00:00"
    assert r["costo_migliore_eur"] == 0.10


def test_avvio_fissa_nessuna_differenza():
    r = compare.appliance_cost(
        [], dt.datetime(2026, 12, 19, 20, 0),
        power_w=2000, duration_minutes=90,
        tariff_type="fissa", fixed_price=0.15, horizon_hours=6,
    )
    assert r["disponibile"] and r["risparmio_eur"] == 0.0
    assert r["costo_ora_eur"] == round(3.0 * 0.15, 4)
    assert "nessuna differenza" in r["messaggio"]
    assert all(o["risparmio_vs_ora_eur"] == 0.0 for o in r["confronto"])


def test_avvio_non_disponibile_dichiarato():
    now = dt.datetime(2026, 12, 19, 20, 0)
    base = dict(power_w=1000, duration_minutes=60)
    # Potenza/durata non configurate: nessun default inventato.
    r = compare.appliance_cost([], now, power_w=None,
                               duration_minutes=60)
    assert not r["disponibile"]
    assert r["motivo"] == "potenza_o_durata_non_configurata"
    # Entrambi prezzo e spread senza tipo: ambiguo, dichiarato.
    r = compare.appliance_cost([], now, fixed_price=0.15, spread=0.02,
                               **base)
    assert r["motivo"] == "tipo_tariffa_non_configurato"
    # Indicizzata senza spread.
    r = compare.appliance_cost([], now, tariff_type="indicizzata",
                               **base)
    assert r["motivo"] == "spread_non_configurato"
    # Fissa senza prezzo.
    r = compare.appliance_cost([], now, tariff_type="fissa", **base)
    assert r["motivo"] == "prezzo_fisso_non_configurato"
    # Indicizzata senza prezzi orari pubblicati.
    r = compare.appliance_cost([], now, tariff_type="indicizzata",
                               spread=0.02, **base)
    assert r["motivo"] == "dati_orari_non_disponibili"


def test_avvio_dati_mancanti_niente_stime():
    # Solo fino alle 21: avvio 20:30 per 60 min non coperto per intero.
    hourly = _hourly(prices=[0.20] * 24)[:21]
    r = compare.appliance_cost(
        hourly, dt.datetime(2026, 12, 19, 20, 30),
        power_w=1000, duration_minutes=60,
        tariff_type="indicizzata", spread=0.0, horizon_hours=12,
    )
    assert not r["disponibile"]
    assert r["motivo"] == "dati_orari_mancanti"
    assert r["dati_fino_a"] == "2026-12-19T21:00:00"
    # Orizzonte limitato ai dati: opzioni oltre fine dati escluse.
    hourly = _hourly(prices=[0.20] * 24)
    r = compare.appliance_cost(
        hourly, dt.datetime(2026, 12, 19, 22, 0),
        power_w=1000, duration_minutes=60,
        tariff_type="indicizzata", spread=0.0, horizon_hours=24,
    )
    assert r["disponibile"]
    assert [o["inizio"] for o in r["confronto"]] == [
        "2026-12-19T22:00:00", "2026-12-19T23:00:00",
    ]


def test_resolve_tariff_deduzione_solo_inequivocabile():
    assert compare.resolve_tariff("fissa", 0.15, 0.02)["tipo"] == "fissa"
    assert compare.resolve_tariff(None, 0.15, None)["fonte"] == \
        "dedotto_da_prezzo_fisso"
    assert compare.resolve_tariff(None, None, 0.02)["tipo"] == \
        "indicizzata"
    assert compare.resolve_tariff(None, 0.15, 0.02)["tipo"] is None
    assert compare.resolve_tariff("altro", None, None)["motivo"] == \
        "tipo_tariffa_non_valido"


def test_sensori_metadata_senza_warning_state_class():
    sensor = (ROOT / "custom_components/indici_energia/sensor.py").read_text()
    # monetary + measurement = warning HA: non deve ricomparire.
    assert "SensorDeviceClass.MONETARY" not in sensor
    assert "_attr_device_class" not in sensor
    assert sensor.count("SensorStateClass.MEASUREMENT") == 4
    assert 'self.suggested_object_id =' not in sensor
    for name in ("services.yaml",):
        assert (ROOT / "custom_components/indici_energia" / name).exists()
