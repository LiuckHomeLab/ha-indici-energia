## 0.1.0

Prima versione di Indici Energia:

- Sensore **PUN mensile** (€/kWh) da dati GME MGP: media del mese in
  corso (parziale), serie storica 12/24/36 mesi, fasce F1/F2/F3 del mese,
  variazioni su mese e anno precedenti.
- Sensore **PSV mensile** (€/Smc): mesi chiusi ufficiali ARERA (CMEM,m),
  mese corrente stimato ed etichettato come tale.
- Card `custom:indici-energia-card`: barre mensili PUN/PSV, mese in corso
  tratteggiato, riga confronto bollette con spread configurabili
  (Octopus/Duferco di default).
- Aggiornamento giornaliero con cache dei mesi chiusi; issue in
  Riparazioni se una fonte cambia formato.
