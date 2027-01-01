from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from bahnbot import bahnhoefe
from bahnbot.ablauf import Bot
from bahnbot.live import Live
from bahnbot.modelle import Abschnitt, EingabeFehler, BotFehler, Fund, Messung, minuten, waehle, zugname
from bahnbot.pruefung import ANSCHLUSS, AUSFALL, BERECHNET, KNAPP, LAEUFT, UNBEKANNT, pruefe
from bahnbot.rohdaten import Rohdaten
from bahnbot.speicher import Speicher
from bahnbot.tickets import TICKETS, letzter_tag, ticket, warnung_ab

DT = TICKETS["deutschlandticket"]
PREIS = Decimal("66.80")
TAG = date(2027, 1, 5)
SPAETER = datetime(2027, 1, 20, 12, 0)
ORTE = {"A": ["81", "82"], "A Süd": ["83"], "B": ["9"], "C": ["7"]}


@pytest.fixture(autouse=True)
def orte(monkeypatch):
    monkeypatch.setattr(bahnhoefe, "alle", lambda: ORTE)


def z(text, tag=5):
    return datetime(2027, 1, tag, int(text[:2]), int(text[3:]))


def zug(von, nach, ab, an, ab_ist=None, an_ist=None, ausfall=False, stand=SPAETER):
    return Abschnitt(von, nach, ab, zug="RE1 (1)", an_plan=an, ab_ist=ab_ist or ab, an_ist=an_ist,
                     ausfall=ausfall, stand=stand)


# --- Verspätung ---

@pytest.mark.parametrize("verspaetung", [0, 59, 60, 119, 120])
def test_verspaetung_am_ziel(verspaetung):
    an = z("08:00")
    e = pruefe([zug("A", "B", z("07:00"), an, an_ist=an + timedelta(minutes=verspaetung))], SPAETER)
    assert (e.art, e.minuten) == (BERECHNET, verspaetung)


def test_zu_frueh_ist_keine_verspaetung():
    assert pruefe([zug("A", "B", z("07:00"), z("08:00"), an_ist=z("07:58"))], SPAETER).minuten == 0


def test_ankunft_nach_mitternacht():
    e = pruefe([zug("A", "B", z("23:00"), z("23:50"), an_ist=z("00:55", 6))], SPAETER)
    assert e.minuten == 65


def test_zeitumstellung_zaehlt_echte_minuten():
    assert minuten(datetime(2027, 3, 28, 1, 50), datetime(2027, 3, 28, 3, 10)) == 20


def test_zugausfall_fragt_nach():
    e = pruefe([zug("A", "B", z("07:00"), z("08:00"), ausfall=True)], SPAETER)
    assert e.art == AUSFALL and e.minuten is None and e.frage_noetig


@pytest.mark.parametrize("an_ist, art", [("08:11", ANSCHLUSS), ("08:07", KNAPP), ("08:02", BERECHNET)])
def test_anschluss(an_ist, art):
    e = pruefe([zug("A", "B", z("07:00"), z("08:00"), an_ist=z(an_ist)),
                zug("B", "C", z("08:10"), z("09:00"), an_ist=z("09:00"))], SPAETER)
    assert e.art == art


def test_anschluss_wartet():
    e = pruefe([zug("A", "B", z("07:00"), z("08:00"), an_ist=z("08:20")),
                zug("B", "C", z("08:10"), z("09:00"), ab_ist=z("08:30"), an_ist=z("09:25"))], SPAETER)
    assert (e.art, e.minuten) == (BERECHNET, 25)


def test_fehlende_daten_sind_unbekannt():
    ohne_ist = zug("A", "B", z("07:00"), z("08:00"))
    ohne_plan = Abschnitt("A", "B", z("07:00"))
    for a in (ohne_ist, ohne_plan):
        e = pruefe([a], SPAETER)
        assert e.art == UNBEKANNT and e.minuten is None
    assert pruefe([ohne_ist], z("07:30")).art == LAEUFT


def test_alte_prognose_ist_kein_ergebnis():
    a = zug("A", "B", z("07:00"), z("08:00"), an_ist=z("09:10"), stand=z("07:30"))
    assert pruefe([a], SPAETER).art == UNBEKANNT


# --- Anspruch Deutschlandticket ---

@pytest.mark.parametrize("fahrten, betrag, eventuell, auszahlbar", [
    ([59], "0", "0", False),
    ([60], "1.50", "1.50", False),
    ([119], "1.50", "1.50", False),
    ([120], "1.50", "1.50", False),             # ein Fall bleibt ein Fall
    ([60, 60], "3.00", "3.00", False),          # unter 4 €
    ([60, 60, 60], "4.50", "4.50", True),
    ([19, 19, 19, 19], "0", "0", False),        # unter 20 Minuten zählt nicht
    ([20, 20, 20], "1.50", "1.50", False),
    ([59, 59, 59], "3.00", "3.00", False),      # 177 Minuten sind zwei volle Stunden
    ([90, 30], "1.50", "3.00", False),          # gemischt: strittig
    ([90, 90, 30], "3.00", "4.50", False),
    ([60] * 20, "16.70", "16.70", True),        # 25 % von 66,80 €
])
def test_deutschlandticket(fahrten, betrag, eventuell, auszahlbar):
    b = DT.bewerte(fahrten, PREIS)
    assert (b.betrag, b.betrag_eventuell, b.auszahlbar) == (Decimal(betrag), Decimal(eventuell), auszahlbar)


def test_preise_und_fristen():
    assert DT.preis(date(2026, 12, 31)) == Decimal("63.00")
    assert DT.preis(date(2027, 1, 1)) == Decimal("66.80")
    with pytest.raises(BotFehler):
        DT.preis(date(2025, 12, 31))
    assert warnung_ab(date(2026, 11, 30)) == date(2027, 2, 28)
    assert letzter_tag(date(2026, 11, 30)) == date(2027, 11, 30)
    with pytest.raises(BotFehler):
        ticket("gibtsnicht")


# --- Ganzer Ablauf mit nachgestellter Quelle ---

class Quelle:
    def __init__(self, verspaetung=60, ausfall=False, stumm=False, lauf=None):
        self.verspaetung, self.ausfall, self.stumm, self.lauf = verspaetung, ausfall, stumm, lauf

    def neuer_durchgang(self):
        pass

    def finde(self, a):
        lauf = self.lauf or f"{a.von}-{a.ab_plan:%y%m%d%H%M}"
        return Fund("RE1 (1)", "RE", a.ab_plan, a.ab_plan + timedelta(hours=1), "1", "2", lauf + "-1", lauf + "-5")

    def ist(self, a):
        if self.stumm:
            return None
        return Messung(SPAETER, a.ab_plan, a.an_plan + timedelta(minutes=self.verspaetung), self.ausfall, "test")


def bot(quelle=None, uhr=SPAETER, **werte):
    einstellungen = {"TICKETART": "deutschlandticket", "TICKETPREIS": None, "KNAPPER_UMSTIEG": 5, **werte}
    return Bot(Speicher(":memory:"), einstellungen, None, quelle or Quelle(), None, lambda: uhr)


STRECKE = {"von": "A", "ab": "07:00", "nach": "B"}


def test_ablauf_bis_zum_anspruch():
    b = bot()
    for tag in (4, 5, 6):
        nr, hinweise = b.trage_ein(date(2027, 1, tag), STRECKE)
        assert not hinweise and b.pruefe(nr).minuten == 60
    monat, = b.ansprueche()
    assert monat.bewertung.betrag == 0 and len(monat.unbestaetigt) == 3    # erst nach Bestätigung
    for nr in (1, 2, 3):
        b.bestaetige(nr)
    monat, = b.ansprueche()
    assert monat.bewertung.betrag == Decimal("4.50") and monat.bewertung.auszahlbar
    assert monat.einreichbar_ab == date(2027, 2, 1) and monat.frist == date(2028, 1, 4)


def test_ueber_monatsgrenze_wird_nicht_gesammelt():
    b = bot(uhr=datetime(2027, 2, 20, 12, 0))
    for tag in (date(2027, 1, 30), date(2027, 1, 31), date(2027, 2, 1)):
        b.bestaetige(b.trage_ein(tag, STRECKE)[0], time(9, 0))
    assert [m.bewertung.betrag for m in b.ansprueche()] == [Decimal("3.00"), Decimal("1.50")]


def test_doppelte_fahrt_wird_verhindert():
    b = bot(Quelle(lauf="gleicher-2701050700"))
    b.trage_ein(TAG, STRECKE)
    with pytest.raises(BotFehler, match="schon als Nr. 1"):
        b.trage_ein(TAG, {**STRECKE, "von": "a"})
    _, hinweise = b.trage_ein(TAG, {**STRECKE, "von": "A Süd", "ab": "07:04"})   # späterer Halt desselben Zuges
    assert "schon in Fahrt Nr. 1" in hinweise[0]


def test_falscher_bahnhof_wird_nicht_gespeichert():
    b = bot()
    with pytest.raises(EingabeFehler):
        b.trage_ein(TAG, {**STRECKE, "von": "Falsch"})
    assert b.speicher.fahrten() == []


def test_ausfall_braucht_eigene_ankunft():
    b = bot(Quelle(ausfall=True))
    nr, _ = b.trage_ein(TAG, STRECKE)
    with pytest.raises(BotFehler, match="Zugausfall"):
        b.bestaetige(nr)
    assert b.bestaetige(nr, time(9, 30)).minuten == 90


def test_ohne_daten_mit_eigenen_zeiten():
    b = bot(Quelle(stumm=True))
    b.rohdaten.finde = lambda a: (_ for _ in ()).throw(BotFehler("keine Daten"))
    nr, hinweise = b.trage_ein(TAG, {**STRECKE, "ab": "23:00"})
    assert hinweise and b.pruefe(nr).art == UNBEKANNT
    with pytest.raises(BotFehler, match="geplante Ankunft"):
        b.bestaetige(nr, time(1, 0))
    assert b.bestaetige(nr, time(1, 0), geplant=time(23, 50)).minuten == 70


def test_nicht_gefahren_zaehlt_nicht():
    b = bot()
    nr, _ = b.trage_ein(TAG, STRECKE)
    b.bestaetige(nr, gefahren=False)
    monat, = b.ansprueche()
    assert not monat.gezaehlt and not monat.unbestaetigt


def test_umstieg_nach_mitternacht():
    b = bot()
    nr, _ = b.trage_ein(TAG, {"von": "A", "ab": "23:00", "nach": "C", "umstiege": [["B", "00:10"]]})
    assert b.speicher.fahrt(nr).abschnitte[1].ab_plan == z("00:10", 6)


def test_abfrage_am_reisetag():
    b = bot(uhr=z("06:30"))
    b.live, b.rohdaten = Quelle(stumm=True), None
    b.trage_ein(TAG, STRECKE)
    b.trage_ein(date(2027, 1, 9), STRECKE)
    assert [f.datum for f, *_ in b.abfragen()] == [TAG]
    b.live, b.uhr = Quelle(25), lambda: z("08:40")
    b.live.ist = lambda a: Messung(z("08:40"), a.ab_plan, a.an_plan + timedelta(minutes=25), False, "live")
    (_, ergebnis, _), = b.abfragen()
    assert ergebnis.minuten == 25
    assert b.abfragen() == []        # fertig, wird nicht mehr abgefragt


def test_spaetere_leere_antwort_loescht_nichts():
    b = bot()
    nr, _ = b.trage_ein(TAG, STRECKE)
    a = b.speicher.fahrt(nr).abschnitte[0]
    b.speicher.speichere_messung(a.id, Messung(SPAETER + timedelta(hours=1), None, None, False, "test"))
    assert b.pruefe(nr).minuten == 60


def test_eigener_preis_deckelt():
    b = bot(TICKETPREIS="20")
    b.bestaetige(b.trage_ein(TAG, STRECKE)[0])
    assert b.ansprueche()[0].bewertung.hoechstbetrag == Decimal("5.00")


# --- Live-API mit nachgestellten Antworten ---

ANTWORTEN = {
    "/plan/81/270105/07": "<timetable/>",
    "/plan/82/270105/07": '''<timetable>
        <s id="-77-2701050650-3"><tl c="RE" n="10"/><dp pt="2701050700" l="1" ppth="X|B"/></s>
        <s id="-78-2701050650-3"><tl c="S" n="20"/><dp pt="2701050700" l="2" ppth="Y"/></s>
        <s id="-79-2701050650-3"><tl c="RE" n="30"/><dp pt="2701050730" l="1" ppth="B"/></s></timetable>''',
    "/plan/9/270105/07": '''<timetable>
        <s id="-77-2701050650-1"><tl c="RE" n="10"/><ar pt="2701050655"/></s>
        <s id="-79-2701050650-6"><tl c="RE" n="30"/><ar pt="2701050759"/></s></timetable>''',
    "/plan/9/270105/08": '''<timetable>
        <s id="-77-2701050650-9"><tl c="RE" n="10"/><ar pt="2701050810"/></s></timetable>''',
    "/fchg/82": '<timetable><s id="-77-2701050650-3"><dp ct="2701050705"/></s></timetable>',
    "/fchg/9": '<timetable><s id="-77-2701050650-9"><ar ct="2701050915"><m c="8"/></ar></s></timetable>',
}


def live(**anders):
    return Live("id", "key", lambda pfad: {**ANTWORTEN, **anders}.get(pfad))


def mit_plan(quelle):
    a = Abschnitt("A", "B", z("07:00"))
    for feld, wert in vars(quelle.finde(a)).items():
        setattr(a, feld, wert)
    return a


def test_live_findet_zug_und_ist_zeiten():
    quelle = live()
    a = mit_plan(quelle)
    assert (a.zug, a.an_plan, a.von_eva, a.nach_halt) == ("RE1 (10)", z("08:10"), "82", "-77-2701050650-9")
    m = quelle.ist(a)
    assert (m.ab_ist, m.an_ist, m.ausfall, m.codes) == (z("07:05"), z("09:15"), False, "8")


def test_live_ausfall_und_fehlende_daten():
    weg = {"/fchg/82": '<timetable><s id="-77-2701050650-3"><dp cs="c"/></s></timetable>', "/fchg/9": "<timetable/>"}
    assert live(**weg).ist(mit_plan(live())).ausfall
    assert live(**{"/fchg/82": "<timetable/>", "/fchg/9": "<timetable/>"}).ist(mit_plan(live())) is None


def test_live_schlaegt_andere_abfahrt_vor():
    with pytest.raises(BotFehler, match=r"07:00 RE1 \(10\), 07:30|07:30 RE1 \(30\)"):
        live().finde(Abschnitt("A", "B", z("07:03")))


def test_falsche_abfahrt_wird_nicht_gespeichert():
    b = bot(live(), uhr=datetime(2027, 1, 6, 12, 0))
    with pytest.raises(EingabeFehler, match="07:30"):
        b.trage_ein(TAG, {**STRECKE, "ab": "07:03"})
    assert b.speicher.fahrten() == []


@pytest.mark.parametrize("gattung, linie, name", [
    ("RE", "9", "RE9 (1)"), ("RB", "RB25", "RB25 (1)"), ("NX", "RE5", "RE5 (1)"), ("ICE", None, "ICE 1")])
def test_zugname(gattung, linie, name):
    assert zugname(gattung, linie, "1") == name


def test_bahnhofsnamen(monkeypatch):
    monkeypatch.undo()
    assert bahnhoefe.finde(" köln  hbf ") == "Köln Hbf"
    assert bahnhoefe.finde("Gummersb") == "Gummersbach"
    for eingabe, tipp in (("Köln", "Köln Hbf"), ("Kölnn Hbf", "Köln Hbf"), ("", "kenne ich nicht")):
        with pytest.raises(EingabeFehler, match=tipp):
            bahnhoefe.finde(eingabe)


# --- Rohdaten ohne Zugang ---

def rohdaten(staende):
    """staende: {Abrufzeit: XML für das Ziel}"""
    r = Rohdaten()
    r._dateien = lambda tag: [(set(range(24)), "datei")] if tag == TAG else []

    def antworten(pfade, dateien, _):
        plan = [(p, z("05:00"), x) for p, x in ANTWORTEN.items() if p in pfade and "/plan/" in p]
        return plan + [("/fchg/9", zeit, x) for zeit, x in staende.items() if "/fchg/9" in pfade and dateien]
    r._antworten = antworten
    return r


def ar(ct):
    return f'<timetable><s id="-77-2701050650-9"><ar ct="{ct}"/></s></timetable>'


def test_rohdaten_neuester_stand_zaehlt():
    r = rohdaten({z("07:30"): ar("2701050840"), z("13:30"): ar("2701050915"), z("19:30"): "<timetable/>"})
    a = mit_plan(r)
    assert a.zug == "RE1 (10)"
    m = r.ist(a)
    assert (m.an_ist, m.stand) == (z("09:15"), z("13:30"))     # der leere Stand danach ändert nichts


def test_rohdaten_nur_prognose_bleibt_unbekannt():
    b = bot(rohdaten({z("07:30"): ar("2701050840")}))
    nr, _ = b.trage_ein(TAG, {"von": "A", "ab": "07:00", "nach": "B"})
    assert b.pruefe(nr).art == UNBEKANNT


def test_rohdaten_luecke():
    with pytest.raises(BotFehler, match="fehlen die Daten"):
        rohdaten({}).finde(Abschnitt("A", "B", z("07:00", 6)))


@pytest.mark.parametrize("gattungen, nur_nah, ergebnis", [
    (("ICE", "S"), True, "S"), (("ICE", "S"), False, None), (("IC",), True, "IC"), (("S", "RE"), True, None)])
def test_fernverkehr_wird_beim_deutschlandticket_uebergangen(gattungen, nur_nah, ergebnis):
    a = Abschnitt("A", "B", z("07:00"), nur_nahverkehr=nur_nah)
    funde = [Fund(f"{g} {i}", g, z("07:00"), z(f"08:0{i}"), "1", "2", f"x-{i}-1", f"x-{i}-2")
             for i, g in enumerate(gattungen)]
    if ergebnis:
        assert waehle(funde, a).gattung == ergebnis
    else:
        with pytest.raises(EingabeFehler, match="Mehrere Züge"):
            waehle(funde, a)
