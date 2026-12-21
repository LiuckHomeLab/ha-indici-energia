# Indici Energia 0.6.1 — parser proposte ARERA sullo schema reale

Verifica pre-installazione della 0.6.0 contro lo schema reale degli
Open Data del Portale Offerte (tracciato SII mercato libero e CSV
PLACET): il parser generico della 0.6.0 non avrebbe prodotto nessuna
proposta. Correzioni:

- **Mercato libero (XML SII)**: decodificati i codici `TIPO_MERCATO`
  (luce/gas/dual), `TIPO_CLIENTE` (domestico/altri usi/condominio) e
  indice di riferimento (PUN/PSV/TTF/…); P.IVA da `PIVA_UTENTE`;
  validità `DATA_FINE` con ora; componenti opzionali escluse; quota
  fissa solo macroarea 01 in €/anno (le una tantum in € non sono
  quota annua); fasce F1/F2/F3 e biorarie pesate per codice fascia.
- **PLACET (CSV)**: lette le colonne reali `p_fix_f`/`p_fix_v`
  (quota annua fisso/variabile), `p_vol_mono`/`p_vol_bf1`/`p_vol_bf23`/
  `p_vol_f1..f3` (luce), `p_vol` (gas) e `alpha` (spread variabili);
  zeri segnaposto ignorati.
- **Selezione cataloghi**: dalla pagina Open Data si scaricano solo i
  file giornalieri offerte `PO_Offerte_{E,G,D}_{PLACET,MLIBERO}_
  AAAAMMGG`, giornata più recente per tipo. Parametri e prezzi
  storici linkati dalla stessa pagina non vengono più scaricati.
- **Classifica**: offerte con commodity non leggibile, prezzo fisso
  zero/segnaposto, quota fuori scala o indice senza media 12 mesi
  (TTF, Psbil, PE, CMEM) escluse e conteggiate, mai stimate con un
  indice diverso. Zone dichiarate solo con codici ISTAT/regione
  escluse e conteggiate come fuori zona (non verificabili dal solo
  comune/CAP configurati); le offerte nazionali restano proposte.
- Test aggiornati a campioni ridotti fedeli allo schema reale
  (XML SII con namespace e CSV PLACET con le colonne vere).

Limite dichiarato: il download diretto del catalogo del giorno da
ambiente di sviluppo è stato bloccato dal WAF del Portale (403);
la verifica è sullo schema documentato del tracciato, la prima
lettura del catalogo reale avviene alla prima installazione.
