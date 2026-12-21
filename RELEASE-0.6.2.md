# Indici Energia 0.6.2

- Fix: dopo il salvataggio delle opzioni l'integrazione restava a lungo in `setup_in_progress` perché lo scarico dei cataloghi proposte ARERA avveniva durante il setup/reload.
- Ora il setup si completa subito con gli ultimi dati in cache e le proposte ARERA si aggiornano in background, aggiornando la card appena pronte.
