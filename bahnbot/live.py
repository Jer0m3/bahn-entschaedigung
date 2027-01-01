"""Live-Daten aus der DB Timetables API."""
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

from . import bahnhoefe
from .modelle import BotFehler, Fund, Messung, fahrt_von_halt, jetzt, waehle, zugname

BASIS = "https://apis.deutschebahn.com/db-api-marketplace/apis/timetables/v1"
PAUSE = 1.5            # Sekunden zwischen Abrufen, also höchstens 40 statt der erlaubten 60 je Minute
SUCHSTUNDEN = 6        # So lange nach der Abfahrt wird die Ankunft am Ziel gesucht


def _zeit(text):
    return datetime.strptime(text, "%y%m%d%H%M") if text else None


class Live:
    name = "live"

    def __init__(self, client_id, api_key, hole=None):
        self._kopf = {"DB-Client-Id": client_id, "DB-Api-Key": api_key, "Accept": "application/xml"}
        self._hole = hole or self._http
        self._letzter = 0.0
        self.neuer_durchgang()

    def neuer_durchgang(self):
        """Innerhalb eines Durchgangs wird jede Adresse nur einmal abgerufen."""
        self._puffer = {}

    # --- Abruf ---

    def _http(self, pfad):
        time.sleep(max(0, self._letzter + PAUSE - time.monotonic()))
        try:
            with urllib.request.urlopen(urllib.request.Request(BASIS + pfad, headers=self._kopf), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (401, 403):
                raise BotFehler("Die DB-API lehnt den Zugang ab. Bitte DB_CLIENT_ID und DB_API_KEY prüfen.") from None
            raise BotFehler(f"Die DB-API antwortet mit Fehler {e.code}.") from None
        except OSError:
            raise BotFehler("Die DB-API ist nicht erreichbar.") from None
        finally:
            self._letzter = time.monotonic()

    def _xml(self, pfad):
        if pfad not in self._puffer:
            daten = self._hole(pfad)
            try:
                self._puffer[pfad] = ET.fromstring(daten) if daten else None
            except ET.ParseError:
                raise BotFehler("Die DB-API hat eine unlesbare Antwort geliefert.") from None
        return self._puffer[pfad]

    def _plan(self, eva, stunde):
        wurzel = self._xml(f"/plan/{eva}/{stunde:%y%m%d}/{stunde:%H}")
        return wurzel.findall("s") if wurzel is not None else []

    # --- Schnittstelle, gleich wie bei Historie ---

    def finde(self, a):
        ziele = bahnhoefe.evas(a.nach)
        kandidaten = {}
        for von in bahnhoefe.evas(a.von):
            for s in self._plan(von, a.ab_plan):
                dp, tl = s.find("dp"), s.find("tl")
                if dp is not None and tl is not None and dp.get("pt"):
                    kandidaten[fahrt_von_halt(s.get("id"))[0]] = (von, s, _zeit(dp.get("pt")))
        gesucht = {lauf for lauf, k in kandidaten.items() if k[2] == a.ab_plan}
        funde = {}
        # Ohne Zug zur genannten Minute reichen zwei Stunden, um andere Abfahrten vorzuschlagen.
        for versatz in range(SUCHSTUNDEN + 1 if gesucht else 2):
            if gesucht and not gesucht - funde.keys():
                break
            for nach in ziele:
                for z in self._plan(nach, a.ab_plan + timedelta(hours=versatz)):
                    ar = z.find("ar")
                    lauf, nummer = fahrt_von_halt(z.get("id"))
                    if ar is None or not ar.get("pt") or lauf not in kandidaten or lauf in funde:
                        continue
                    von, s, ab = kandidaten[lauf]
                    if nummer <= fahrt_von_halt(s.get("id"))[1]:
                        continue
                    tl = s.find("tl")
                    funde[lauf] = Fund(zugname(tl.get("c"), s.find("dp").get("l"), tl.get("n")), tl.get("c"),
                                       ab, _zeit(ar.get("pt")), von, nach, s.get("id"), z.get("id"))
        return waehle(list(funde.values()), a)

    def ist(self, a):
        """Aktueller Stand, oder None, wenn es für diesen Zug keine Änderungsdaten gibt."""
        ab = aenderung(self._xml(f"/fchg/{a.von_eva}"), a.von_halt, "dp")
        an = aenderung(self._xml(f"/fchg/{a.nach_eva}"), a.nach_halt, "ar")
        return messung(ab, an, jetzt(), self.name)


def aenderung(wurzel, halt_id, art):
    """Änderung eines Halts aus einer fchg-Antwort. art: „dp“ = Abfahrt, „ar“ = Ankunft."""
    for s in wurzel.findall("s") if wurzel is not None else []:
        if s.get("id") == halt_id:
            e = s.find(art)
            if e is None:
                return None
            return {"zeit": _zeit(e.get("ct")), "ausfall": e.get("cs") == "c",
                    "codes": {m.get("c") for m in (*s.findall("m"), *e.findall("m")) if m.get("c")}}
    return None


def messung(ab, an, stand, quelle):
    ab_ist, an_ist = (t["zeit"] if t else None for t in (ab, an))
    ausfall = any(t and t["ausfall"] for t in (ab, an))
    if not (ab_ist or an_ist or ausfall):
        return None
    codes = sorted({c for t in (ab, an) if t for c in t["codes"]})
    return Messung(stand, ab_ist, an_ist, ausfall, quelle, ",".join(codes))
