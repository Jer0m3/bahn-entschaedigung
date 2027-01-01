"""Gemeinsame Datentypen. Zeiten sind deutsche Ortszeit ohne Zonenangabe, wie in der API."""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
FERNVERKEHR = {"ICE", "IC", "EC", "ECE", "RJ", "RJX", "NJ", "TGV", "FLX", "EN", "ES", "WB"}


class BotFehler(Exception):
    """Fehler mit einer Meldung, die der Nutzer direkt lesen kann."""


class EingabeFehler(BotFehler):
    """Bahnhof, Abfahrt oder Zug passt nicht zum Fahrplan: Die Eingabe muss korrigiert werden."""


def jetzt():
    return datetime.now(BERLIN).replace(tzinfo=None, second=0, microsecond=0)


def minuten(von, bis):
    """Echte Minuten zwischen zwei Ortszeiten, auch über die Zeitumstellung."""
    sekunden = bis.replace(tzinfo=BERLIN).timestamp() - von.replace(tzinfo=BERLIN).timestamp()
    return int(sekunden // 60)


@dataclass
class Abschnitt:
    """Ein Zug von einem Bahnhof zum nächsten Umstieg oder zum Ziel."""
    von: str
    nach: str
    ab_plan: datetime
    zugwunsch: str | None = None   # Zugnummer, falls mehrere Züge zur selben Minute fahren
    id: int | None = None
    nur_nahverkehr: bool = False   # Ticket gilt nicht im Fernverkehr
    # aus dem Fahrplan
    zug: str | None = None
    gattung: str | None = None
    an_plan: datetime | None = None
    von_eva: str | None = None
    nach_eva: str | None = None
    von_halt: str | None = None
    nach_halt: str | None = None
    # aus den Ist-Daten
    ab_ist: datetime | None = None
    an_ist: datetime | None = None
    ausfall: bool = False
    stand: datetime | None = None

    @property
    def name(self):
        return self.zug or f"Zug {self.ab_plan:%H:%M} ab {self.von}"


@dataclass
class Fund:
    """Ein im Fahrplan gefundener Zug."""
    zug: str
    gattung: str
    ab_plan: datetime
    an_plan: datetime
    von_eva: str
    nach_eva: str
    von_halt: str
    nach_halt: str


@dataclass
class Messung:
    stand: datetime
    ab_ist: datetime | None
    an_ist: datetime | None
    ausfall: bool
    quelle: str
    codes: str = ""


def fahrt_von_halt(halt_id):
    """Halt-ID = Zuglauf-Datum-Haltnummer. Ohne die letzte Zahl ist es die Fahrt des Zuges."""
    lauf, _, nummer = halt_id.rpartition("-")
    return lauf, int(nummer)


def waehle(funde, abschnitt):
    """Genau einen Zug bestimmen. Bei Mehrdeutigkeit nachfragen statt raten."""
    if abschnitt.nur_nahverkehr and not abschnitt.zugwunsch:
        # Fernverkehr nur, wenn sonst nichts passt: Einzelne IC-Strecken sind freigegeben.
        nah = [f for f in funde if f.gattung not in FERNVERKEHR]
        if nah and (any(f.ab_plan == abschnitt.ab_plan for f in nah)
                    or not any(f.ab_plan == abschnitt.ab_plan for f in funde)):
            funde = nah
    andere = sorted({(f.ab_plan, f.zug) for f in funde if f.ab_plan != abschnitt.ab_plan})
    funde = [f for f in funde if f.ab_plan == abschnitt.ab_plan]
    wunsch = abschnitt.zugwunsch
    if wunsch:
        kern = wunsch.replace(" ", "").upper()
        funde = [f for f in funde if kern in _namen(f)]
    wo = f"{abschnitt.ab_plan:%d.%m.%Y %H:%M} ab {abschnitt.von} nach {abschnitt.nach}"
    if not funde:
        if andere:
            raise EingabeFehler(f"Keinen passenden Zug gefunden: {wo}. Laut Fahrplan ab: "
                                + ", ".join(f"{ab:%H:%M} {zug}" for ab, zug in andere[:8]))
        # Gar kein Zug auf der Strecke: Das kann auch eine Lücke in den Daten sein.
        raise BotFehler(f"Keinen passenden Zug gefunden: {wo}. Stimmen Abfahrtszeit und Bahnhofsnamen?")
    if len({(f.an_plan, f.nach_halt) for f in funde}) > 1:
        raise EingabeFehler(f"Mehrere Züge passen: {wo}. Bitte Zug angeben: "
                            + ", ".join(f"{f.zug} (an {f.an_plan:%H:%M})" for f in funde))
    return funde[0]


def _namen(fund):
    """'RB25 (10570)' soll auf RB25, 10570 und RB10570 passen."""
    linie, _, nummer = fund.zug.partition(" (")
    nummer = nummer.rstrip(")") or linie.split()[-1]
    return {linie.replace(" ", "").upper(), nummer, f"{fund.gattung}{nummer}".upper()}


def zugname(gattung, linie, nummer):
    if linie:
        linie = linie if linie[0].isalpha() else f"{gattung}{linie}"
        return f"{linie} ({nummer})"
    return f"{gattung} {nummer}"
