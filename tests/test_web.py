"""Webseite im Browser. Braucht: pip install playwright pypdf && playwright install chromium"""
import email
import email.policy
import functools
import http.server
import io
import json
import os
import shutil
import threading
from datetime import date, datetime
from pathlib import Path

import pytest

if not os.environ.get("ALLE_TESTS"):      # lokal darf der Browser fehlen, auf GitHub nicht
    pytest.importorskip("playwright")
    pytest.importorskip("pypdf")
import pypdf  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from bahnbot import tagesdaten  # noqa: E402

WURZEL = Path(__file__).resolve().parent.parent
ORTE = {"Astadt Hbf": [8000001], "Bdorf": [8000066], "Cburg": [8000002], "Doppelort Nord": [8000003], "Doppelort Süd": [8000004]}
A, B, C = ("08000001", "08000066", "08000002")       # A und C liegen in verschiedenen Teilen, B teilt sich einen mit C


def zug(plan, ist, lauf, name, halte, betreiber="800337", stand=3000):
    """halte: [(Bahnhof, an, an_ist, ab, ab_ist)], Zeiten in Minuten ab Mitternacht, „x“ = fällt aus"""
    for nr, (eva, an, an_ist, ab, ab_ist) in enumerate(halte, 1):
        halt = f"{lauf}-2611100001-{nr}"
        plan[halt] = (eva, name[:2], name[2:], betreiber, str(lauf), ab, an)
        w = {"stand": stand}
        for feld, wert in (("ab", ab_ist), ("an", an_ist)):
            if wert == "x":
                w[feld + "x"] = (stand, "c")
            elif wert is not None:
                w[feld] = (stand, wert)
        if len(w) > 1:
            ist[halt] = w


@pytest.fixture(scope="module")
def adresse(tmp_path_factory):
    web = tmp_path_factory.mktemp("seite") / "web"
    shutil.copytree(WURZEL / "web", web, ignore=shutil.ignore_patterns("daten"))
    tagesdaten.ZIEL = web / "daten"
    for nr, tag in enumerate((date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 12))):
        plan, ist = {}, {}
        zug(plan, ist, 10 + nr, "RE1", [(A, None, None, 420, 425), (B, 480, 480 + 60 + nr, 482, 545), (C, 540, 610, None, None)])
        zug(plan, ist, 20 + nr, "RB2", [(B, None, None, 490, 490), (C, 560, 560, None, None)], "NX")
        zug(plan, ist, 30 + nr, "RB2", [(B, None, None, 600, 605), (C, 670, 680, None, None)], "Q9")
        zug(plan, ist, 40 + nr, "RE3", [(A, None, None, 700, "x"), (C, 760, "x", None, None)])
        zug(plan, ist, 50 + nr, "RE3", [(A, None, None, 730, 731), (C, 790, 800, None, None)])
        zug(plan, ist, 60 + nr, "RE4", [(A, None, None, 1420, 1420), (C, 1450, 1515, None, None)])
        zug(plan, ist, 70 + nr, "RE5", [(A, None, None, 900, 900), (C, 960, 1100, None, None)], stand=1000)
        zug(plan, ist, 80 + nr, "RE6", [(A, None, None, 1000, 1000), (C, 1060, 1070, None, None)])
        tagesdaten.ZIEL.mkdir(parents=True, exist_ok=True)
        tagesdaten.schreibe(tag, tagesdaten.baue(plan, ist), datetime(2026, 11, 13, 9), [3, 4, 9] if nr == 2 else [])
    (web / "daten" / "bahnhoefe.json").write_text(json.dumps(ORTE))
    shutil.copy(WURZEL / "tests" / "faelle.json", web)

    class Still(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Still, directory=web))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def seite(browser, adresse):
    kontext = browser.new_context(accept_downloads=True, timezone_id="America/New_York")   # Ortszeit des Geräts ist egal
    s = kontext.new_page()
    s.set_default_timeout(5000)
    s.clock.set_fixed_time(datetime.fromisoformat("2026-12-02T12:00:00+01:00"))
    fehler = []
    s.on("pageerror", lambda e: fehler.append(str(e)))
    s.on("console", lambda m: fehler.append(m.text) if m.type == "error" else None)
    s.on("dialog", lambda d: d.accept())
    s.goto(adresse)
    yield s
    kontext.close()
    assert not fehler


def suche(s, von, nach, tag="2026-11-10", ab="", via=None):
    for feld, wert in (("von", von), ("nach", nach), ("tag", tag), ("ab", ab)):
        s.fill(f"[name={feld}]", wert)
    if via:
        s.click("text=+ Umstieg")
        s.fill("[name=via]", via)
    s.click("text=Züge zeigen")


def nimm(s, zeit):
    s.click(f'.zug:has-text("{zeit} –")')


def person(s, **anders):
    werte = {"vorname": "Ada", "nachname": "Łösch", "strasse": "Weg", "hausnummer": "1", "plz": "50667", "ort": "Köln",
             "email": "ada@example.org", "iban": "DE89 3704 0044 0532 0130 00", "ticketnummer": "T-1", **anders}
    s.evaluate("document.querySelector('#person-box').open = true")
    for feld, wert in werte.items():
        s.fill(f"#person [name={feld}]", wert)
    s.set_input_files("#person [name=ticket]", {"name": "karte.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1"})
    s.click("#person .haupt")


def test_rechnet_wie_python(seite):
    fehler = seite.evaluate("""async () => {
      const r = await import('./js/rechnen.js'), f = await (await fetch('faelle.json')).json(), fehler = [];
      const gleich = (name, a, b) => JSON.stringify(a) === JSON.stringify(b) || fehler.push([name, a, b]);
      for (const x of f.bewerten) {
        const b = r.TICKETS.deutschlandticket.bewerte(x.minuten, 6680);
        gleich(x.minuten, [b.betrag, b.eventuell, b.auszahlbar], [x.betrag, x.eventuell, x.auszahlbar]);
      }
      for (const x of f.fristen) gleich(x.tag, [r.warnungAb(x.tag), r.letzterTag(x.tag)], [x.warnung, x.letzter]);
      for (const x of f.minuten) gleich(x.von, r.minuten(r.ausText(x.von), r.ausText(x.bis)), x.ergebnis);
      const zeit = (t) => t && r.ausText('2027-01-05T' + t);
      for (const x of f.pruefen) {
        const zuege = x.zuege.map(([ab, an, abIst, anIst, art]) => ({ von: 'A', nach: 'B', zug: 'RE1', abPlan: zeit(ab),
          anPlan: zeit(an), abIst: zeit(abIst), anIst: zeit(anIst), ausfall: art === 'ausfall', vorlaeufig: art === 'vorlaeufig' }));
        const e = r.pruefe(zuege, zeit('21:00'));
        gleich(x.name, [e.art, e.minuten ?? null], [x.art, x.ergebnis ?? null]);
      }
      gleich('IBAN', ['DE89370400440532013000', 'DE88370400440532013000', 'DE8937040044053201300', 'x'].map(r.ibanGueltig), [true, false, false, false]);
      gleich('Deckel', r.TICKETS.deutschlandticket.bewerte([60, 60], 6680, 1600).betrag, 70);
      return fehler;
    }""")
    assert fehler == []


def test_von_der_fahrt_zum_antrag(seite):
    for tag in ("2026-11-10", "2026-11-11", "2026-11-12"):
        suche(seite, "astadt hbf", "Bdorf", tag)
        nimm(seite, "07:00")
        seite.set_input_files("#bild", {"name": "böses\"bild.png", "mimeType": "image/png", "buffer": b"PNG" + tag.encode()})
        seite.click("text=Ja, übernehmen")
        seite.wait_for_selector(".meldung.gut")
    assert "4,50 €" in seite.inner_text(".betrag")
    seite.click("text=Antrag erstellen")
    assert "IBAN" in seite.inner_text("#person-meldung")
    person(seite, iban="DE88 3704 0044 0532 0130 00")
    assert "IBAN stimmt nicht" in seite.inner_text("#person-meldung")
    person(seite)
    seite.wait_for_selector("#person-meldung .gut")
    seite.click("text=Antrag erstellen")
    assert "null" not in seite.inner_text("#stand")
    with seite.expect_download() as ladung:
        seite.click("text=E-Mail-Entwurf")
    mail = email.message_from_bytes(Path(ladung.value.path()).read_bytes(), policy=email.policy.default)
    assert (mail["To"], mail["X-Unsent"]) == ("EUAntragFGR@deutschebahn.com", "1")
    assert mail["Subject"] == "Fahrgastrechte: EU-Antragsformular"
    anhaenge = {a.get_filename(): a.get_content() for a in mail.iter_attachments()}
    assert list(anhaenge) == ["Antrag_Fahrgastrechte_2026-11.pdf", "Ticket.pdf", "Screenshot_2026-11-10_0700.png",
                              "Screenshot_2026-11-11_0700.png", "Screenshot_2026-11-12_0700.png"]
    assert anhaenge["Screenshot_2026-11-11_0700.png"] == b"PNG2026-11-11"
    pdf = pypdf.PdfReader(io.BytesIO(anhaenge["Antrag_Fahrgastrechte_2026-11.pdf"]))
    assert len(pdf.pages) == 1 + 3 * 5
    erste, angaben, konto = (pdf.pages[i].extract_text() for i in (0, 2, 4))
    assert "4,50 €" in erste and "Astadt Hbf - Bdorf" in erste
    for wert in ("DB Regio AG", "10/11/2026", "07:00", "08:00", "07:05", "09:00", "RE1 (10)", "T-1", "63,00 EUR"):
        assert wert in angaben
    assert "DE89 3704 0044 0532 0130 00" in konto and "Ada Lösch" in konto
    seite.click("text=Ist abgeschickt")
    seite.reload()
    assert "Gesendet am 02.12.2026" in seite.inner_text(".antrag")
    suche(seite, "Astadt Hbf", "Bdorf")
    nimm(seite, "07:00")
    seite.click("text=Ja, übernehmen")
    assert "hast du schon" in seite.inner_text("#auswahl .fehler")


def test_verpasster_anschluss_schlaegt_naechsten_zug_vor(seite):
    suche(seite, "Astadt Hbf", "Cburg", via="Bdorf")
    nimm(seite, "07:00")
    seite.wait_for_selector("text=2. Zug")
    nimm(seite, "08:10")
    assert "Anschluss verpasst" in seite.inner_text(".karte")
    seite.click("text=11:20 mit RB2 um 10:05")
    assert "120 Min. Verspätung" in seite.inner_text("#auswahl")
    fahrt = seite.evaluate("JSON.parse(localStorage['bahn-entschaedigung']).fahrten[0]")
    assert (fahrt["verpasstIn"], fahrt["istZug"]) == ("Bdorf", "RE1 (10), RB2 (30)")


def test_ausfall_und_eigene_ankunft_nach_mitternacht(seite):
    suche(seite, "Astadt Hbf", "Cburg")
    assert "fällt aus" in seite.inner_text(".tafel")
    nimm(seite, "11:40")
    assert "vorher angekündigt" in seite.inner_text(".karte")
    assert "Zugausfall" in seite.inner_text(".karte") and "13:20 mit RE3 um 12:11" in seite.inner_text(".chips")
    seite.fill(".karte input[type=time]", "00:10")
    seite.click("text=Übernehmen >> nth=-1")
    assert "690 Min. Verspätung" in seite.inner_text("#auswahl")


def test_ankunft_nach_mitternacht(seite):
    suche(seite, "Astadt Hbf", "Cburg", ab="23:30")
    nimm(seite, "23:40")
    assert "65 Min. zu spät" in seite.inner_text(".karte") and "Ankunft 01:15 statt 00:10" in seite.inner_text(".karte")


def test_unbekannt_zu_wenig_und_fehlender_tag(seite):
    suche(seite, "Astadt Hbf", "Cburg")
    nimm(seite, "15:00")
    assert "Die Daten enden vor der Ankunft" in seite.inner_text(".karte")
    suche(seite, "Astadt Hbf", "Cburg")
    nimm(seite, "16:40")
    assert "Unter 20 Minuten" in seite.inner_text(".karte")
    suche(seite, "Astadt Hbf", "Cburg", "2026-11-12")
    seite.wait_for_selector(".warnung")
    assert "3–5 Uhr, 9–10 Uhr" in seite.inner_text(".warnung")
    suche(seite, "Astadt Hbf", "Cburg", "2026-11-20")
    seite.wait_for_selector("text=noch keine Zugdaten")
    seite.click("text=Selbst eintragen")
    for feld, wert in (("zug", "RE1"), ("ab", "23:00"), ("plan", "23:50"), ("ist", "00:55")):
        seite.fill(f".karte [name={feld}]", wert)
    seite.click("text=Übernehmen >> nth=-1")
    assert "65 Min. Verspätung" in seite.inner_text("#auswahl")
    assert "reicht allein nicht" in seite.inner_text("#stand")


def setze(s, fahrten):
    """Fahrten direkt ablegen: [(Tag, Minuten)]"""
    s.evaluate("""(fahrten) => {
      const n = (t) => Date.parse(t + ':00Z') / 60000;
      localStorage['bahn-entschaedigung'] = JSON.stringify({ fahrten: fahrten.map(([tag, min], i) => ({ id: 'f' + i, von: 'Astadt Hbf',
        nach: 'Cburg', abPlan: n(tag + 'T07:00'), anPlan: n(tag + 'T08:00'), ankunft: n(tag + 'T08:00') + min, minuten: min,
        art: 'berechnet', grund: '', zuege: [{ zug: 'RE1 (' + i + ')', gattung: 'RE', betreiber: '800337' }] })) });
    }""", fahrten)
    s.reload()


@pytest.mark.parametrize("minuten, text", [
    ([45], "0 von 3 Fällen. Ein Fall ist eine Fahrt ab 60 Min., Fahrten ab 20 Min. werden dafür addiert (gerade 45 von 60)."),
    ([60, 70], "2 von 3 Fällen. Es fehlt noch eine Fahrt ab 60 Min. oder 60 Min. aus Fahrten ab 20 Min."),
    ([60, 45, 40], "2 von 3 Fällen. Es fehlt noch eine Fahrt ab 60 Min. oder 35 Min. aus Fahrten ab 20 Min."),
    ([60, 60, 60], "Einreichen kannst du ab dem 01.01.2027."),
])
def test_fortschritt_im_laufenden_monat(seite, minuten, text):
    setze(seite, [(f"2026-12-0{i + 1}", m) for i, m in enumerate(minuten)])
    assert text in seite.inner_text("#stand")
    assert seite.locator("text=Antrag erstellen").count() == 0


def test_mehrere_zu_kleine_monate_gemeinsam(seite):
    setze(seite, [("2026-09-03", 60), ("2026-09-04", 30), ("2026-10-05", 90), ("2026-11-06", 30), ("2026-11-07", 35), ("2025-11-08", 99)])
    stand = seite.inner_text("#stand")
    assert "Übrig aus früheren Monaten" in stand and "4,50 €" in stand
    assert "September 2026: 1,50 €, Oktober 2026: 1,50 €, November 2026: 1,50 €." in stand
    person(seite, preis="40,08")
    seite.wait_for_selector("#person-meldung .gut")
    seite.click("text=Gemeinsam beantragen")
    with seite.expect_download() as ladung:
        seite.click("text=E-Mail-Entwurf")
    mail = email.message_from_bytes(Path(ladung.value.path()).read_bytes(), policy=email.policy.default)
    text = mail.get_body().get_content()
    assert "September 2026, Oktober 2026 und November 2026" in text and "zusammen zu berücksichtigen" in text
    pdf = pypdf.PdfReader(io.BytesIO(next(mail.iter_attachments()).get_content()))
    assert len(pdf.pages) == 1 + 5 * 5 and "40,08 €" in pdf.pages[0].extract_text()
    assert "Übrig" not in seite.inner_text("#stand")
    seite.click("text=Entwurf verwerfen")
    assert "Übrig aus früheren Monaten" in seite.inner_text("#stand")


def test_zwei_monate_reichen_auch_zusammen_nicht(seite):
    setze(seite, [("2026-10-05", 60), ("2026-11-06", 60)])
    assert "Auch zusammen noch nicht" in seite.inner_text("#stand")
    assert seite.locator("text=Gemeinsam beantragen").count() == 0


def test_mehrdeutiger_bahnhof(seite):
    suche(seite, "Doppelort", "Cburg")
    assert "nicht eindeutig" in seite.inner_text("#auswahl .fehler")
    assert seite.locator(".chips button").all_inner_texts() == ["Doppelort Süd", "Doppelort Nord"]
    seite.click("text=Doppelort Nord")
    seite.wait_for_selector("text=Kein direkter Nahverkehrszug")
    assert seite.input_value("[name=von]") == "Doppelort Nord"


def test_sicherung_und_loeschen(seite):
    suche(seite, "Astadt Hbf", "Bdorf")
    nimm(seite, "07:00")
    seite.click("text=Ja, übernehmen")
    person(seite)
    seite.wait_for_selector("#person-meldung .gut")
    seite.click("text=Sichern und löschen")
    with seite.expect_download() as ladung:
        seite.click("text=Sicherung herunterladen")
    inhalt = Path(ladung.value.path()).read_text()
    assert "Astadt" in inhalt and "DE89" not in inhalt and "Ada" not in inhalt
    seite.click("text=Alles löschen")
    seite.wait_for_selector("text=Alles gelöscht")
    assert seite.evaluate("localStorage.length") == 0 and seite.input_value("#person [name=iban]") == ""
    boese = json.loads(inhalt)
    boese["fahrten"][0]["von"] = "<img src=x onerror=alert(1)>"
    seite.set_input_files("#einlesen", {"name": "s.json", "mimeType": "application/json", "buffer": json.dumps(boese).encode()})
    seite.wait_for_selector("text=Fahrten eingelesen: 1")
    assert seite.locator("#stand img").count() == 0
    seite.set_input_files("#einlesen", {"name": "s.json", "mimeType": "application/json", "buffer": b"[]"})
    seite.wait_for_selector("text=keine gültige Sicherung")


# --- Handy und Barrierefreiheit ---

MASSE = """() => {
  const da = (e) => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const alle = [...document.querySelectorAll('button, a.knopf, label.knopf, summary, input:not([type=checkbox])')].filter(da);
  return {
    breiter: document.documentElement.scrollWidth > innerWidth,
    zuKlein: alle.filter((e) => e.getBoundingClientRect().height < 43.5 || e.getBoundingClientRect().width < 43.5).map((e) => e.innerText || e.name),
    abgeschnitten: [...document.querySelectorAll('button, .fahrten li, h2, h3')].filter(da).filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.innerText),
  };
}"""


@pytest.mark.parametrize("breite, schrift", [(320, "100%"), (390, "100%"), (390, "200%")])
def test_passt_auf_handy_und_mit_grosser_schrift(seite, breite, schrift):
    seite.set_viewport_size({"width": breite, "height": 700})
    setze(seite, [("2026-11-10", 60), ("2026-11-11", 61), ("2026-11-12", 62)])
    seite.evaluate("(s) => { document.documentElement.style.fontSize = s; }", schrift)
    gut = {"breiter": False, "zuKlein": [], "abgeschnitten": []}
    suche(seite, "Astadt Hbf", "Cburg")
    seite.wait_for_selector(".tafel")
    assert seite.evaluate(MASSE) == gut
    nimm(seite, "11:40")
    seite.wait_for_selector(".chips")
    assert seite.evaluate(MASSE) == gut
    person(seite)
    seite.wait_for_selector("#person-meldung .gut")
    seite.click("text=Antrag erstellen")
    seite.wait_for_selector(".antrag")
    assert seite.evaluate(MASSE) == gut


def test_nur_mit_tastatur(seite):
    """Nach jedem Schritt liegt der Fokus beim neuen Inhalt, nie wieder am Seitenanfang."""
    def fokus():
        return seite.evaluate("document.activeElement.innerText")
    suche(seite, "Astadt Hbf", "Bdorf")
    seite.wait_for_selector(".tafel")
    assert "Astadt Hbf" in fokus() and "1 Züge" in seite.inner_text("#ansage")
    seite.keyboard.press("Tab")
    assert "07:00 – 08:00" in fokus() and "+60 Min." in fokus()
    seite.keyboard.press("Enter")
    seite.wait_for_selector(".frage")
    assert fokus() == "60 Min. zu spät"
    seite.keyboard.press("Tab")
    seite.keyboard.press("Tab")
    assert fokus() == "Ja, übernehmen"
    seite.keyboard.press("Enter")
    seite.wait_for_selector(".gut")
    assert fokus().startswith("Gespeichert")
    seite.focus(".weg")
    seite.keyboard.press("Enter")
    assert fokus() == "Gesammelt"


def test_fehler_fuehrt_zum_feld(seite):
    person(seite, iban="DE00")
    assert seite.evaluate("[document.activeElement.name, document.activeElement.ariaInvalid]") == ["iban", "true"]
