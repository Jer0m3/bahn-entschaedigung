"""Ältere Fahrten aus dem Datensatz piebro/deutsche-bahn-data (CC BY 4.0, Deutsche Bahn)."""
from datetime import timedelta

from . import bahnhoefe
from .datensatz import BASIS, sql
from .modelle import BotFehler, Fund, Messung, fahrt_von_halt, waehle, zugname

SUCHSTUNDEN = 6
NAEHE = timedelta(minutes=30)      # Umkreis für Vorschläge bei falscher Abfahrtszeit
LAUF = "regexp_replace({}.id, '-[0-9]+$', '')"


class Historie:
    name = "historie"

    def neuer_durchgang(self):
        pass

    def _datei(self, tabelle, zeit):
        return f"read_parquet('{BASIS}/{tabelle}/data-{zeit:%Y-%m}.parquet')"

    def finde(self, a):
        von, nach = bahnhoefe.evas(a.von), bahnhoefe.evas(a.nach)
        ende = a.ab_plan + timedelta(hours=SUCHSTUNDEN)
        # `time` ist die Ist-Zeit und nach ihr ist die Datei sortiert: grob eingrenzen, das spart Download.
        fenster = [a.ab_plan - timedelta(hours=1), ende + timedelta(hours=12)]
        ab = self._datei("monthly_processed_data", a.ab_plan)
        zeilen, fehler = [], None
        for monat in {(z.year, z.month): z for z in (a.ab_plan, ende)}.values():
            an = self._datei("monthly_processed_data", monat)
            try:
                zeilen += sql(
                    f"SELECT a.train_type, a.line_number, a.train_number, a.id, z.id, z.arrival_planned_time, "
                    "a.departure_planned_time, a.eva, z.eva "
                    f"FROM {ab} a JOIN {an} z ON {LAUF.format('a')} = {LAUF.format('z')} "
                    "WHERE list_contains(?, a.eva) AND list_contains(?, z.eva) "
                    "AND a.departure_planned_time BETWEEN ? AND ? "
                    "AND a.time BETWEEN ? AND ? AND z.time BETWEEN ? AND ? "
                    "AND z.arrival_planned_time BETWEEN ? AND ?",
                    [von, nach, a.ab_plan - NAEHE, a.ab_plan + NAEHE, *fenster, *fenster, a.ab_plan, ende], f"{monat:%m/%Y}")
            except BotFehler as e:
                fehler = e
        if fehler and not any(z[6] == a.ab_plan for z in zeilen):
            raise fehler
        funde = {z[4]: Fund(zugname(z[0], z[1], z[2]), z[0], z[6], z[5], z[7], z[8], z[3], z[4])
                 for z in zeilen if fahrt_von_halt(z[4])[1] > fahrt_von_halt(z[3])[1]}
        return waehle(list(funde.values()), a)

    def ist(self, a):
        """Nur echte Ist-Daten. Die aufbereitete Tabelle setzt fehlende Werte auf „pünktlich“,
        deshalb kommen die Werte aus der Tabelle mit den Änderungen. Deren Monatsdateien enthalten
        auch die Randtage, für Fahrten über den Monatswechsel reicht also eine."""
        zeilen = {z[0]: z for z in sql(
            "SELECT id, arg_max(departure_change_time, snapshot_timestamp), "
            "arg_max(arrival_change_time, snapshot_timestamp), "
            "arg_max(departure_change_status, snapshot_timestamp), "
            "arg_max(arrival_change_status, snapshot_timestamp), max(snapshot_timestamp) "
            f"FROM {self._datei('monthly_processed_data_change', a.ab_plan)} "
            "WHERE eva IN (?, ?) AND id IN (?, ?) AND snapshot_timestamp BETWEEN ? AND ? GROUP BY id",
            [a.von_eva, a.nach_eva, a.von_halt, a.nach_halt,
             a.ab_plan - timedelta(days=1), a.an_plan + timedelta(days=2)], f"{a.ab_plan:%m/%Y}")}
        ab, an = zeilen.get(a.von_halt), zeilen.get(a.nach_halt)
        if not ab and not an:
            return None
        m = Messung(max(z[5] for z in (ab, an) if z), ab and ab[1], an and an[2],
                    bool(ab and ab[3] == "c") or bool(an and an[4] == "c"), self.name)
        return m if m.ab_ist or m.an_ist or m.ausfall else None
