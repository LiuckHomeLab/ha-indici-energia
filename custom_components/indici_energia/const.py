"""Costanti per Indici Energia."""

DOMAIN = "indici_energia"
VERSION = "0.2.2"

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
CONF_BILLY_ENTITY = "billy_entity"          # sensore Billy opzionale
CONF_NOTIFY = "notify_service"              # es. notify.famiglia

DEFAULT_SPREAD_LUCE = 0.015
DEFAULT_SPREAD_GAS = 0.045
DEFAULT_CONSUMO_LUCE = 270
DEFAULT_CONSUMO_GAS = 80

OPTIONAL_KEYS = [
    CONF_PREZZO_LUCE, CONF_QUOTA_LUCE, CONF_QUOTA_IND_LUCE,
    CONF_PREZZO_GAS, CONF_QUOTA_GAS, CONF_QUOTA_IND_GAS,
    CONF_BILLY_ENTITY, CONF_NOTIFY,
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
