"""Ticketarten und ihre Regeln. Quellen stehen in REGELN.md.

Neue Ticketart: Klasse mit `zeitraum`, `preis` und `bewerte` schreiben und in TICKETS eintragen.
Andere Zeitkarten brauchen nur einen weiteren Eintrag mit eigenen Werten.
"""
import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal

from .modelle import BotFehler


@dataclass(frozen=True)
class Bewertung:
    betrag: Decimal             # nach vorsichtiger Auslegung
    betrag_eventuell: Decimal   # wenn alle Minuten zusammengerechnet werden
    faelle: int                 # einzelne Fälle ab 60 Minuten
    kleine_minuten: int         # Summe der Fälle von 20 bis 59 Minuten
    hoechstbetrag: Decimal
    auszahlbar: bool
    eventuell_auszahlbar: bool


@dataclass(frozen=True)
class Zeitkarte:
    name: str
    pauschale: Decimal
    preise: tuple                        # (gültig ab, Preis), neueste zuerst
    einheit: int = 60                    # Minuten je Fall
    sammeln_ab: int = 20                 # kleinere Verspätungen zählen gar nicht
    anteil: Decimal = Decimal("0.25")
    grenze: Decimal = Decimal("4.00")    # ausgezahlt wird nur, was darüber liegt
    nur_nahverkehr: bool = True

    def zeitraum(self, tag):
        return tag.replace(day=1), tag.replace(day=calendar.monthrange(tag.year, tag.month)[1])

    def preis(self, tag):
        for ab, preis in self.preise:
            if tag >= ab:
                return preis
        raise BotFehler(f"Für {tag:%m/%Y} ist kein Preis hinterlegt. Bitte TICKETPREIS in config.py setzen.")

    def bewerte(self, verspaetungen, preis):
        """Alle bestätigten Verspätungen (Minuten) eines Geltungszeitraums."""
        faelle = sum(m >= self.einheit for m in verspaetungen)
        kleine = sum(m for m in verspaetungen if self.sammeln_ab <= m < self.einheit)
        alle = [m for m in verspaetungen if m >= self.sammeln_ab]
        sicher = faelle + kleine // self.einheit
        # Zusammenrechnen setzt laut Tarif „wiederholte Verspätungsfälle“ voraus.
        eventuell = max(sicher, sum(alle) // self.einheit if len(alle) > 1 else 0)
        hoechst = (preis * self.anteil).quantize(Decimal("0.01"), ROUND_DOWN)
        betrag, mehr = (min(n * self.pauschale, hoechst) for n in (sicher, eventuell))
        return Bewertung(betrag, mehr, faelle, kleine, hoechst, betrag > self.grenze, mehr > self.grenze)


TICKETS = {
    "deutschlandticket": Zeitkarte(
        name="Deutschlandticket",
        pauschale=Decimal("1.50"),
        preise=((date(2027, 1, 1), Decimal("66.80")), (date(2026, 1, 1), Decimal("63.00"))),
    ),
}


def ticket(schluessel):
    try:
        return TICKETS[schluessel]
    except KeyError:
        raise BotFehler(f"Ticketart „{schluessel}“ gibt es noch nicht. Möglich: {', '.join(TICKETS)}") from None


# --- Fristen ---

def plus_monate(tag, monate):
    jahr, monat = divmod(tag.year * 12 + tag.month - 1 + monate, 12)
    return date(jahr, monat + 1, min(tag.day, calendar.monthrange(jahr, monat + 1)[1]))


def warnung_ab(fahrtag):
    return plus_monate(fahrtag, 3)


def letzter_tag(fahrtag):
    return plus_monate(fahrtag, 12)


def einreichbar_ab(zeitraum):
    return zeitraum[1] + timedelta(days=1)
