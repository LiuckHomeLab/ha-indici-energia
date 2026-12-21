# Indici Energia

![Indici Energia](custom_components/indici_energia/brand/logo.png)

Andamento mensile di **PUN** (luce) e **PSV** (gas) per Home Assistant,
per confrontare le bollette e valutare un cambio offerta: confronto
**bidirezionale** fissa ↔ indicizzata (anche gas indicizzato verso
un'offerta fissa) e **proposte di cambio offerta** dagli Open Data
del Portale Offerte, ordinate per **costo totale annuo**.
In più il **PUN orario** (oggi e domani, appena GME lo pubblica) e il
**costo di avvio di un elettrodomestico** ora rispetto alle ore
successive.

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
- `sensor.indici_energia_pun_orario` — PUN dell'ora corrente in €/kWh
  dagli stessi XML orari GME MGP della media mensile (nessuna fonte
  nuova). Attributi: `serie_oraria` (oggi e domani), `fascia`,
  `domani_disponibile`, `dati_fino_a`, minimo/massimo delle prossime
  ore. Domani compare solo dopo la pubblicazione GME del pomeriggio
  (refresh mirato alle 15:05): prima non viene stimato nulla.
- `sensor.indici_energia_costo_avvio_elettrodomestico` — costo in € per
  avviare ora l'elettrodomestico configurato (vedi sotto); attributi
  con confronto ora vs ore successive, ora migliore e risparmio.

## Card separate Luce e Gas

Due card indipendenti, nel selettore **Per scheda** con anteprima ed
editor visivo:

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

La vecchia `custom:indici-energia-card` combinata resta funzionante
per compatibilità. Tariffa attuale, alternativa, consumi e proposte
si configurano nelle opzioni dell'integrazione (o dalla pagina
Habix), non nella card: nessun fornitore o prezzo di default.

Ogni card mostra in testa il **verdetto** a costo totale (materia
prima + quota fissa), KPI, confronto attuale/alternativa, grafico
12 mesi con linea del prezzo fisso, simulazione degli ultimi 6 mesi
chiusi («se fossi stato indicizzato» / «se avessi avuto una fissa»),
proposte ARERA e scadenze. La card Luce aggiunge scheda **Orario**
con PUN orario oggi/domani e costo avvio elettrodomestico.

## Proposte cambio offerta (Open Data ARERA)

Configura **comune** (CAP facoltativo) e consumo annuo luce/gas
(oppure mensile × 12). Una volta al giorno l'integrazione legge la
pagina Open Data del Portale Offerte, scarica i cataloghi giornalieri
(XML mercato libero / CSV PLACET) e classifica le migliori 3
alternative per fornitura con la formula:

`costo annuo = consumo annuo × prezzo + quota fissa × 12`

Un prezzo unitario più basso con quota alta può quindi perdere.
Le indicizzate sono stimate con l'indice medio degli ultimi 12 mesi.
Escluse e conteggiate: dual fuel, non domestiche, scadute, fuori
zona dichiarata (incluse le zone dichiarate solo con codici
ISTAT/regione, non verificabili dal solo comune/CAP), senza quota
fissa o prezzo/spread leggibile, indicizzate su indici senza media
12 mesi (TTF, Psbil, PE, CMEM), strutture miste/onnicomprensive.

> ⚠ Eventuali penali o costi di recesso dal contratto attuale **non
> sono considerati** nel confronto. Esclusi anche oneri di rete e
> imposte, uguali tra offerte; sconti, condizioni e durata economica
> vanno verificati sulla scheda dell'offerta prima di sottoscrivere.

Non esiste un'API ufficiale né un URL stabile dei file: i link
giornalieri sono rilevati dalla pagina Open Data a ogni refresh. Se
il catalogo non è leggibile, la card dichiara il motivo e conserva
l'ultimo snapshot valido. Avviso facoltativo solo se il risparmio
annuo stimato supera la soglia configurata.

## Confronto bolletta e alert cambio offerta

Per luce e gas dichiari il **tipo di tariffa attuale** (fissa o
indicizzata), prezzo fisso, spread e quote: il prezzo fisso è
l'attuale se sei fisso, l'alternativa da valutare se sei indicizzato
(e viceversa per lo spread). **Nessun default inventato**: se manca
un dato, la sezione confronto è dichiarata
**non disponibile** con il motivo (attributi `confronto.disponibile` /
`confronto.motivo` e nota in card) e il binary sensor cambio resta
unavailable. I binary sensor
`binary_sensor.indici_energia_cambio_luce` / `_cambio_gas` si accendono
quando l'alternativa (o la migliore proposta ARERA oltre soglia)
costa meno a **costo totale** su un mese chiuso; con un servizio notify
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

## Costo avvio elettrodomestico

Nelle opzioni: **tipo tariffa luce** (`fissa` / `indicizzata`),
**potenza media** (W) e **durata ciclo** (minuti) dell'elettrodomestico
e **orizzonte di confronto** (ore, default 24). Nessun default
personale: senza potenza/durata il sensore resta unavailable con il
motivo negli attributi; il tipo tariffa, se vuoto, è dedotto solo
quando inequivocabile (solo prezzo fisso o solo spread configurati,
dichiarato in `tariffa_fonte`).

- **Indicizzata**: costo = energia del ciclo × (PUN orario + spread),
  pesato sui minuti di ogni slot orario coperto dalla durata.
  Attributi: `costo_ora_eur`, `ora_migliore`, `costo_migliore_eur`,
  `risparmio_eur`/`risparmio_pct`, `attesa_ore`, `confronto` (ora e
  ogni ora piena successiva entro l'orizzonte, solo avvii coperti per
  intero da prezzi pubblicati), `dati_fino_a`.
- **Fissa**: il costo è lo stesso a ogni ora; `risparmio_eur` è 0 e il
  messaggio lo dichiara. Non serve il PUN orario.
- Ipotesi dichiarate in `ipotesi`: potenza media costante, **solo
  materia prima**; oneri, imposte e quota fissa sono esclusi perché
  non cambiano con l'ora di avvio.
- Prima della pubblicazione GME del pomeriggio l'orizzonte si ferma a
  fine giornata (`dati_fino_a`); gli avvii non coperti dai prezzi
  pubblicati sono esclusi, mai stimati.

Lo stesso calcolo è disponibile come servizio con risposta, con
parametri che vincono sulle opzioni (utile per elettrodomestici
diversi da quello configurato):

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
- **PUN orario**: stesse righe orarie degli XML GME già scaricati per
  la media mensile, in cache locale (oggi+domani). Scarichi contenuti:
  uno al mattino e uno dopo le 15 se manca domani. Se lo scarico
  fallisce, si resta sulla cache e gli slot mancanti rendono
  unavailable sensore orario/costo avvio con motivo dichiarato.
- Storico mensile in cache locale. Se una fonte cambia formato, i
  sensori restano sugli ultimi dati e compare un avviso in
  *Riparazioni*.

## Installazione

Dal Marketplace (repository personalizzato
`LiuckHomeLab/ha-indici-energia`), poi *Impostazioni → Dispositivi e
servizi → Aggiungi integrazione → Indici Energia* e scegli i mesi di
storico. La prima sincronizzazione scarica lo storico PUN (qualche MB).
