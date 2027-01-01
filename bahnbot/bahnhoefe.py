"""Bahnhofsnamen und ihre Nummern (EVA). Aktualisieren: python -m bahnbot.bahnhoefe 2026-11"""
import csv
import difflib
import sys
from functools import cache
from pathlib import Path

from .modelle import EingabeFehler

DATEI = Path(__file__).with_name("bahnhoefe.csv")


@cache
def alle():
    """{Name: [Nummern]}. Große Bahnhöfe haben teils mehrere, z. B. für einen Tiefbahnhof."""
    liste = {}
    with DATEI.open(encoding="utf-8", newline="") as f:
        for name, eva in csv.reader(f):
            liste.setdefault(name, []).append(eva)
    return liste


def finde(eingabe):
    """Genauer Name zur Eingabe. Nicht eindeutig oder unbekannt: nachfragen statt raten."""
    suche = " ".join(eingabe.split()).casefold()
    treffer = [n for n in alle() if n.casefold() == suche]
    if len(treffer) != 1:
        treffer = treffer or [n for n in alle() if suche and suche in n.casefold()]
    if len(treffer) == 1:
        return treffer[0]
    if treffer:
        treffer.sort(key=lambda n: (not n.casefold().startswith(suche), " hbf" not in n.casefold(), n))
        raise EingabeFehler(f"Bahnhof „{eingabe}“ ist nicht eindeutig. Gemeint? {', '.join(treffer[:8])}")
    klein = {n.casefold(): n for n in alle()}
    nah = [klein[n] for n in difflib.get_close_matches(suche, klein, 5, 0.7)]
    raise EingabeFehler(f"Bahnhof „{eingabe}“ kenne ich nicht." + (f" Gemeint? {', '.join(nah)}" if nah else ""))


def evas(name):
    return alle()[name]


def aktualisiere(monat):
    from .datensatz import BASIS, sql
    zeilen = sql(f"SELECT DISTINCT station_name, eva FROM read_parquet('{BASIS}/monthly_processed_data/"
                 f"data-{monat}.parquet') WHERE station_name IS NOT NULL ORDER BY 1, 2", [], monat)
    with DATEI.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(zeilen)
    return len(zeilen)


if __name__ == "__main__":
    print(aktualisiere(sys.argv[1]), "Einträge gespeichert")
