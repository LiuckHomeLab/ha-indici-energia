# Indici Energia 0.5.4

- Corretto aggiornamento orario sensore: callback eseguita nell'event loop (`@callback`), niente più `async_write_ha_state` da thread esterno.
