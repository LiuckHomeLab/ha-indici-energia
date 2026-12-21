"""Test statici card: allineamento versioni e sezione orario/avvio."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "indici_energia"
CARD = (PKG / "frontend" / "indici-energia-card.js").read_text()


def test_versioni_allineate():
    # Manifest, VERSION integrazione (registra la risorsa card con ?v=)
    # e VERSION card devono coincidere, altrimenti i telefoni servono
    # la card vecchia dalla cache.
    manifest = json.loads((PKG / "manifest.json").read_text())
    const = re.search(r'VERSION = "([^"]+)"',
                      (PKG / "const.py").read_text()).group(1)
    card = re.search(r'const VERSION = "([^"]+)"', CARD).group(1)
    assert manifest["version"] == const == card
    assert (ROOT / f"RELEASE-{manifest['version']}.md").exists()


def test_sezione_orario_avvio():
    # Sensori backend 0.4.0 e stati dichiarati, mai valori stimati.
    assert "sensor.indici_energia_pun_orario" in CARD
    assert ("sensor.indici_energia_costo_avvio_elettrodomestico"
            in CARD)
    for testo in ("PUN orario", "domani: ", "non ancora pubblicato",
                  "Costo avvio elettrodomestico", "Ora migliore",
                  "Risparmio stimato", "qualsiasi ora",
                  "dati orari non disponibili",
                  "Costo avvio non disponibile",
                  "potenza_o_durata_non_configurata",
                  "dati_orari_mancanti", "mostra_orario"):
        assert testo in CARD, testo


def test_nessun_default_personale_in_card():
    # Potenza/durata/tariffa le sceglie l'utente nelle opzioni:
    # la card non deve inventare valori di esempio come default.
    assert "potenza_w: 1000" not in CARD
    assert "durata_minuti: 120" not in CARD
    assert "spread_kwh: 0.02" not in CARD


def test_editor_visivo_e_selettore():
    # Editor getConfigElement con opzioni reali, chiavi ignote preservate
    # (spread da config), selettore con anteprima e stub sensato.
    assert "static getConfigElement()" in CARD
    assert 'document.createElement("indici-energia-card-editor")' in CARD
    assert 'customElements.define("indici-energia-card-editor"' in CARD
    for campo in ("mostra_orario", "spread_luce", "spread_gas",
                  "fornitore_luce", "fornitore_gas", "pun_entity",
                  "psv_entity", "pun_orario_entity", "costo_avvio_entity"):
        assert f'name: "{campo}"' in CARD, campo
    assert "{ ...(config || {}) }" in CARD  # chiavi ignote preservate
    assert "delete out[f.name]" in CARD     # vuoti/default rimossi
    assert "preview: true" in CARD
    assert 'name: "Indici Energia"' in CARD
    assert "getStubConfig() { return { mostra_orario: true }; }" in CARD
    # Registrazione selettore senza doppioni a script rieseguito.
    assert 'customCards.some(c => c.type === "indici-energia-card")' in CARD
