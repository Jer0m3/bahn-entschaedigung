"""Kommandozeile: python -m bahnbot --help"""
import argparse
import sys
import time
from datetime import date, datetime, timedelta

from . import einstellungen
from .ablauf import Bot, uhrzeit
from .historie import Historie
from .live import Live
from .modelle import BotFehler, jetzt
from .rohdaten import Rohdaten
from .speicher import Speicher


def tag(text):
    heute = jetzt().date()
    kurz = {"heute": heute, "gestern": heute - timedelta(days=1), "morgen": heute + timedelta(days=1)}
    if text.lower() in kurz:
        return kurz[text.lower()]
    for muster in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(text, muster).date()
        except ValueError:
            pass
    raise BotFehler(f"„{text}“ ist kein Datum. Beispiel: 05.01.2027, heute oder gestern")


def euro(betrag):
    return f"{betrag:.2f} €".replace(".", ",")


def zeige(bot, fahrt_id, hinweise=()):
    fahrt, ergebnis = bot.speicher.fahrt(fahrt_id), bot.pruefe(fahrt_id)
    print(f"Nr. {fahrt.id}  {fahrt.datum:%d.%m.%Y}  {fahrt.von} → {fahrt.nach}  [{fahrt.status}]")
    for a in fahrt.abschnitte:
        an = f"{a.an_plan:%H:%M}" if a.an_plan else "?"
        ist = "fällt aus" if a.ausfall else f"Ist {a.ab_ist or '?':{'%H:%M' if a.ab_ist else ''}}–" \
                                            f"{a.an_ist or '?':{'%H:%M' if a.an_ist else ''}}"
        print(f"    {a.ab_plan:%H:%M} {a.von} → {an} {a.nach}  {a.zug or 'Zug noch nicht zugeordnet'}  {ist}")
    zahl = "" if ergebnis.minuten is None else f" {ergebnis.minuten} Min. Verspätung."
    print(f"    {ergebnis.art}:{zahl} {ergebnis.text}")
    for h in (*hinweise, *bot.warnungen(fahrt)):
        print(f"    Hinweis: {h}")
    if fahrt.status == "offen" and (ergebnis.frage_noetig or ergebnis.minuten):
        zeiten = "--an HH:MM" if fahrt.an_plan else "--an HH:MM --plan HH:MM"
        if ergebnis.minuten is None:
            print(f"    Wann bist du angekommen? bestaetige {fahrt.id} {zeiten}")
        else:
            print(f"    Bist du so gefahren? bestaetige {fahrt.id}   Sonst: bestaetige {fahrt.id} {zeiten}")


def cmd_neu(bot, a):
    if len(a.strecke) == 1:
        strecke = bot.speicher.vorlage(a.strecke[0])
    elif len(a.strecke) == 3:
        von, ab, nach = a.strecke
        umstiege = [[ort, f"{uhrzeit(zeit):%H:%M}"] for ort, zeit in a.umstieg or []]
        strecke = {"von": von, "ab": f"{uhrzeit(ab):%H:%M}", "nach": nach, "umstiege": umstiege, "zug": a.zug}
    else:
        raise BotFehler("Bitte VON ABFAHRT NACH angeben oder den Namen einer Vorlage.")
    fahrt_id, hinweise = bot.trage_ein(tag(a.datum), strecke)
    if a.merken:
        bot.speicher.merke_vorlage(a.merken, strecke)
    zeige(bot, fahrt_id, hinweise)


def cmd_pruefe(bot, a):
    ids = a.nr or [f.id for f in bot.speicher.fahrten() if f.status == "offen"]
    if not ids:
        print("Keine offenen Fahrten.")
    for nr in ids:
        fertig = not a.nr and bot.pruefe(nr).minuten is not None
        zeige(bot, nr, () if fertig else bot.aktualisiere(nr))


def cmd_liste(bot, a):
    for f in bot.speicher.fahrten():
        zeige(bot, f.id)
    for name, s in bot.speicher.vorlagen().items():
        print(f"Vorlage {name}: {s['von']} {s['ab']} → {s['nach']}")


def cmd_abfragen(bot, a):
    while True:
        try:
            for fahrt, _, hinweise in bot.abfragen():
                zeige(bot, fahrt.id, hinweise)
        except BotFehler as e:
            if not a.dauernd:
                raise
            print(f"{jetzt():%d.%m. %H:%M} {e}", file=sys.stderr, flush=True)
        if not a.dauernd:
            return
        sys.stdout.flush()
        time.sleep(bot.einstellungen["ABFRAGE_MINUTEN"] * 60)


def cmd_bestaetige(bot, a):
    bot.bestaetige(a.nr, uhrzeit(a.an) if a.an else None, not a.nicht_gefahren,
                   uhrzeit(a.plan) if a.plan else None)
    zeige(bot, a.nr)


def cmd_loesche(bot, a):
    bot.speicher.loesche(a.nr)
    print(f"Nr. {a.nr} gelöscht.")


def cmd_anspruch(bot, a):
    heute = jetzt().date()
    for m in bot.ansprueche():
        b = m.bewertung
        if not m.gezaehlt and not m.unbestaetigt:
            continue
        print(f"{m.ticketname} {m.zeitraum[0]:%m/%Y}: {euro(b.betrag)} (höchstens {euro(b.hoechstbetrag)})")
        print(f"    Fälle ab 60 Min.: {b.faelle}. Aus Fällen von 20 bis 59 Min.: zusammen {b.kleine_minuten} Min.")
        for fahrt, minuten in m.gezaehlt:
            print(f"    Nr. {fahrt.id}  {fahrt.datum:%d.%m.}  {fahrt.von} → {fahrt.nach}  {minuten} Min.")
        if b.betrag_eventuell > b.betrag:
            print(f"    Eventuell {euro(b.betrag_eventuell)}, falls die DB alle Minuten zusammenrechnet.")
        if heute > m.frist:
            print(f"    Die Frist ist am {m.frist:%d.%m.%Y} abgelaufen.")
        elif b.auszahlbar or b.eventuell_auszahlbar:
            ab = "jetzt" if heute >= m.einreichbar_ab else f"ab {m.einreichbar_ab:%d.%m.%Y}"
            print(f"    Lohnt sich: {ab} einreichen, spätestens bis {m.frist:%d.%m.%Y}.")
        elif m.gezaehlt:
            print("    Noch keine Auszahlung: Der Anspruch muss über 4,00 € liegen.")
        if m.warnung and heute <= m.frist:
            print(f"    Achtung: Die älteste Fahrt ist über 3 Monate her. Frist: {m.frist:%d.%m.%Y}.")
        for fahrt, e in m.unbestaetigt:
            zahl = f"{e.minuten} Min." if e.minuten is not None else e.art
            print(f"    Noch zu bestätigen: Nr. {fahrt.id}  {fahrt.datum:%d.%m.}  {fahrt.von} → {fahrt.nach}  {zahl}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="bahnbot", description="Prüft Bahnfahrten auf Entschädigung.")
    sub = p.add_subparsers(required=True, metavar="BEFEHL")

    def befehl(name, funktion, hilfe):
        b = sub.add_parser(name, help=hilfe)
        b.set_defaults(f=funktion)
        return b

    b = befehl("neu", cmd_neu, "Fahrt eintragen: neu DATUM VON ABFAHRT NACH oder neu DATUM VORLAGE")
    b.add_argument("datum")
    b.add_argument("strecke", nargs="+", help="VON ABFAHRT NACH oder Name einer Vorlage")
    b.add_argument("--umstieg", nargs=2, action="append", metavar=("BAHNHOF", "ABFAHRT"))
    b.add_argument("--zug", help="nur nötig, wenn mehrere Züge zur selben Minute fahren")
    b.add_argument("--merken", metavar="NAME", help="Strecke als Vorlage speichern")
    befehl("pruefe", cmd_pruefe, "Daten holen und Verspätung prüfen").add_argument("nr", type=int, nargs="*")
    b = befehl("bestaetige", cmd_bestaetige, "Fahrt und Ankunft bestätigen")
    b.add_argument("nr", type=int)
    b.add_argument("--an", metavar="HH:MM", help="tatsächliche Ankunft am Ziel")
    b.add_argument("--plan", metavar="HH:MM", help="geplante Ankunft, nur falls der Bot sie nicht kennt")
    b.add_argument("--nicht-gefahren", action="store_true")
    befehl("anspruch", cmd_anspruch, "Anspruch je Monat zeigen")
    befehl("liste", cmd_liste, "alle Fahrten und Vorlagen zeigen")
    befehl("loesche", cmd_loesche, "Fahrt löschen").add_argument("nr", type=int)
    befehl("abfragen", cmd_abfragen, "Live-Daten am Reisetag holen").add_argument(
        "--dauernd", action="store_true", help="läuft weiter und fragt regelmäßig ab")
    a = p.parse_args(argv)

    werte = einstellungen.lade()
    live = Live(werte["DB_CLIENT_ID"], werte["DB_API_KEY"]) if werte["DB_CLIENT_ID"] and werte["DB_API_KEY"] else None
    try:
        a.f(Bot(Speicher(werte["DATENBANK"]), werte, live, Rohdaten(), Historie()), a)
    except BotFehler as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
