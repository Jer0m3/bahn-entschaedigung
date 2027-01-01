"""Lädt config.py. Werte werden nie ausgegeben oder geloggt."""
import importlib.util
import os
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def _lade(pfad):
    spec = importlib.util.spec_from_file_location("bahnbot_config", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return {k: v for k, v in vars(modul).items() if k.isupper()}


def lade():
    """Vorgaben aus der Vorlage, überschrieben durch die eigene config.py."""
    werte = _lade(WURZEL / "config.example.py")
    eigene = Path(os.environ.get("BAHNBOT_CONFIG", WURZEL / "config.py"))
    if eigene.exists():
        werte.update(_lade(eigene))
    werte["DATENBANK"] = WURZEL / werte["DATENBANK"]
    return werte
