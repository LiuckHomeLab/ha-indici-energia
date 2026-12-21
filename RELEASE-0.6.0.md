# Indici Energia 0.6.0 — card separate, confronto bidirezionale, proposte ARERA

## Card Luce e Gas separate

- Nuove `custom:indici-energia-luce-card` e `custom:indici-energia-gas-card`, inseribili in modo indipendente, nel selettore **Per scheda** con anteprima ed editor visivo.
- La vecchia card combinata `custom:indici-energia-card` resta funzionante.
- Verdetto in testa a **costo totale** (materia prima + quota fissa), KPI, confronto attuale/alternativa, grafico 12 mesi con linea del prezzo fisso, fasce F1/F2/F3 (luce), simulazione ultimi 6 mesi chiusi, scadenze.
- Card Luce: scheda Orario con PUN orario oggi/domani e costo avvio elettrodomestico.
- Rimossi i fornitori personali hardcoded dalla card: nessun default inventato.

## Confronto bidirezionale

- Per luce e gas si dichiara il tipo di tariffa attuale: **fissa → alternativa indicizzata** e **indicizzata → alternativa fissa** (es. gas PSV + spread contro un'offerta fissa da valutare).
- Pareggio indice e pareggio prezzo fisso (mese chiuso e media 12 mesi) includono la differenza di quota fissa.
- Scadenze separate per tariffa attuale e alternativa; avvisi di scadenza per entrambe.
- Storico simulato «se fossi stato indicizzato» / «se avessi avuto una fissa».

## Proposte cambio offerta ARERA

- Dagli Open Data del Portale Offerte (ARERA/Acquirente Unico): cataloghi giornalieri rilevati dalla pagina Open Data (nessun URL file hardcoded), XML mercato libero e CSV PLACET.
- Migliori 3 alternative per fornitura ordinate per **costo totale annuo** = consumo annuo × prezzo + quota fissa × 12 — non per prezzo unitario: una quota alta può far perdere un prezzo basso.
- Dettaglio parte variabile + quota annua, differenza vs tariffa attuale, validità, codice e link scheda quando presenti.
- Configurazione: comune, CAP facoltativo, consumi annui (o mensile × 12), tipi di proposta, soglia di risparmio per l'avviso.
- Escluse e conteggiate: dual fuel, non domestiche, scadute, fuori zona, senza quota/prezzo leggibile, strutture miste/onnicomprensive.
- Indicizzate stimate su indice medio 12 mesi, dichiarato in card.

> ⚠ Eventuali penali o costi di recesso dal contratto attuale **non sono considerati** nel confronto. Esclusi anche oneri di rete e imposte; sconti e condizioni da verificare prima di sottoscrivere.

Limite dichiarato: non esiste API ufficiale né URL stabile dei cataloghi; se la pagina Open Data o il formato cambiano, la card dichiara «catalogo non disponibile» e conserva l'ultimo snapshot valido invece di inventare proposte.
