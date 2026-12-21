# Indici Energia 0.5.3

- **Editor visivo della card** (`getConfigElement`): sezione orario/avvio,
  spread e nomi fornitore luce/gas e i quattro sensori (PUN/PSV mensili,
  PUN orario, costo avvio) si impostano dal selettore card, senza YAML.
  Chiavi non gestite dall'editor sono preservate; valori vuoti o uguali
  al predefinito non vengono scritti nella configurazione.
- **Selettore card**: anteprima attiva (`preview: true`), nome e
  descrizione aggiornati, registrazione senza doppioni se lo script
  viene rieseguito nella stessa sessione; stub sensato
  (`mostra_orario: true`, sensori predefiniti).
- Versioni allineate: manifest, `VERSION` backend e card a 0.5.3.
- Nessuna modifica a sensori, opzioni integrazione o comportamento
  della card esistente.
