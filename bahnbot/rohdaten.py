"""Aktuelle Fahrten ohne eigenen API-Zugang.

Der Datensatz veröffentlicht mehrmals täglich die unveränderten Antworten der Timetables API.
Die Auswertung ist deshalb dieselbe wie bei Live, nur der Abruf ist anders.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

from . import bahnhoefe, datensatz
from .live import SUCHSTUNDEN, Live, aenderung, messung
from .modelle import BotFehler

API = "https://apis.deutschebahn.com/db-api-marketplace/apis/timetables/v1"
NAME = re.compile(r"date_(\d{4}-\d\d-\d\d)_hour_([\d_]+)\.parquet$")


class Rohdaten(Live):
    name = "rohdaten"

    def __init__(self):
        super().__init__("", "", hole=lambda pfad: None)

    def neuer_durchgang(self):
        super().neuer_durchgang()
        self._listen = {}

    def _dateien(self, tag):
        """[(Stunden, Pfad)] für einen Tag. Die Stunde 0 liegt im Ordner des Vortags."""
        if tag not in self._listen:
            liste = []
            for ordner in (tag - timedelta(days=1), tag):
                for pfad in datensatz.dateien(f"raw_data/year={ordner.year}/month={ordner.month}/day={ordner.day}"):
                    treffer = NAME.search(pfad)
                    if treffer and treffer[1] == f"{tag:%Y-%m-%d}":
                        liste.append(({int(h) for h in treffer[2].split("_")}, pfad))
            self._listen[tag] = liste
        return self._listen[tag]

    def _antworten(self, pfade, dateien, zeitraum):
        """[(API-Pfad, Abrufzeit, XML)], älteste zuerst."""
        if not dateien:
            return []
        liste = ", ".join(f"'{datensatz.BASIS}/{d}'" for d in sorted(dateien))
        zeilen = datensatz.sql(
            f"SELECT url, timestamp, response_data FROM read_parquet([{liste}]) "
            "WHERE list_contains(?, url) AND status_code = '200' ORDER BY timestamp",
            [[API + p for p in pfade]], zeitraum)
        return [(url.removeprefix(API), zeit, xml) for url, zeit, xml in zeilen if xml]

    def finde(self, a):
        """Alle nötigen Fahrplanstunden in einem Zug laden, dann wie bei Live suchen."""
        stunden = [a.ab_plan + timedelta(hours=h) for h in range(SUCHSTUNDEN + 1)]
        dateien = {h: [p for std, p in self._dateien(h.date()) if h.hour in std] for h in stunden[:1]}
        if not dateien[stunden[0]]:
            raise BotFehler(f"Für den {a.ab_plan:%d.%m.%Y}, {a.ab_plan:%H} Uhr, fehlen die Daten "
                            "(noch nicht veröffentlicht oder Lücke im Datensatz).")
        # Meist liegt die Ankunft in den ersten Stunden. Erst danach weiter hinten suchen.
        for bis in (2, SUCHSTUNDEN + 1):
            for h in stunden[:bis]:
                dateien.setdefault(h, [p for std, p in self._dateien(h.date()) if h.hour in std])
            pfade = {f"/plan/{e}/{h:%y%m%d}/{h:%H}" for h in stunden[:bis]
                     for e in (*bahnhoefe.evas(a.von), *bahnhoefe.evas(a.nach))} - self._puffer.keys()
            for pfad, _, xml in self._antworten(
                    pfade, {p for h in stunden[:bis] for p in dateien[h]}, f"{a.ab_plan:%d.%m.%Y}"):
                self._puffer[pfad] = ET.fromstring(xml)
            try:
                return super().finde(a)
            except BotFehler:
                if bis > 2:
                    raise

    def ist(self, a):
        """Alle Stände seit der Abfahrt zusammenführen. Der jeweils neueste bekannte Wert zählt."""
        ende = a.an_plan + timedelta(hours=14)
        tage = {(a.ab_plan + timedelta(days=t)).date() for t in range((ende.date() - a.ab_plan.date()).days + 1)}
        dateien = {p for tag in tage for std, p in self._dateien(tag)
                   if datetime(tag.year, tag.month, tag.day, max(std)) >= a.ab_plan.replace(minute=0)
                   and datetime(tag.year, tag.month, tag.day, min(std)) <= ende}
        pfade = {f"/fchg/{e}" for e in (a.von_eva, a.nach_eva)}
        teile, stand = {}, None
        for pfad, zeit, xml in self._antworten(pfade, dateien, f"{a.ab_plan:%d.%m.%Y}"):
            wurzel = ET.fromstring(xml)
            for eva, halt, art in ((a.von_eva, a.von_halt, "dp"), (a.nach_eva, a.nach_halt, "ar")):
                neu = aenderung(wurzel, halt, art) if pfad == f"/fchg/{eva}" else None
                if neu:
                    alt = teile.get(art, {})
                    teile[art] = {"zeit": neu["zeit"] or alt.get("zeit"), "ausfall": neu["ausfall"],
                                  "codes": neu["codes"]}
                    stand = zeit
        return messung(teile.get("dp"), teile.get("ar"), stand, self.name)
