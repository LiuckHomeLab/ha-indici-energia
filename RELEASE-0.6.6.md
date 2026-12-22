# Indici Energia 0.6.6

- Card allineata al design system Habix: raggio 18 px, bordo
  sottile, superfici governate dal tema Home Assistant con
  fallback nella palette neutra Home.
- Tab Luce/Gas attiva: via il gradiente saturo
  `#0091C9 → #673AB7`; chip attivo bianco/testo scuro in tema
  scuro e equivalente scuro/testo chiaro in tema chiaro
  (variabili tema, contrasto sempre corretto).
- Verdetto convenienza: niente più fondo gradiente verde/ambra,
  tinta tenue di stato con testo del tema; stati ok/attenzione/
  allarme nei colori Habix (`#34D399` / `#FBBF24` / `#F87171`).
  Colori identitari luce (giallo) e gas (azzurro) invariati,
  comprese barre e tratteggi mese parziale.
- Nessuna modifica a layout, testi, calcoli o configurazione.
  Versioni allineate a 0.6.6 (manifest, `VERSION` backend e card).
