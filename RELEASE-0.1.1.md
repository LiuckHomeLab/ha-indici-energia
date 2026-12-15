## 0.1.1

- Fix primo scarico: storico PUN a blocchi di 6 mesi con cache salvata
  dopo ogni blocco, timeout di rete più generoso e User-Agent browser.
- PUN e PSV indipendenti: se una fonte fallisce, l'altra aggiorna
  comunque e i sensori restano disponibili con i dati in cache; la
  Riparazione segnala la fonte guasta senza bloccare tutto.
- Parsing ZIP/XML fuori dall'event loop; card con sezione
  «non disponibile» se una serie è vuota.
