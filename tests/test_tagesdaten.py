from datetime import date, datetime

import pytest

from bahnbot import tagesdaten as t
from bahnbot.modelle import BotFehler

HEUTE = date(2027, 1, 10)
PLAN = {"1-2701050001-1": ("08000001", "RE", "1", "800337", "10", 420, None)}
IST = {"1-2701050001-1": {"stand": 2000, "ab": (2000, 425)}}


@pytest.fixture(autouse=True)
def ziel(tmp_path, monkeypatch):
    monkeypatch.setattr(t, "ZIEL", tmp_path / "daten")
    monkeypatch.setattr(t, "lade", lambda tag: (PLAN, IST, []))
    return tmp_path / "daten"


def lege_an(*tage, stand="23:59"):
    for tag in tage:
        t.schreibe(date.fromisoformat(tag), {}, datetime.fromisoformat(f"{tag}T{stand}"), [])


def test_neueste_fehlende_tage_zuerst(ziel):
    assert t.aufruf(["--letzte", "5", "--hoechstens", "2"], HEUTE) == 0
    assert list(t.lies_verzeichnis()["tage"]) == ["2027-01-08", "2027-01-09"]
    assert (ziel / "2027-01-09" / "63.gz").exists() and (ziel / "bahnhoefe.json").exists()


def test_unfertige_tage_werden_nur_kurz_nachgebessert():
    lege_an("2027-01-09", "2027-01-08", "2027-01-07", "2027-01-06", "2027-01-05")     # alle mit zu altem Stand
    assert t.unfertige(5, HEUTE) == [date(2027, 1, 9), date(2027, 1, 8), date(2027, 1, 7)]


def test_aufraeumen_loescht_nur_alte_tage(ziel):
    lege_an("2026-12-01", "2027-01-05")
    (ziel / "notiz.txt").write_text("bleibt")
    assert t.aufruf(["--letzte", "5", "--aufraeumen"], HEUTE) == 0
    assert not (ziel / "2026-12-01").exists() and (ziel / "2027-01-05").exists() and (ziel / "notiz.txt").exists()
    assert "2026-12-01" not in t.lies_verzeichnis()["tage"]


def test_ein_kaputter_tag_haelt_die_anderen_nicht_auf(monkeypatch):
    def lade(tag):
        if tag.day == 9:
            raise BotFehler("kaputt")
        return PLAN, IST, []
    monkeypatch.setattr(t, "lade", lade)
    assert t.aufruf(["--letzte", "2"], HEUTE) == 0
    assert list(t.lies_verzeichnis()["tage"]) == ["2027-01-08"]


def test_ganz_ohne_daten_scheitert_der_lauf(monkeypatch):
    monkeypatch.setattr(t, "lade", lambda tag: (_ for _ in ()).throw(BotFehler("nichts")))
    assert t.aufruf(["--letzte", "2"], HEUTE) == 1


@pytest.mark.parametrize("argumente", [[], ["2027-01-01", "--letzte", "3"], ["--aufraeumen"]])
def test_falscher_aufruf(argumente):
    with pytest.raises(SystemExit):
        t.aufruf(argumente, HEUTE)


def test_kaputte_antwort_wird_uebersprungen():
    gut = '<timetable><s id="5-2701050700-1"><tl c="RE" n="7" o="80"/><dp pt="2701050700" l="1"/></s></timetable>'
    zeilen = [("08000001", datetime(2027, 1, 5, 5), "<timetable><s"), ("08000001", datetime(2027, 1, 5, 5), gut)]
    _, ergebnis = t._lies((datetime(2027, 1, 5), "plan", zeilen))
    assert ergebnis == [("5-2701050700-1", "08000001", "RE", "1", "80", "7", 420, None)]
