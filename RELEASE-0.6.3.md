# Indici Energia 0.6.3

- Fix setup/reload: le proposte ARERA si aggiornano in background, senza restare a lungo in `setup_in_progress` dopo il salvataggio delle opzioni.
- Fix tariffa attuale senza alternativa manuale: con gas indicizzato configurato (spread/quota/consumo) la card mostra ora prezzo attuale del mese chiuso, pareggio fisso su media 12 mesi e differenze delle proposte ARERA rispetto alla tariffa attuale; il prezzo fisso da valutare è facoltativo. Stesso comportamento per una fissa attuale senza spread alternativo.
- Card combinata responsive: Luce a sinistra e Gas a destra da 900 px, impilate su mobile.
