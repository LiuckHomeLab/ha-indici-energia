"""Costanti per Indici Energia."""

DOMAIN = "indici_energia"
VERSION = "0.1.1"

CONF_MONTHS = "months"
DEFAULT_MONTHS = 24
MONTH_CHOICES = [12, 24, 36]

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
