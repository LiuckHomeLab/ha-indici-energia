# Indici Energia 0.4.0

- **Warning `state_class` eliminato**: i sensori PUN/PSV mensili non
  usano più `device_class: monetary` (è per saldi in valuta e con
  `state_class: measurement` Home Assistant segnala la combinazione
  non valida). Restano unità `EUR/kWh` / `EUR/Smc` e
  `state_class: measurement`: sono prezzi unitari.
- **PUN orario** (`sensor.indici_energia_pun_orario`, €/kWh): dalle
  stesse righe orarie degli XML GME MGP già scaricati per la media
  mensile, nessuna fonte nuova e nessuno scraping aggiuntivo.
  Attributi con `serie_oraria` di oggi e domani, fascia F1/F2/F3,
  `domani_disponibile`, `dati_fino_a`, minimo/massimo prossime ore.
  Domani entra solo dopo la pubblicazione GME del pomeriggio
  (refresh mirato alle 15:05, cache locale oggi+domani); prima
  l'orizzonte finisce a fine oggi e nulla viene stimato.
- **Costo avvio elettrodomestico**
  (`sensor.indici_energia_costo_avvio_elettrodomestico`, €): potenza
  media (W), durata ciclo (minuti), tipo tariffa luce e orizzonte di
  confronto (ore, default 24) configurabili nelle opzioni, nessun
  default personale. Confronto avvio ora vs ogni ora piena successiva
  coperta dai prezzi pubblicati: `ora_migliore`, `risparmio_eur`,
  `attesa_ore`, elenco `confronto`. Indicizzata = PUN orario + spread
  pesato sui minuti; **fissa = nessuna differenza, risparmio 0
  dichiarato**. Solo materia prima (oneri/imposte/quota fissa
  esclusi, ipotesi negli attributi). Senza potenza/durata/tariffa o
  senza prezzi orari il sensore è unavailable con `motivo`.
  Se il tipo tariffa è vuoto viene dedotto solo quando inequivocabile
  (solo prezzo fisso o solo spread), dichiarato in `tariffa_fonte`:
  con entrambi configurati va scelto esplicitamente nelle opzioni.
- **Servizio `indici_energia.costo_avvio`** con risposta: stessi
  calcoli con parametri (`potenza_w`, `durata_minuti`,
  `ore_confronto`, `tipo_tariffa`, `prezzo_luce`, `spread_luce`) che
  vincono sulle opzioni, per elettrodomestici diversi da quello
  configurato.
- Scarichi contenuti: uno al mattino e uno dopo le 15 solo se manca
  ancora domani; su errore si resta sulla cache con motivo dichiarato.
