"""Gemeinsame Fälle mit der Webseite, damit beide dasselbe rechnen."""
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from bahnbot.modelle import Abschnitt, minuten
from bahnbot.pruefung import ANSCHLUSS, AUSFALL, BERECHNET, KNAPP, UNBEKANNT, pruefe
from bahnbot.tickets import TICKETS, letzter_tag, warnung_ab

FAELLE = json.loads((Path(__file__).parent / "faelle.json").read_text())
ARTEN = {"berechnet": BERECHNET, "ausfall": AUSFALL, "anschluss": ANSCHLUSS, "knapp": KNAPP, "unbekannt": UNBEKANNT}


@pytest.mark.parametrize("f", FAELLE["bewerten"], ids=lambda f: str(f["minuten"])[:20])
def test_bewerten(f):
    b = TICKETS["deutschlandticket"].bewerte(f["minuten"], Decimal("66.80"))
    assert (b.betrag * 100, b.betrag_eventuell * 100, b.auszahlbar) == (f["betrag"], f["eventuell"], f["auszahlbar"])


@pytest.mark.parametrize("f", FAELLE["fristen"], ids=lambda f: f["tag"])
def test_fristen(f):
    tag = date.fromisoformat(f["tag"])
    assert (str(warnung_ab(tag)), str(letzter_tag(tag))) == (f["warnung"], f["letzter"])


@pytest.mark.parametrize("f", FAELLE["minuten"], ids=lambda f: f["von"])
def test_minuten(f):
    assert minuten(datetime.fromisoformat(f["von"]), datetime.fromisoformat(f["bis"])) == f["ergebnis"]


@pytest.mark.parametrize("f", FAELLE["pruefen"], ids=lambda f: f["name"])
def test_pruefen(f):
    def zeit(text):
        return datetime.fromisoformat(f"2027-01-05T{text}") if text else None
    zuege = [Abschnitt("A", "B", zeit(ab), an_plan=zeit(an), ab_ist=zeit(ab_ist), an_ist=zeit(an_ist),
                       ausfall="ausfall" in rest, stand=zeit("07:05") if "vorlaeufig" in rest else zeit("20:00"))
             for ab, an, ab_ist, an_ist, *rest in f["zuege"]]
    e = pruefe(zuege, zeit("21:00"))
    assert (e.art, e.minuten) == (ARTEN[f["art"]], f.get("ergebnis"))
