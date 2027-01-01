"""Vorlage. Kopieren nach config.py und dort ausfüllen: cp config.example.py config.py

config.py steht in .gitignore und gehört nie ins Repo.
"""

# ===== HIER AUSFÜLLEN =====================================================

# Freiwillig: eigener Zugang zur Timetables API. Ohne ihn kommen die Daten einige Stunden
# später aus dem öffentlichen Datensatz.
DB_CLIENT_ID = ""
DB_API_KEY = ""

# Ticket
TICKETART = "deutschlandticket"
TICKETPREIS = None          # None = regulärer Monatspreis. Sonst z. B. "63.46" (Jobticket)
TICKETNUMMER = ""

# Für den Antrag (wird erst ab dem Formular-Schritt benutzt)
VORNAME = ""
NACHNAME = ""
STRASSE = ""
HAUSNUMMER = ""
PLZ = ""
ORT = ""
EMAIL = ""
IBAN = ""
BIC = ""

# ===== AB HIER NUR BEI BEDARF =============================================

DATENBANK = "daten/fahrten.sqlite"
ABFRAGE_MINUTEN = 10        # Abstand der Abfragen am Reisetag
KNAPPER_UMSTIEG = 5         # Bleiben weniger Minuten, fragt der Bot nach
