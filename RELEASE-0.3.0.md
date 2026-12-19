# Indici Energia 0.3.0

- **Scadenza tariffa fissa** (luce e gas, data opzionale nelle opzioni):
  sensore `sensor.indici_energia_scadenza_<luce|gas>_giorni` con i giorni
  alla scadenza (negativo = scaduta) e binary sensor
  `binary_sensor.indici_energia_scadenza_<luce|gas>` di promemoria, attivo
  dall'anticipo configurabile (default 30 giorni) in poi. Senza data le
  entità non vengono create. Con un servizio notify configurato (vuoto di
  default = nessuna notifica) arriva un solo promemoria per
  scadenza/anticipo.
- **Confronto sui consumi reali**: sensore consumo mensile opzionale
  (kWh/mese luce, Smc/mese gas) e/o valore mensile manuale nelle opzioni;
  il sensore ha priorità, il manuale è il fallback dichiarato se il
  sensore è illeggibile. Negli attributi `confronto` e in card il
  denominatore è sempre dichiarato (`consumo_fonte`,
  `denominatore_consumo`). Nessun default inventato: senza consumo
  configurato si mostra solo la differenza unitaria.
- **Confronto gas completo** quando prezzo fisso gas e spread sono noti:
  costo mensile e proiezione annua (ultimo mese chiuso × 12, etichettata,
  senza stagionalità) per fisso e indicizzato, anche per la luce. Se
  manca prezzo fisso o spread, la sezione confronto è dichiarata
  **non disponibile** con il motivo (`disponibile: false`, `motivo`),
  in attributi e in card; il binary sensor cambio resta unavailable.
- Rimossa la lettura prezzi da sensore Billy: Billy non espone il prezzo
  della materia prima. La vecchia opzione viene cancellata al primo
  salvataggio delle opzioni.
- Prezzi/spread/quote con step libero (4+ decimali, es. 0,1496 €/kWh);
  svuotare un campo opzionale lo cancella davvero, inclusi spread e
  consumi (prima avevano default tipici: i valori già salvati restano).
