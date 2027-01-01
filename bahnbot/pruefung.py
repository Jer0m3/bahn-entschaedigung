"""Verspätung am Ziel aus Plan- und Ist-Daten. Fehlt etwas, heißt das Ergebnis „unbekannt“."""
from dataclasses import dataclass

from .modelle import minuten

GEPLANT = "geplant"
LAEUFT = "läuft"
BERECHNET = "berechnet"
AUSFALL = "Zugausfall"
ANSCHLUSS = "Anschluss verpasst"
KNAPP = "Anschluss unsicher"
UNBEKANNT = "unbekannt"


@dataclass
class Ergebnis:
    art: str
    text: str
    minuten: int | None = None     # nur gesetzt, wenn sicher berechnet oder bestätigt

    @property
    def frage_noetig(self):
        return self.art in (AUSFALL, ANSCHLUSS, KNAPP, UNBEKANNT)


def pruefe(abschnitte, jetzt, knapper_umstieg=5):
    for a in abschnitte:
        if not a.an_plan:
            if jetzt < abschnitte[0].ab_plan:
                return Ergebnis(GEPLANT, "Der Fahrplan wird am Reisetag abgefragt.")
            return Ergebnis(UNBEKANNT, f"{a.name}: keine Fahrplandaten.")

    vorher = None
    for a in abschnitte:
        if vorher and a.ab_plan < vorher.an_plan:
            return Ergebnis(UNBEKANNT, f"{a.name} fährt laut Plan vor der Ankunft von {vorher.name} ab.")
        if a.ausfall:
            return Ergebnis(AUSFALL, f"{a.name} ab {a.von} ist ausgefallen.")
        if vorher and vorher.an_ist and a.ab_ist:
            rest, geplant = minuten(vorher.an_ist, a.ab_ist), minuten(vorher.an_plan, a.ab_plan)
            if rest < 0:
                return Ergebnis(ANSCHLUSS, f"{a.name} war in {a.von} schon {-rest} Min. weg.")
            if rest < min(knapper_umstieg, geplant):
                return Ergebnis(KNAPP, f"In {a.von} blieben nur {rest} statt {geplant} Min. zum Umsteigen.")
        vorher = a

    if jetzt < abschnitte[0].ab_plan:
        return Ergebnis(GEPLANT, "Noch nicht losgefahren.")
    ziel = abschnitte[-1]
    for a in abschnitte:
        if a.an_ist is None or (a is not abschnitte[0] and a.ab_ist is None):
            if jetzt < ziel.an_plan:
                return Ergebnis(LAEUFT, "Noch unterwegs.")
            return Ergebnis(UNBEKANNT, f"{a.name}: keine Ist-Daten.")
    if jetzt < ziel.an_ist:
        return Ergebnis(LAEUFT, f"Noch unterwegs, Ankunft voraussichtlich {ziel.an_ist:%H:%M}.")
    if ziel.stand < ziel.an_ist:
        return Ergebnis(UNBEKANNT, f"Letzter Stand {ziel.stand:%H:%M} ist älter als die erwartete "
                                   f"Ankunft {ziel.an_ist:%H:%M}.")
    verspaetung = max(0, minuten(ziel.an_plan, ziel.an_ist))
    return Ergebnis(BERECHNET, f"Ankunft {ziel.an_ist:%H:%M} statt {ziel.an_plan:%H:%M}.", verspaetung)
