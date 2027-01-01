"""Der eigentliche Bot. Kommandozeile und spätere Webseite rufen nur diese Klasse auf."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from . import bahnhoefe
from .modelle import FERNVERKEHR, Abschnitt, EingabeFehler, BotFehler, jetzt, minuten
from .pruefung import BERECHNET, UNBEKANNT, Ergebnis, pruefe
from .tickets import Bewertung, einreichbar_ab, letzter_tag, ticket, warnung_ab

VORLAUF = timedelta(minutes=60)      # ab dann wird am Reisetag abgefragt
NACHLAUF = timedelta(hours=5)        # so lange nach der geplanten Ankunft


@dataclass
class Monat:
    zeitraum: tuple
    ticketname: str
    bewertung: Bewertung
    gezaehlt: list          # (Fahrt, Minuten)
    unbestaetigt: list      # (Fahrt, Ergebnis)
    einreichbar_ab: object
    frist: object
    warnung: bool


class Bot:
    def __init__(self, speicher, einstellungen, live=None, rohdaten=None, historie=None, uhr=jetzt):
        self.speicher = speicher
        self.einstellungen = einstellungen
        self.live = live
        self.rohdaten = rohdaten
        self.historie = historie
        self.uhr = uhr

    # --- Eintragen ---

    def neue_fahrt(self, tag, strecke):
        """strecke: {"von", "ab", "nach", "umstiege": [[Bahnhof, Abfahrt], …], "zug"}"""
        halte = [[bahnhoefe.finde(ort), ab]
                 for ort, ab in ([strecke["von"], strecke["ab"]], *strecke.get("umstiege", []))]
        ziele = [h[0] for h in halte[1:]] + [bahnhoefe.finde(strecke["nach"])]
        abschnitte, letzte = [], None
        for i, ((von, ab), nach) in enumerate(zip(halte, ziele)):
            zeit = datetime.combine(tag, ab if not isinstance(ab, str) else uhrzeit(ab))
            if letzte and zeit < letzte:      # Umstieg nach Mitternacht
                zeit += timedelta(days=1)
            letzte = zeit
            abschnitte.append(Abschnitt(von, nach, zeit, strecke.get("zug") if i == 0 else None))
        art = self.einstellungen["TICKETART"]
        ticket(art)
        return self.speicher.neue_fahrt(abschnitte, art)

    # --- Daten holen ---

    def trage_ein(self, tag, strecke):
        """Neue Fahrt samt erster Abfrage. Passt die Eingabe nicht zum Fahrplan, wird nichts gespeichert."""
        fahrt_id = self.neue_fahrt(tag, strecke)
        try:
            return fahrt_id, self.aktualisiere(fahrt_id, streng=True)
        except EingabeFehler:
            self.speicher.loesche(fahrt_id)
            raise

    def aktualisiere(self, fahrt_id, streng=False):
        """Plan- und Ist-Daten holen. Gibt Hinweise zurück, statt beim ersten Problem abzubrechen."""
        hinweise = []
        for quelle in (self.live, self.rohdaten):
            if quelle:
                quelle.neuer_durchgang()
        fahrt = self.speicher.fahrt(fahrt_id)
        for a in fahrt.abschnitte:
            a.nur_nahverkehr = ticket(fahrt.ticketart).nur_nahverkehr
            probleme = []
            for quelle in self._quellen(a):
                try:
                    if not a.von_halt:
                        fund = quelle.finde(a)
                        self.speicher.setze_plan(a, fund)
                        for feld, wert in vars(fund).items():
                            setattr(a, feld, wert)
                    messung = quelle.ist(a)
                except BotFehler as e:
                    if streng and isinstance(e, EingabeFehler):
                        raise
                    probleme.append(f"{a.name}: {e}")
                    continue
                if messung:
                    self.speicher.speichere_messung(a.id, messung)
                    probleme = []
                    break
            hinweise += probleme[-1:]
        return hinweise

    def _quellen(self, a):
        """Live nur mit Zugang und rund um den Reisetag. Die Monatsdateien sind schneller als die
        Rohdaten, erscheinen aber erst nach dem Monatsende."""
        seit_abfahrt = self.uhr() - a.ab_plan
        quellen = []
        if self.live and timedelta(hours=-12) <= seit_abfahrt <= timedelta(hours=36):
            quellen.append(self.live)
        if self.historie and (a.ab_plan.year, a.ab_plan.month) < (self.uhr().year, self.uhr().month):
            quellen.append(self.historie)
        if self.rohdaten and a.ab_plan <= self.uhr():
            quellen.append(self.rohdaten)
        return quellen

    def abfragen(self):
        """Ein Durchgang am Reisetag: alle Fahrten, die gerade laufen oder gleich beginnen."""
        if not self.live:
            raise BotFehler("Für die Live-Abfrage fehlen DB_CLIENT_ID und DB_API_KEY in config.py.")
        self.live.neuer_durchgang()
        ergebnisse = []
        for fahrt in self.speicher.fahrten():
            erster, letzter = fahrt.abschnitte[0], fahrt.abschnitte[-1]
            ende = (letzter.an_plan or letzter.ab_plan + timedelta(hours=3)) + NACHLAUF
            if fahrt.status != "offen" or not erster.ab_plan - VORLAUF <= self.uhr() <= ende:
                continue
            if self.pruefe(fahrt.id).art == BERECHNET:
                continue
            hinweise = self.aktualisiere(fahrt.id)
            ergebnisse.append((self.speicher.fahrt(fahrt.id), self.pruefe(fahrt.id), hinweise))
        return ergebnisse

    # --- Prüfen und bestätigen ---

    def pruefe(self, fahrt_id):
        fahrt = self.speicher.fahrt(fahrt_id)
        if fahrt.gefahren is False:
            return Ergebnis(BERECHNET, "Nicht gefahren.", 0)
        if fahrt.ankunft:
            if not fahrt.an_plan:
                return Ergebnis(UNBEKANNT, "Ankunft bestätigt, aber die geplante Ankunft fehlt.")
            return Ergebnis(BERECHNET, f"Ankunft {fahrt.ankunft:%H:%M} statt {fahrt.an_plan:%H:%M}, von dir bestätigt.",
                            max(0, minuten(fahrt.an_plan, fahrt.ankunft)))
        return pruefe(fahrt.abschnitte, self.uhr(), self.einstellungen["KNAPPER_UMSTIEG"])

    def warnungen(self, fahrt):
        if not ticket(fahrt.ticketart).nur_nahverkehr:
            return []
        return [f"{a.name} ist Fernverkehr. Dort gilt das {ticket(fahrt.ticketart).name} normalerweise nicht."
                for a in fahrt.abschnitte if a.gattung in FERNVERKEHR]

    def bestaetige(self, fahrt_id, ankunft=None, gefahren=True, geplant=None):
        """ankunft: Uhrzeit laut Nutzer. Ohne Angabe gilt die berechnete Ankunft.
        geplant: planmäßige Ankunft laut Nutzer, nur falls Fahrplandaten fehlen."""
        fahrt = self.speicher.fahrt(fahrt_id)
        if fahrt.status not in ("offen", "geprüft"):
            raise BotFehler(f"Nr. {fahrt_id} hat schon den Status „{fahrt.status}“.")
        zeitpunkt = None
        start = fahrt.abschnitte[0].ab_plan
        if gefahren:
            plan = fahrt.an_plan or (geplant and _nach(start, geplant))
            if not plan:
                raise BotFehler("Die geplante Ankunft ist unbekannt. Bitte beide Zeiten angeben: "
                                "tatsächliche und geplante Ankunft.")
            if ankunft is None:
                ergebnis = pruefe(fahrt.abschnitte, self.uhr(), self.einstellungen["KNAPPER_UMSTIEG"])
                if ergebnis.minuten is None:
                    raise BotFehler(f"{ergebnis.art}: {ergebnis.text} Bitte die Ankunftszeit angeben.")
                zeitpunkt = fahrt.abschnitte[-1].an_ist
            else:
                zeitpunkt = _nach(start, ankunft)
            if zeitpunkt > self.uhr():
                raise BotFehler(f"Die Ankunft {zeitpunkt:%d.%m. %H:%M} liegt in der Zukunft.")
            if not fahrt.an_plan:
                self.speicher.setze_geplante_ankunft(fahrt.abschnitte[-1].id, plan)
        self.speicher.bestaetige(fahrt_id, gefahren, zeitpunkt)
        return self.pruefe(fahrt_id)

    # --- Anspruch ---

    def ansprueche(self):
        """Je Ticketart und Geltungszeitraum eine Bewertung."""
        gruppen = {}
        for fahrt in self.speicher.fahrten():
            zeitraum = ticket(fahrt.ticketart).zeitraum(fahrt.datum)
            gruppen.setdefault((zeitraum, fahrt.ticketart), []).append(fahrt)
        return [self._monat(z, art, fahrten) for (z, art), fahrten in sorted(gruppen.items())]

    def _monat(self, zeitraum, art, fahrten):
        karte = ticket(art)
        gezaehlt, unbestaetigt = [], []
        for fahrt in fahrten:
            ergebnis = self.pruefe(fahrt.id)
            if fahrt.status == "offen":
                if ergebnis.frage_noetig or (ergebnis.minuten or 0) >= karte.sammeln_ab:
                    unbestaetigt.append((fahrt, ergebnis))
            elif fahrt.gefahren and (ergebnis.minuten or 0) >= karte.sammeln_ab:
                gezaehlt.append((fahrt, ergebnis.minuten))
        eigener = self.einstellungen["TICKETPREIS"]
        preis = Decimal(str(eigener)) if eigener else karte.preis(zeitraum[0])
        tage = [f.datum for f, _ in gezaehlt + unbestaetigt] or [zeitraum[1]]
        return Monat(zeitraum, karte.name, karte.bewerte([m for _, m in gezaehlt], preis), gezaehlt, unbestaetigt,
                     einreichbar_ab(zeitraum), letzter_tag(min(tage)), self.uhr().date() >= warnung_ab(min(tage)))


def _nach(start, zeit):
    """Erster Zeitpunkt mit dieser Uhrzeit ab der Abfahrt, also auch nach Mitternacht."""
    zeitpunkt = datetime.combine(start.date(), zeit)
    return zeitpunkt if zeitpunkt >= start else zeitpunkt + timedelta(days=1)


def uhrzeit(text):
    try:
        return datetime.strptime(text.strip().replace(".", ":"), "%H:%M").time()
    except ValueError:
        raise BotFehler(f"„{text}“ ist keine Uhrzeit. Beispiel: 07:32") from None
