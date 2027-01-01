"""Bereitet Tage für die Webseite auf.

    python -m bahnbot.tagesdaten 2026-12-28 2026-12-29     bestimmte Tage
    python -m bahnbot.tagesdaten --letzte 7                 fehlende und unfertige der letzten 7 Tage

Der tägliche Job in .github/workflows/webseite.yml nutzt zusätzlich --hoechstens und --aufraeumen.

Ergebnis: web/daten/<Tag>/<Teil>.gz, aufgeteilt nach Bahnhofsnummer modulo TEILE. Der Browser lädt so
nur die Teile von Start und Ziel. Ein Tag umfasst alle Züge, die an ihm starten, auch über Mitternacht.

Zeilen in einem Teil:
    L<Gattung>|<Linie>|<Betreiberkürzel>      Linienverzeichnis, Nummer = Reihenfolge
    #<Bahnhofsnummer>                         ab hier Halte dieses Bahnhofs
    Zug,Linie,Zugnummer,Haltnummer,ab,ab+,an,an+,Zeichen
Zeiten sind Minuten ab 0 Uhr des Tages, „+“ ist die Abweichung, leer heißt unbekannt.
Zeichen: a = Abfahrt fällt aus, n = Ankunft fällt aus, v = letzter Stand liegt vor der Ist-Zeit.
"""
import argparse
import gzip
import json
import shutil
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from itertools import batched
from multiprocessing import Pool

from . import bahnhoefe, datensatz
from .einstellungen import WURZEL
from .modelle import FERNVERKEHR, BotFehler, jetzt
from .rohdaten import API, Rohdaten

ZIEL = WURZEL / "web" / "daten"
TEILE = 64
PAKET = 150
PROZESSE = 4
NACHBESSERN = 3      # Tage, danach ändert sich am Stand nichts mehr


def _minute(text, tag0):
    return int((datetime.strptime(text, "%y%m%d%H%M") - tag0).total_seconds() // 60) if text else None


def _lies(auftrag):
    """Ein Paket XML-Antworten auf das Nötige eindampfen (läuft in eigenen Prozessen)."""
    tag0, art, zeilen = auftrag
    kennung, ergebnis = f"-{tag0:%y%m%d}", []
    for eva, zeit, xml in zeilen:
        stand = int((zeit - tag0).total_seconds() // 60)
        try:
            wurzel = ET.fromstring(xml)
        except ET.ParseError:
            continue        # eine kaputte Antwort: Die betroffenen Halte bleiben „unbekannt“
        for s in wurzel.iter("s"):
            halt = s.get("id", "")
            lauf = halt.rpartition("-")[0]
            if lauf[-11:-4] != kennung:
                continue
            ab, an = s.find("dp"), s.find("ar")
            if art == "plan":
                tl = s.find("tl")
                if tl is None or tl.get("c") in FERNVERKEHR:
                    continue
                e = ab if ab is not None else an
                ergebnis.append((halt, eva, tl.get("c", ""), (e.get("l") if e is not None else "") or "",
                                 tl.get("o", ""), tl.get("n", ""),
                                 _minute(ab.get("pt"), tag0) if ab is not None else None,
                                 _minute(an.get("pt"), tag0) if an is not None else None))
            else:
                teile = [(_minute(x.get("ct"), tag0), x.get("cs")) if x is not None else None for x in (ab, an)]
                if any(teile):
                    ergebnis.append((halt, stand, *teile))
    return art, ergebnis


def _pakete(tag0, dateien):
    import duckdb
    db = duckdb.connect()
    for art in ("plan", "fchg"):
        for pfad in dateien[art]:
            cursor = db.execute(
                f"SELECT split_part(substr(url, {len(API) + 2}), '/', 2), timestamp, response_data "
                f"FROM read_parquet('{datensatz.BASIS}/{pfad}') "
                "WHERE starts_with(url, ?) AND status_code = '200' AND response_data IS NOT NULL", [f"{API}/{art}/"])
            while zeilen := cursor.fetchmany(PAKET):
                yield tag0, art, zeilen


def _ausgewertet(tag0, dateien):
    """Stapelweise, sonst läge der ganze Tag gleichzeitig im Arbeitsspeicher."""
    import duckdb
    try:
        with Pool(PROZESSE) as pool:
            for stapel in batched(_pakete(tag0, dateien), PROZESSE * 4):
                yield from pool.imap_unordered(_lies, stapel)
    except duckdb.Error as e:
        raise BotFehler(f"Der Datensatz ist nicht lesbar ({type(e).__name__}).") from None


def lade(tag):
    """{Halt-ID: [Plan…]}, {Halt-ID: Ist-Werte} und die Stunden ohne Fahrplandaten"""
    tag0, roh = datetime.combine(tag, datetime.min.time()), Rohdaten()
    heute, morgen = roh._dateien(tag), roh._dateien(tag + timedelta(days=1))
    if not heute:
        raise BotFehler(f"Für den {tag:%d.%m.%Y} gibt es keine Rohdaten.")
    dateien = {"plan": [p for _, p in heute] + [p for h, p in morgen if min(h) <= 5],
               "fchg": [p for _, p in heute] + [p for h, p in morgen if min(h) <= 12]}
    plan, ist = {}, {}
    for art, ergebnis in _ausgewertet(tag0, dateien):
        for z in ergebnis:
            if art == "plan":
                plan[z[0]] = z[1:]
                continue
            halt, stand, ab, an = z
            werte = ist.setdefault(halt, {})
            for name, teil in (("ab", ab), ("an", an)):
                if teil:        # der jeweils neueste bekannte Wert zählt, die Pakete kommen ungeordnet
                    for feld, wert in zip((name, name + "x"), teil):
                        if wert is not None and stand >= werte.get(feld, (-1e9,))[0]:
                            werte[feld] = (stand, wert)
            werte["stand"] = max(stand, werte.get("stand", -10**9))
    if not plan or not ist:
        raise BotFehler("Die Rohdaten sind unvollständig.")
    return plan, ist, sorted(set(range(24)).difference(*(h for h, _ in heute)))


def baue(plan, ist):
    """{Teil: Text}"""
    laeufe = {lauf: i for i, lauf in enumerate(sorted({h.rpartition("-")[0] for h in plan}))}
    teile = {}
    for halt, (eva, gattung, linie, betreiber, nummer, ab, an) in plan.items():
        lauf, _, nr = halt.rpartition("-")
        w = ist.get(halt, {})
        ab_ist, an_ist = (w.get(f, (0, None))[1] for f in ("ab", "an"))
        zeichen = ("a" if w.get("abx", (0, ""))[1] == "c" else "") + ("n" if w.get("anx", (0, ""))[1] == "c" else "")
        letzte = an_ist if an_ist is not None else ab_ist
        if letzte is not None and w["stand"] < letzte:
            zeichen += "v"
        plus = ["" if p is None or i is None else i - p for p, i in ((ab, ab_ist), (an, an_ist))]
        teile.setdefault(int(eva) % TEILE, {}).setdefault(int(eva), []).append(
            (ab if ab is not None else an, laeufe[lauf], (gattung, linie, betreiber), nummer, int(nr),
             "" if ab is None else ab, plus[0], "" if an is None else an, plus[1], zeichen))
    texte = {}
    for teil, orte in teile.items():
        linien = {l: i for i, l in enumerate(sorted({z[2] for halte in orte.values() for z in halte}))}
        zeilen = ["L" + "|".join(l) for l in linien]
        for eva, halte in sorted(orte.items()):
            zeilen.append(f"#{eva}")
            zeilen += [",".join(map(str, (z[1], linien[z[2]], *z[3:]))).rstrip(",")
                       for z in sorted(halte, key=lambda z: (z[0] or 0, z[1]))]
        texte[teil] = "\n".join(zeilen)
    return texte


def lies_verzeichnis():
    verzeichnis = ZIEL / "index.json"
    return json.loads(verzeichnis.read_text()) if verzeichnis.exists() else {"teile": TEILE, "tage": {}}


def unfertige(anzahl, heute):
    """Neueste zuerst: fehlende Tage und solche, deren Stand vor den letzten Ankünften am Morgen danach liegt."""
    vorhanden = lies_verzeichnis()["tage"]
    tage = [heute - timedelta(days=n) for n in range(1, anzahl + 1)]
    return [t for t in tage if f"{t}" not in vorhanden or
            (heute - t).days <= NACHBESSERN and vorhanden[f"{t}"]["stand"] < f"{t + timedelta(days=1)}T06:00"]


def schreibe(tag, texte, stand, fehlt):
    ordner = ZIEL / f"{tag}"
    if ordner.exists():
        shutil.rmtree(ordner)
    ordner.mkdir(parents=True)
    for teil in range(TEILE):
        (ordner / f"{teil}.gz").write_bytes(gzip.compress(texte.get(teil, "").encode(), 9, mtime=0))
    inhalt = lies_verzeichnis()
    inhalt["tage"][f"{tag}"] = {"stand": f"{stand:%Y-%m-%dT%H:%M}", "fehlt": fehlt}
    inhalt["tage"] = dict(sorted(inhalt["tage"].items()))
    (ZIEL / "index.json").write_text(json.dumps(inhalt))
    return sum(f.stat().st_size for f in ordner.iterdir())


def schreibe_bahnhoefe():
    (ZIEL / "bahnhoefe.json").write_text(
        json.dumps({n: [int(e) for e in evas] for n, evas in bahnhoefe.alle().items()},
                   ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def raeume_auf(behalten, heute):
    """Löscht Tagesordner, die älter als das Fenster sind. Andere Dateien bleiben unberührt."""
    inhalt, grenze = lies_verzeichnis(), f"{heute - timedelta(days=behalten)}"
    for text in [t for t in inhalt["tage"] if t < grenze]:
        shutil.rmtree(ZIEL / f"{date.fromisoformat(text)}", ignore_errors=True)
        del inhalt["tage"][text]
        print(f"{text}: älter als {behalten} Tage, gelöscht")
    (ZIEL / "index.json").write_text(json.dumps(inhalt))


def main(tage):
    """Ein fehlerhafter Tag hält die übrigen nicht auf. Gibt die Zahl der Fehlschläge zurück."""
    ZIEL.mkdir(parents=True, exist_ok=True)
    schreibe_bahnhoefe()
    fehler = 0
    for tag in tage:
        try:
            plan, ist, fehlt = lade(tag)
        except BotFehler as e:
            print(f"{tag}: {e}", file=sys.stderr, flush=True)
            fehler += 1
            continue
        stand = datetime.combine(tag, datetime.min.time()) + timedelta(minutes=max(w["stand"] for w in ist.values()))
        groesse = schreibe(tag, baue(plan, ist), stand, fehlt)
        print(f"{tag}: {len(plan)} Halte, {groesse / 1e6:.1f} MB, Stand {stand:%d.%m. %H:%M}"
              + (f", ohne Daten für die Stunden {fehlt}" if fehlt else ""), flush=True)
    return fehler


def aufruf(argv=None, heute=None):
    p = argparse.ArgumentParser(prog="bahnbot.tagesdaten", description="Bereitet Zugdaten für die Webseite auf.")
    p.add_argument("tage", nargs="*", type=date.fromisoformat, metavar="JJJJ-MM-TT")
    p.add_argument("--letzte", type=int, metavar="N", help="fehlende und unfertige der letzten N Tage")
    p.add_argument("--hoechstens", type=int, metavar="M", help="bei --letzte nur die M neuesten davon")
    p.add_argument("--aufraeumen", action="store_true", help="bei --letzte ältere Tage löschen")
    a = p.parse_args(argv)
    if bool(a.tage) == bool(a.letzte) or (not a.letzte and (a.hoechstens or a.aufraeumen)):
        p.error("Bitte entweder Tage oder --letzte N angeben.")
    heute = heute or jetzt().date()
    fehler = main(a.tage or unfertige(a.letzte, heute)[:a.hoechstens])
    if a.aufraeumen:
        raeume_auf(a.letzte, heute)
    # Alte Daten sind besser als keine: Nur ganz ohne fertigen Tag gilt der Lauf als gescheitert.
    return 1 if fehler and not lies_verzeichnis()["tage"] else 0


if __name__ == "__main__":
    sys.exit(aufruf())
