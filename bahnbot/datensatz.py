"""Zugriff auf den öffentlichen Datensatz piebro/deutsche-bahn-data. Kein Zugang nötig."""
import json
import urllib.error
import urllib.request

from .modelle import BotFehler

BASIS = "https://huggingface.co/datasets/piebro/deutsche-bahn-data/resolve/main"
VERZEICHNIS = "https://huggingface.co/api/datasets/piebro/deutsche-bahn-data/tree/main"

_verbindung = None


def sql(anweisung, werte, zeitraum):
    """zeitraum: nur für die Fehlermeldung, z. B. „12/2026“."""
    global _verbindung
    import duckdb  # erst hier, damit der Rest ohne DuckDB läuft
    try:
        _verbindung = _verbindung or duckdb.connect()
        return _verbindung.execute(anweisung, werte).fetchall()
    except duckdb.HTTPException as e:
        if "404" in str(e):
            raise BotFehler(f"Der Datensatz für {zeitraum} ist noch nicht veröffentlicht.") from None
        raise BotFehler("Der Datensatz ist gerade nicht erreichbar.") from None
    except duckdb.Error as e:
        raise BotFehler(f"Abfrage des Datensatzes fehlgeschlagen ({type(e).__name__}).") from None


def dateien(ordner):
    """Dateipfade eines Ordners. Leer, wenn es ihn nicht gibt."""
    try:
        with urllib.request.urlopen(f"{VERZEICHNIS}/{ordner}", timeout=30) as antwort:
            return [e["path"] for e in json.load(antwort) if e["type"] == "file"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []
        raise BotFehler(f"Der Datensatz antwortet mit Fehler {e.code}.") from None
    except (OSError, ValueError):
        raise BotFehler("Der Datensatz ist gerade nicht erreichbar.") from None
