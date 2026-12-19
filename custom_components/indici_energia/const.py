"""Costanti per Indici Energia."""

DOMAIN = "indici_energia"
VERSION = "0.4.0"

CONF_MONTHS = "months"
DEFAULT_MONTHS = 24
MONTH_CHOICES = [12, 24, 36]

# Confronto con la bolletta dell'utente (tutti opzionali).
CONF_PREZZO_LUCE = "prezzo_luce"            # €/kWh fisso attuale
CONF_QUOTA_LUCE = "quota_luce"              # €/mese
CONF_QUOTA_IND_LUCE = "quota_indicizzata_luce"
CONF_CONSUMO_LUCE = "consumo_luce_kwh"      # kWh/mese tipici
CONF_SPREAD_LUCE = "spread_luce"            # spread indicizzato tipico
CONF_PREZZO_GAS = "prezzo_gas"              # €/Smc fisso attuale
CONF_QUOTA_GAS = "quota_gas"
CONF_QUOTA_IND_GAS = "quota_indicizzata_gas"
CONF_CONSUMO_GAS = "consumo_gas_smc"        # Smc/mese tipici
CONF_SPREAD_GAS = "spread_gas"
CONF_SCADENZA_LUCE = "scadenza_tariffa_luce"  # data ISO opzionale
CONF_SCADENZA_GAS = "scadenza_tariffa_gas"    # data ISO opzionale
CONF_CONSUMO_LUCE_ENTITY = "consumo_luce_entity"  # sensore kWh/mese
CONF_CONSUMO_GAS_ENTITY = "consumo_gas_entity"    # sensore Smc/mese
CONF_ANTICIPO_SCADENZA = "anticipo_scadenza_giorni"
CONF_NOTIFY = "notify_service"              # es. notify.famiglia, vuoto = nessuna
# Costo avvio elettrodomestico (tutti opzionali, nessun default personale).
CONF_TIPO_TARIFFA_LUCE = "tipo_tariffa_luce"  # "fissa" | "indicizzata"
CONF_POTENZA_AVVIO = "potenza_avvio_w"        # W medi del ciclo
CONF_DURATA_AVVIO = "durata_avvio_minuti"     # durata del ciclo
CONF_ORE_CONFRONTO_AVVIO = "ore_confronto_avvio"
TARIFFA_FISSA = "fissa"
TARIFFA_INDICIZZATA = "indicizzata"
DEFAULT_ORE_CONFRONTO_AVVIO = 24
# Chiave storica: Billy non espone il prezzo della materia prima, quindi
# non è più letta; resta in OPTIONAL_KEYS solo per cancellarla dalle
# opzioni al primo salvataggio dopo l'aggiornamento.
CONF_BILLY_ENTITY = "billy_entity"

DEFAULT_ANTICIPO_SCADENZA = 30

# Nessun default inventato per spread/consumi: se non configurati il
# confronto lo dichiara (non disponibile / solo differenza unitaria).
OPTIONAL_KEYS = [
    CONF_PREZZO_LUCE, CONF_QUOTA_LUCE, CONF_QUOTA_IND_LUCE,
    CONF_SCADENZA_LUCE, CONF_CONSUMO_LUCE_ENTITY, CONF_CONSUMO_LUCE,
    CONF_SPREAD_LUCE,
    CONF_PREZZO_GAS, CONF_QUOTA_GAS, CONF_QUOTA_IND_GAS,
    CONF_SCADENZA_GAS, CONF_CONSUMO_GAS_ENTITY, CONF_CONSUMO_GAS,
    CONF_SPREAD_GAS,
    CONF_BILLY_ENTITY, CONF_NOTIFY,
    CONF_TIPO_TARIFFA_LUCE, CONF_POTENZA_AVVIO, CONF_DURATA_AVVIO,
]

# €/Smc = €/MWh * fattore (PCS riferimento ARERA 0,038520 GJ/Smc).
PSV_SMC_FACTOR = 0.010700

# Alcuni siti (GME/ARERA) rifiutano o rallentano gli user agent generici.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

GME_URL = (
    "https://gme.mercatoelettrico.org/DesktopModules/GmeDownload/API/"
    "ExcelDownload/downloadzipfile"
)
GME_HEADERS = {
    "moduleid": "12103",
    "tabid": "1749",
    "userid": "-1",
    "referer": (
        "https://gme.mercatoelettrico.org/en-us/Home/Results/Electricity/"
        "MGP/Download?valore=Prezzi"
    ),
}
ARERA_URL = (
    "https://www.arera.it/area-operatori/prezzi-e-tariffe/"
    "valore-cmemm-vulnerabili"
)
AMECONVIENE_URL = "https://ameconviene.it/psv-oggi/"

MONTHS_IT = [
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
]
