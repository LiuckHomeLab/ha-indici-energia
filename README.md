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
riga di confronto con prezzo stimato indice + spread.

## Fonti e limiti

- **PUN**: download pubblico GME (mercato MGP), media aritmetica delle
  ore del mese; fasce F1/F2/F3 con festività nazionali (niente feste
  patronali). Nessun account necessario.
- **PSV mesi chiusi**: ARERA, componente CMEM,m (media mensile PSV
  day-ahead ICIS Heren; può differire ~1-2% dalla media GME MGP-GAS).
  Conversione €/Smc = €/MWh × 0,010700 (PCS di riferimento).
- **PSV mese corrente**: stima dalla media mensile in corso pubblicata
  da ameconviene.it su dati GME, una richiesta al giorno; se non
  disponibile si mostra l'ultimo mese chiuso ARERA.
- Aggiornamento una volta al giorno; storico in cache locale. Se una
  fonte cambia formato, i sensori restano sugli ultimi dati e compare
  un avviso in *Riparazioni*.

## Installazione

Dal Marketplace (repository personalizzato
`LiuckHomeLab/ha-indici-energia`), poi *Impostazioni → Dispositivi e
servizi → Aggiungi integrazione → Indici Energia* e scegli i mesi di
storico. La prima sincronizzazione scarica lo storico PUN (qualche MB).
