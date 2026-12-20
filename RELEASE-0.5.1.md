# Indici Energia 0.5.1

- Card: registrazione protetta da `customElements.get`, così rieseguire lo script nella stessa sessione frontend non blocca il resto del file.
- CI: controllo automatico di allineamento versioni manifest / `VERSION` backend / `VERSION` card e registrazione risorsa Lovelace con `?v=VERSION` (`scripts/check_card_versions.py`).
- Compatibilità invariata: domain, entity_id, tipo card e configurazioni esistenti non cambiano.
