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
    for testo in ("PUN orario", "Domani:", "non ancora pubblicato",
                  "Costo avvio elettrodomestico", "Ora migliore",
                  "Risparmio stimato", "qualsiasi ora",
                  "Prezzi orari GME non disponibili",
                  "Non disponibile:", "mostra_orario"):
        assert testo in CARD, testo


def test_nessun_default_personale_in_card():
    # Potenza/durata/tariffa le sceglie l'utente nelle opzioni:
    # la card non deve inventare valori di esempio come default.
    assert "potenza_w: 1000" not in CARD
    assert "durata_minuti: 120" not in CARD
    assert "spread_kwh: 0.02" not in CARD


def test_editor_visivo_e_selettore():
    # Editor separati Luce/Gas (+ legacy), chiavi ignote preservate,
    # vuoti/default rimossi, selettore con anteprima.
    assert "static getConfigElement()" in CARD
    for editor in ("indici-energia-luce-card-editor",
                   "indici-energia-gas-card-editor",
                   "indici-energia-card-editor"):
        assert f'document.createElement("{editor}")' in CARD, editor
    assert "customElements.get(tag)" in CARD
    for campo in ("mostra_orario", "mostra_proposte", "mostra_storico",
                  "pun_entity", "psv_entity", "pun_orario_entity",
                  "costo_avvio_entity"):
        assert f'name: "{campo}"' in CARD, campo
    assert "{ ...(this._config || {}) }" in CARD
    assert "delete config[f.name]" in CARD
    assert "preview: true" in CARD
    assert 'name: "Indici Energia · Luce"' in CARD
    assert 'name: "Indici Energia · Gas"' in CARD
    assert "getStubConfig() { return { mostra_orario: true }; }" in CARD
    assert "window.customCards.some(c => c.type === card.type)" in CARD

def test_card_separate_luce_gas():
    for testo in ("indici-energia-luce-card", "indici-energia-gas-card",
                  "Indici Energia · Luce", "Indici Energia · Gas",
                  "Proposte cambio offerta", "costo totale annuo",
                  "penali o costi di recesso", "inclusa solo se inserita manualmente", "onere recesso nuova offerta",
                  "Se avessi avuto una fissa", "Se fossi stato indicizzato",
                  "mostra_proposte", "preview: true"):
        assert testo in CARD, testo
    # Nessun fornitore personale hardcoded come default.
    assert 'fornitore_luce: "Octopus"' not in CARD
    assert 'default: "Octopus"' not in CARD
    assert 'default: "Duferco"' not in CARD

def test_combinata_due_colonne_desktop():
    assert 'class="ie-combined"' in CARD
    assert "@media(min-width:900px)" in CARD
    assert ".ie-combined{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}" in CARD
    assert "La tua ${tipo}" in CARD
