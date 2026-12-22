# Indici Energia

![Indici Energia](custom_components/indici_energia/brand/logo.png)

Andamento mensile di **PUN** (luce) e **PSV** (gas) per Home Assistant,
per confrontare le bollette e valutare un cambio offerta: confronto
**bidirezionale** fissa ↔ indicizzata (anche gas indicizzato verso
un'offerta fissa) e **proposte di cambio offerta** dagli Open Data del
Portale Offerte, ordinate per **costo totale annuo**. In più il **PUN
orario** (oggi e domani, appena GME lo pubblica) e il **costo di avvio di
un elettrodomestico** ora rispetto alle ore successive.

| Card Luce | Card Gas |
|---|---|
| ![Card Indici Energia Luce](docs/images/card-luce.png) | ![Card Indici Energia Gas](docs/images/card-gas.png) |

*Screenshot con dati di esempio.*

## Funzioni principali

- **Due card separate Luce e Gas** con verdetto a costo totale (materia
  prima + quota fissa), KPI, confronto attuale/alternativa, grafico 12 mesi
  con linea del prezzo fisso, simulazione degli ultimi 6 mesi chiusi,
  proposte ARERA e scadenze tariffa. La card Luce aggiunge la scheda
  **Orario** con PUN orario oggi/domani e costo avvio elettrodomestico.
- **Confronto bidirezionale**: dichiari tipo di tariffa attuale (fissa o
  indicizzata), prezzo fisso, spread e quote; il prezzo fisso è l'attuale
  se sei fisso, l'alternativa da valutare se sei indicizzato (e viceversa
  per lo spread). Nessun default inventato: se manca un dato, la sezione è
  dichiarata non disponibile con il motivo.
- **Proposte cambio offerta** dagli Open Data del Portale Offerte:
  migliori 3 alternative per fornitura con la formula
  `costo annuo = consumo annuo × prezzo + quota fissa × 12` — un prezzo
  unitario più basso con quota alta può quindi perdere.
- **PUN orario e costo avvio**: quanto costa avviare ora l'elettrodomestico
  configurato rispetto alle ore successive, con ora migliore e risparmio.
- **Alert cambio offerta e scadenze**: binary sensor e notifiche opzionali
  (vuoto di default = nessuna notifica) solo alla transizione.

## Installazione

### Marketplace (repository personalizzato)

1. Impostazioni → **Marketplace** → **Aggiungi da link** → inserisci
   `LiuckHomeLab/ha-indici-energia` e conferma (serve collegare GitHub).
   Su versioni precedenti, con HACS: menu ⋮ → **Repository personalizzati**
   → aggiungi l'URL di questo repository, categoria **Integrazione**.
2. Installa **Indici Energia**, riavvia Home Assistant, poi
   *Impostazioni → Dispositivi e servizi → Aggiungi integrazione →
   Indici Energia* e scegli i mesi di storico. La prima sincronizzazione
   scarica lo storico PUN (qualche MB).

### Manuale

Copia `custom_components/indici_energia` in `/config/custom_components/`,
riavvia Home Assistant e aggiungi l'integrazione da Dispositivi e servizi.

## Configurazione

Tariffa attuale, alternativa, consumi e proposte si configurano nelle
opzioni dell'integrazione (o dalla pagina Habix), non nella card: nessun
fornitore o prezzo di default. Per le proposte servono **comune** (CAP
facoltativo) e consumo annuo luce/gas (oppure mensile × 12). Il costo
mensile usa, in ordine, il sensore consumo mensile configurato oppure il
valore mensile manuale; il denominatore è sempre dichiarato negli
attributi. Svuotare un campo opzionale lo cancella davvero.

### Card

```yaml
type: custom:indici-energia-luce-card
# opzionali: title, mostra_orario (default true),
# mostra_proposte, mostra_storico,
# pun_entity / pun_orario_entity / costo_avvio_entity
```

```yaml
type: custom:indici-energia-gas-card
# opzionali: title, mostra_proposte, mostra_storico, psv_entity
```

Le card sono nel selettore **Per scheda** con anteprima ed editor visivo.
La vecchia `custom:indici-energia-card` combinata resta funzionante per
compatibilità.

## Sensori

- `sensor.indici_energia_pun_mensile` — media PUN del mese in corso in
  €/kWh (parziale, si consolida a fine mese). Attributi: `serie_mensile`
  (12/24/36 mesi), `fasce` F1/F2/F3, `mese_precedente`,
  `variazione_mese_pct`, `variazione_anno_pct`, `giorni_inclusi`.
- `sensor.indici_energia_psv_mensile` — PSV del mese in corso in €/Smc,
  **stimato** ed etichettato (`stima: true`); i mesi chiusi sono i valori
  ufficiali ARERA CMEM,m. Attributi analoghi più `ultimo_mese_chiuso`.
- `sensor.indici_energia_pun_orario` — PUN dell'ora corrente in €/kWh.
  Attributi: `serie_oraria` (oggi e domani), `fascia`,
  `domani_disponibile`, `dati_fino_a`, minimo/massimo delle prossime ore.
  Domani compare solo dopo la pubblicazione GME del pomeriggio (refresh
  mirato alle 15:05): prima non viene stimato nulla.
- `sensor.indici_energia_costo_avvio_elettrodomestico` — costo in € per
  avviare ora l'elettrodomestico configurato, con confronto ora vs ore
  successive, ora migliore e risparmio.
- `binary_sensor.indici_energia_cambio_luce` / `_cambio_gas` — accesi
  quando l'alternativa (o la migliore proposta ARERA oltre soglia) costa
  meno a costo totale su un mese chiuso.
- Con data di scadenza configurata: `sensor.indici_energia_scadenza_luce_giorni`
  / `_scadenza_gas_giorni` e i binary sensor di promemoria (anticipo
  predefinito 30 giorni). Senza data le entità non vengono create.

## Dettagli utili

- **Proposte ARERA**: una volta al giorno l'integrazione legge la pagina
  Open Data del Portale Offerte, scarica i cataloghi giornalieri (XML
  mercato libero / CSV PLACET) e classifica le alternative. Le indicizzate
  sono stimate con l'indice medio degli ultimi 12 mesi. Escluse e
  conteggiate: dual fuel, non domestiche, scadute, fuori zona dichiarata,
  senza quota fissa o prezzo/spread leggibile, indicizzate su indici senza
  media 12 mesi, strutture miste/onnicomprensive. Se il catalogo non è
  leggibile, la card dichiara il motivo e conserva l'ultimo snapshot valido.
- **Consumi e proiezione annua**: oltre al mese, gli attributi danno
  `costo_annuo_*` e `risparmio_annuo_eur` (ultimo mese chiuso × 12,
  etichettata `base_annuo`): non tiene conto della stagionalità, specie
  gas invernale. La chiusura PUN del mese in corso è stimata dai giorni già
  pubblicati ed etichettata come stima.
- **Costo avvio**: nelle opzioni tipo tariffa luce, potenza media (W),
  durata ciclo (minuti) e orizzonte di confronto (ore, predefinito 24).
  Senza potenza/durata il sensore resta unavailable con il motivo. Con
  tariffa indicizzata il costo è pesato sui minuti di ogni slot orario
  coperto; con tariffa fissa è lo stesso a ogni ora e il risparmio è 0.
  Solo materia prima: oneri, imposte e quota fissa esclusi perché non
  cambiano con l'ora di avvio. Gli avvii non coperti dai prezzi pubblicati
  sono esclusi, mai stimati. Lo stesso calcolo è disponibile come servizio
  con risposta:

  ```yaml
  action: indici_energia.costo_avvio
  data:
    potenza_w: 1000
    durata_minuti: 120
    ore_confronto: 12
  response_variable: avvio
  # avvio.costo_ora_eur, avvio.ora_migliore, avvio.risparmio_eur, ...
  ```

## Fonti e limiti

- **PUN**: download pubblico GME (mercato MGP), media aritmetica delle ore
  del mese; fasce F1/F2/F3 con festività nazionali (niente feste patronali).
  Nessun account necessario.
- **PSV mesi chiusi**: ARERA, componente CMEM,m (media mensile PSV
  day-ahead ICIS Heren; può differire ~1–2% dalla media GME MGP-GAS).
  Conversione €/Smc = €/MWh × 0,010700 (PCS di riferimento).
- **PSV mese corrente**: stima dalla media mensile in corso pubblicata da
  ameconviene.it su dati GME, una richiesta al giorno; se non disponibile
  si mostra l'ultimo mese chiuso ARERA. Un PSV giornaliero non è incluso:
  non esiste una fonte gratuita stabile.
- **PUN orario**: stesse righe orarie degli XML GME già scaricati per la
  media mensile, in cache locale (oggi+domani). Se lo scarico fallisce, si
  resta sulla cache e gli slot mancanti rendono unavailable sensore
  orario/costo avvio con motivo dichiarato.
- **Proposte**: non esiste un'API ufficiale né un URL stabile dei file; i
  link giornalieri sono rilevati dalla pagina Open Data a ogni refresh.
  Eventuali penali o costi di recesso dal contratto attuale **non sono
  considerati** nel confronto (salvo inserimento manuale nelle opzioni);
  esclusi anche oneri di rete e imposte, uguali tra offerte. Sconti,
  condizioni e durata economica vanno verificati sulla scheda dell'offerta
  prima di sottoscrivere.
- Storico mensile in cache locale. Se una fonte cambia formato, i sensori
  restano sugli ultimi dati e compare un avviso in *Riparazioni*.
