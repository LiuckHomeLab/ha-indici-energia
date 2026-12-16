# Indici Energia 0.2.2

- Corretto davvero l'options flow (400 all'apertura): i campi prezzo luce/gas usavano `step=0.0001` nel NumberSelector, ma Home Assistant richiede step >= 0.001 (o "any") e rifiutava lo schema. Ora step "any", così prezzi con 4 decimali (es. 0,1496 €/kWh) restano inseribili.
