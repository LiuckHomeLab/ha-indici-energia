"""Test parsing/aggregazione Indici Energia (fixture reali 15/12/2026)."""

import datetime as dt
import io
import pathlib
import sys
import zipfile

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[1] / "custom_components")
)
# sources importa .const: carica il package senza Home Assistant.
import importlib.util
import types

pkg = types.ModuleType("indici_energia")
pkg.__path__ = [
    str(pathlib.Path(__file__).resolve().parents[1]
        / "custom_components" / "indici_energia")
]
sys.modules["indici_energia"] = pkg
from indici_energia import sources  # noqa: E402

HERE = pathlib.Path(__file__).parent


def test_gme_xml_e_zip():
    xml = (HERE / "fixture_gme.xml").read_text()
    rows = sources.parse_gme_xml(xml)
    assert len(rows) == 24
    assert rows[0] == (dt.date(2026, 12, 1), 0, 216.146)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("20261201MGPPrezzi.xml", xml)
        z.writestr("20261201MGPPrezzi15.xml", xml)  # ignorato
    assert len(sources.parse_gme_zip(buf.getvalue())) == 24


def test_aggregazione_mensile_e_fasce():
    rows = [(dt.date(2026, 11, 2), h, 100.0) for h in range(24)]  # lunedì
    rows += [(dt.date(2026, 12, 1), h, 200.0) for h in range(24)]  # martedì
    agg = sources.aggregate_pun(rows, dt.date(2026, 12, 15))
    assert agg["2026-11"]["valore_mwh"] == 100.0
    assert agg["2026-11"]["parziale"] is False
    assert agg["2026-12"]["valore_kwh"] == 0.2
    assert agg["2026-12"]["parziale"] is True
    assert agg["2026-12"]["fasce"] == {"F1": 0.2, "F2": 0.2, "F3": 0.2}


def test_fasce():
    lun = dt.date(2026, 12, 14)
    assert sources.fascia(lun, 10) == "F1"
    assert sources.fascia(lun, 7) == "F2"
    assert sources.fascia(lun, 20) == "F2"
    assert sources.fascia(lun, 3) == "F3"
    assert sources.fascia(dt.date(2026, 12, 12), 10) == "F2"  # sabato
    assert sources.fascia(dt.date(2026, 12, 13), 10) == "F3"  # domenica
    assert sources.fascia(dt.date(2026, 12, 25), 10) == "F3"  # Natale
    assert sources.easter_monday(2026) == dt.date(2026, 4, 6)


def test_arera():
    serie = sources.parse_arera((HERE / "fixture_arera.html").read_text())
    assert serie["2026-11"]["valore_mwh"] == 90.1233
    assert serie["2026-11"]["valore_smc"] == 0.964319
    assert serie["2026-10"]["valore_smc"] == 0.945436
    assert len(serie) >= 24


def test_ameconviene_e_conversione():
    stima = sources.parse_ameconviene((HERE / "fixture_ame.html").read_text())
    assert stima["mese"] == "2026-12"
    assert stima["valore_smc"] == 0.914
    assert stima["stima"] is True
    assert sources.psv_smc_from_mwh(90.1233) == 0.964319


def test_variazioni():
    serie = [
        {"mese": "2025-12", "v": 0.1},
        {"mese": "2026-11", "v": 0.2},
        {"mese": "2026-12", "v": 0.22},
    ]
    var = sources.variations(serie, "v")
    assert var["variazione_mese_pct"] == 10.0
    assert var["variazione_anno_pct"] == 120.0
