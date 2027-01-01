"""SQLite-Ablage für Fahrten, Messungen und Vorlagen."""
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from .modelle import Abschnitt, BotFehler, Messung, fahrt_von_halt

STATUS = ("offen", "geprüft", "Entwurf", "gesendet", "bezahlt", "abgelehnt")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fahrten (
    id INTEGER PRIMARY KEY,
    schluessel TEXT NOT NULL UNIQUE,      -- verhindert doppelte Einträge
    ticketart TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'offen',
    gefahren INTEGER,                     -- NULL = noch nicht gefragt
    ankunft TEXT                          -- vom Nutzer bestätigte Ankunft
);
CREATE TABLE IF NOT EXISTS abschnitte (
    id INTEGER PRIMARY KEY,
    fahrt_id INTEGER NOT NULL REFERENCES fahrten(id) ON DELETE CASCADE,
    pos INTEGER NOT NULL,
    von TEXT NOT NULL, nach TEXT NOT NULL, ab_plan TEXT NOT NULL, zugwunsch TEXT,
    zug TEXT, gattung TEXT, an_plan TEXT,
    von_eva TEXT, nach_eva TEXT, von_halt TEXT, nach_halt TEXT
);
CREATE TABLE IF NOT EXISTS messungen (
    id INTEGER PRIMARY KEY,
    abschnitt_id INTEGER NOT NULL REFERENCES abschnitte(id) ON DELETE CASCADE,
    stand TEXT NOT NULL, ab_ist TEXT, an_ist TEXT, ausfall INTEGER NOT NULL,
    quelle TEXT NOT NULL, codes TEXT NOT NULL DEFAULT '',
    UNIQUE (abschnitt_id, quelle, stand)
);
CREATE TABLE IF NOT EXISTS vorlagen (name TEXT PRIMARY KEY, strecke TEXT NOT NULL);
"""

PLANFELDER = ("zug", "gattung", "an_plan", "von_eva", "nach_eva", "von_halt", "nach_halt")


@dataclass
class Fahrt:
    id: int
    ticketart: str
    status: str
    gefahren: bool | None
    ankunft: datetime | None
    abschnitte: list[Abschnitt] = field(default_factory=list)

    @property
    def datum(self):
        return self.abschnitte[0].ab_plan.date()

    @property
    def von(self):
        return self.abschnitte[0].von

    @property
    def nach(self):
        return self.abschnitte[-1].nach

    @property
    def an_plan(self):
        return self.abschnitte[-1].an_plan


def _zeit(text):
    return datetime.fromisoformat(text) if text else None


def _text(zeit):
    return zeit.isoformat(timespec="minutes") if zeit else None


class Speicher:
    def __init__(self, pfad):
        if str(pfad) != ":memory:":
            pfad.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(pfad)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    # --- Fahrten ---

    def neue_fahrt(self, abschnitte, ticketart):
        erster = abschnitte[0]
        schluessel = f"{_text(erster.ab_plan)}|{erster.von.casefold()}"
        try:
            with self.db:
                fahrt_id = self.db.execute(
                    "INSERT INTO fahrten (schluessel, ticketart) VALUES (?, ?)",
                    (schluessel, ticketart)).lastrowid
                self.db.executemany(
                    "INSERT INTO abschnitte (fahrt_id, pos, von, nach, ab_plan, zugwunsch) VALUES (?,?,?,?,?,?)",
                    [(fahrt_id, i, a.von, a.nach, _text(a.ab_plan), a.zugwunsch)
                     for i, a in enumerate(abschnitte)])
        except sqlite3.IntegrityError:
            alte = self.db.execute("SELECT id FROM fahrten WHERE schluessel = ?", (schluessel,)).fetchone()
            raise BotFehler(f"Diese Fahrt gibt es schon als Nr. {alte['id']}.") from None
        return fahrt_id

    def fahrt(self, fahrt_id):
        zeile = self.db.execute("SELECT * FROM fahrten WHERE id = ?", (fahrt_id,)).fetchone()
        if not zeile:
            raise BotFehler(f"Fahrt Nr. {fahrt_id} gibt es nicht.")
        return self._baue(zeile)

    def fahrten(self):
        alle = [self._baue(z) for z in self.db.execute("SELECT * FROM fahrten")]
        return sorted(alle, key=lambda f: f.abschnitte[0].ab_plan)

    def loesche(self, fahrt_id):
        fahrt = self.fahrt(fahrt_id)
        if fahrt.status not in ("offen", "geprüft"):
            raise BotFehler(f"Nr. {fahrt_id} hat den Status „{fahrt.status}“ und bleibt als Nachweis erhalten.")
        with self.db:
            self.db.execute("DELETE FROM fahrten WHERE id = ?", (fahrt_id,))

    def bestaetige(self, fahrt_id, gefahren, ankunft):
        with self.db:
            self.db.execute("UPDATE fahrten SET gefahren = ?, ankunft = ?, status = 'geprüft' WHERE id = ?",
                            (int(gefahren), _text(ankunft), fahrt_id))

    def _baue(self, zeile):
        gefahren = None if zeile["gefahren"] is None else bool(zeile["gefahren"])
        fahrt = Fahrt(zeile["id"], zeile["ticketart"], zeile["status"], gefahren, _zeit(zeile["ankunft"]))
        for z in self.db.execute("SELECT * FROM abschnitte WHERE fahrt_id = ? ORDER BY pos", (fahrt.id,)):
            a = Abschnitt(z["von"], z["nach"], _zeit(z["ab_plan"]), z["zugwunsch"], z["id"])
            for feld in PLANFELDER:
                setattr(a, feld, _zeit(z[feld]) if feld == "an_plan" else z[feld])
            self._letzter_stand(a)
            fahrt.abschnitte.append(a)
        return fahrt

    def _letzter_stand(self, a):
        """Neueste bekannte Werte. Eine spätere leere Antwort löscht ältere Daten nicht."""
        for m in self.db.execute("SELECT * FROM messungen WHERE abschnitt_id = ? ORDER BY stand", (a.id,)):
            a.ab_ist = _zeit(m["ab_ist"]) or a.ab_ist
            a.an_ist = _zeit(m["an_ist"]) or a.an_ist
            a.ausfall = bool(m["ausfall"])
            a.stand = _zeit(m["stand"])

    # --- Plan- und Ist-Daten ---

    def setze_plan(self, abschnitt, fund):
        """Gefundenen Zug eintragen. Derselbe Zuglauf darf in keiner zweiten Fahrt stecken."""
        lauf, _ = fahrt_von_halt(fund.von_halt)
        doppelt = self.db.execute(
            "SELECT fahrt_id FROM abschnitte WHERE von_halt LIKE ? || '-%' AND fahrt_id != "
            "(SELECT fahrt_id FROM abschnitte WHERE id = ?)", (lauf, abschnitt.id)).fetchone()
        if doppelt:
            raise BotFehler(f"{fund.zug} steckt an diesem Tag schon in Fahrt Nr. {doppelt['fahrt_id']}.")
        werte = [_text(fund.an_plan) if f == "an_plan" else getattr(fund, f) for f in PLANFELDER]
        with self.db:
            self.db.execute(
                f"UPDATE abschnitte SET {', '.join(f'{f} = ?' for f in PLANFELDER)} WHERE id = ?",
                (*werte, abschnitt.id))

    def setze_geplante_ankunft(self, abschnitt_id, zeit):
        with self.db:
            self.db.execute("UPDATE abschnitte SET an_plan = ? WHERE id = ?", (_text(zeit), abschnitt_id))

    def speichere_messung(self, abschnitt_id, m: Messung):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO messungen (abschnitt_id, stand, ab_ist, an_ist, ausfall, quelle, codes) "
                "VALUES (?,?,?,?,?,?,?)",
                (abschnitt_id, _text(m.stand), _text(m.ab_ist), _text(m.an_ist), int(m.ausfall), m.quelle, m.codes))

    # --- Vorlagen ---

    def merke_vorlage(self, name, strecke):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO vorlagen VALUES (?, ?)", (name, json.dumps(strecke)))

    def vorlage(self, name):
        zeile = self.db.execute("SELECT strecke FROM vorlagen WHERE name = ?", (name,)).fetchone()
        if not zeile:
            raise BotFehler(f"Vorlage „{name}“ gibt es nicht.")
        return json.loads(zeile["strecke"])

    def vorlagen(self):
        return {z["name"]: json.loads(z["strecke"]) for z in self.db.execute("SELECT * FROM vorlagen ORDER BY name")}
