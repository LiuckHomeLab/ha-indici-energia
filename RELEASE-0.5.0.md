# Indici Energia 0.5.0

- **Sezione card PUN orario e costo avvio**: la card
  `custom:indici-energia-card` mostra ora, sotto il PUN mensile, le
  24 barre orarie di oggi (ore passate grigie, ora corrente arancio,
  ore future gialle) con valore e fascia dell'ora corrente, minimo e
  massimo delle prossime ore e stato di pubblicazione di domani
  («non ancora pubblicato» prima del rilascio GME del pomeriggio,
  «disponibile» dopo). Dati da
  `sensor.indici_energia_pun_orario`, nessuna fonte nuova.
- **Box costo avvio in card**: potenza, durata e tariffa configurate
  nelle opzioni, costo avviando ora, ora migliore e risparmio
  stimato da `sensor.indici_energia_costo_avvio_elettrodomestico`.
  Solo materia prima (PUN + spread se indicizzata); con tariffa
  fissa l'ora migliore è «qualsiasi ora» e il risparmio è 0
  dichiarato. Se manca la configurazione (potenza/durata/tariffa) o
  i prezzi orari pubblicati non coprono il ciclo, il box dichiara il
  motivo invece di mostrare valori stimati; stessa cosa per la
  sezione oraria se i dati GME non sono disponibili (l'andamento
  mensile resta valido).
- Opzioni card nuove (facoltative): `pun_orario_entity`,
  `costo_avvio_entity` per entity_id diversi da quelli di default e
  `mostra_orario: false` per nascondere la sezione orario/avvio.
  Nessun default personale: tariffa, potenza e durata restano quelle
  scelte nelle opzioni dell'integrazione.
- Backend invariato rispetto alla 0.4.0 (sensori, servizio
  `indici_energia.costo_avvio`, fonti e cache): questa release è
  solo la sezione card. Versioni manifest, integrazione e card
  allineate a 0.5.0, così la risorsa Lovelace si aggiorna da sola.
