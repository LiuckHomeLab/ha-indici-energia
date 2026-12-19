# Indici Energia

Andamento mensile di **PUN** (luce) e **PSV** (gas) per Home Assistant,
per confrontare le bollette e valutare un cambio offerta: spread
effettivo = prezzo materia prima in bolletta − indice del mese.

![Card Indici Energia](docs/images/card-indici-energia.png)
<!-- TODO prima della release: screenshot reale della card in docs/images/card-indici-energia.png -->

## Sensori

- `sensor.indici_energia_pun_mensile` — media PUN del mese in corso in €/kWh (parziale,
  si consolida a fine mese). Attributi: `serie_mensile` (12/24/36 mesi),
  `fasce` F1/F2/F3 del mese, `mese_precedente`, `variazione_mese_pct`,
  `variazione_anno_pct`, `giorni_inclusi`.
- `sensor.indici_energia_psv_mensile` — PSV del mese in corso in €/Smc, **stimato** ed
  etichettato (`stima: true`, `fonte_mese_corrente: stima`); i mesi
  chiusi sono i valori ufficiali ARERA CMEM,m. Attributi analoghi più
  `ultimo_mese_chiuso`.

## Card

```yaml
type: custom:indici-energia-card
# opzionali:
spread_luce: 0.02        # €/kWh sopra il PUN
spread_gas: 0.06         # €/Smc sopra il PSV
fornitore_luce: Octopus
fornitore_gas: Duferco
```

Barre mensili gialle (PUN) e blu (PSV), mese in corso tratteggiato,
fasce F1/F2/F3, media 12 mesi, min/max, chiusura PUN stimata e
confronto col tuo prezzo fisso.

## Confronto bolletta e alert cambio offerta

Nelle opzioni puoi impostare prezzo fisso attuale luce/gas, quote
fisse e spread indicizzato. **Nessun default inventato**: se manca il
prezzo fisso o lo spread, la sezione confronto è dichiarata
**non disponibile** con il motivo (attributi `confronto.disponibile` /
`confronto.motivo` e nota in card) e il binary sensor cambio resta
unavailable. I binary sensor
`binary_sensor.indici_energia_cambio_luce` / `_cambio_gas` si accendono
quando indicizzato < fisso su un mese chiuso; con un servizio notify
configurato (vuoto di default = nessuna notifica) arriva una sola
notifica alla transizione. Svuotare un campo opzionale lo cancella
davvero.

### Consumi reali

Il costo mensile fisso vs indicizzato usa, in ordine: il **sensore
consumo mensile** configurato (kWh/mese per la luce, Smc/mese per il
gas, es. un utility meter mensile), oppure il **valore mensile
manuale** nelle opzioni. Il denominatore è sempre dichiarato
(`consumo_fonte`, `denominatore_consumo`); se il sensore è illeggibile
si ricade sul manuale dichiarandolo
(`sensore_consumo_non_disponibile`). Senza consumo configurato si
mostra solo la differenza unitaria. Oltre al mese, gli attributi
danno la proiezione annua (`costo_annuo_*`, `risparmio_annuo_eur`):
ultimo mese chiuso × 12, etichettata `base_annuo` — non tiene conto
della stagionalità (specie gas invernale). Billy non espone il prezzo
della materia prima e non viene usato come fonte prezzi.

### Scadenza tariffa fissa

Data di scadenza opzionale per luce e gas. Se configurata compaiono:

- `sensor.indici_energia_scadenza_luce_giorni` /
  `_scadenza_gas_giorni` — giorni alla scadenza (negativo = scaduta),
  attributi `scadenza`, `anticipo_giorni`, `promemoria_attivo`,
  `scaduta`;
- `binary_sensor.indici_energia_scadenza_luce` / `_scadenza_gas` —
  promemoria attivo dall'anticipo configurabile (default 30 giorni)
  in poi, anche a scadenza superata finché la data non viene
  aggiornata o cancellata.

Senza data le entità non vengono create. Col servizio notify
configurato arriva un solo promemoria per scadenza/anticipo.

La chiusura PUN del mese in corso è stimata dai giorni già pubblicati
(giorni restanti alla media degli ultimi 7) ed etichettata come stima.

## Fonti e limiti

- **PUN**: download pubblico GME (mercato MGP), media aritmetica delle
  ore del mese; fasce F1/F2/F3 con festività nazionali (niente feste
  patronali). Nessun account necessario.
- **PSV mesi chiusi**: ARERA, componente CMEM,m (media mensile PSV
  day-ahead ICIS Heren; può differire ~1-2% dalla media GME MGP-GAS).
  Conversione €/Smc = €/MWh × 0,010700 (PCS di riferimento).
- **PSV mese corrente**: stima dalla media mensile in corso pubblicata
  da ameconviene.it su dati GME, una richiesta al giorno; se non
  disponibile si mostra l'ultimo mese chiuso ARERA. Un PSV giornaliero
  non è incluso: non esiste una fonte gratuita stabile (i valori
  giornalieri ufficiali sono a pagamento via ICIS Heren), e aumentare
  lo scraping di siti fragili non vale il rischio.
- Aggiornamento una volta al giorno; storico in cache locale. Se una
  fonte cambia formato, i sensori restano sugli ultimi dati e compare
  un avviso in *Riparazioni*.

## Installazione

Dal Marketplace (repository personalizzato
`LiuckHomeLab/ha-indici-energia`), poi *Impostazioni → Dispositivi e
servizi → Aggiungi integrazione → Indici Energia* e scegli i mesi di
storico. La prima sincronizzazione scarica lo storico PUN (qualche MB).
