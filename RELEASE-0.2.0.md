# Indici Energia 0.2.0

- Confronto bolletta: prezzo fisso luce/gas, quote, consumi tipici e
  spread configurabili nelle opzioni; card e attributi `confronto`
  con differenza e risparmio/costo stimato al mese (ultimo mese chiuso).
- Sensore Billy opzionale per i prezzi (attributi prezzo_luce/prezzo_gas),
  senza dipendenza dai suoi interni; valori manuali prioritari.
- Alert cambio offerta: binary sensor luce/gas quando indicizzato
  (indice + spread tipico) < fisso su un mese chiuso; notifica
  opzionale una sola volta alla transizione.
- Fasce F1/F2/F3 in card, media 12 mesi e min/max storico.
- Chiusura PUN del mese stimata dai giorni pubblicati (ultimi 7 giorni
  per i restanti), etichettata come stima.
- PSV giornaliero non incluso: nessuna fonte gratuita stabile;
  resta la stima mensile documentata.
- Svuotare un campo opzionale nelle opzioni lo cancella davvero.
