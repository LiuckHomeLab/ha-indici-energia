# Indici Energia 0.2.1

- Corretto l'options flow per Home Assistant 2026.12: `IndiciEnergiaOptionsFlow` non riceve più `config_entry` nel costruttore e usa la proprietà `self.config_entry`. Prima l'apertura delle opzioni rispondeva 400.
