# Bahn-Entschädigung

Prüft Bahnfahrten mit dem Deutschlandticket auf Verspätung, sammelt die Fälle je Monat und erstellt
den fertigen EU-Antrag samt E-Mail-Entwurf. Abgeschickt wird nichts automatisch.
Die Regeln mit Quellen stehen in [REGELN.md](REGELN.md).

**Webseite:** https://jer0m3.github.io/bahn-entschaedigung/

## Webseite

Eine statische Seite ohne Server und Datenbank. Zum Aufbereiten der Daten braucht es Python ab 3.12. Name, IBAN, Ticket und Fahrten bleiben im Browser.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m bahnbot.tagesdaten --letzte 7
python3 -m http.server -b 127.0.0.1 -d web 8080
```

Danach http://127.0.0.1:8080 öffnen. `tagesdaten` lädt je Tag rund 300 MB Rohdaten und macht daraus
etwa 6 MB in 64 Teilen. Der Browser holt davon nur die Teile für Start und Ziel.

### Täglicher Job

`.github/workflows/webseite.yml` holt auf GitHub jeden Tag neue Zugdaten und veröffentlicht die Seite.
Er hält 62 Tage vor und holt je Lauf höchstens 10 fehlende Tage nach, die neuesten zuerst. Die
Zugdaten kommen nie ins Git. Derselbe Befehl läuft auch lokal:

```bash
.venv/bin/python -m bahnbot.tagesdaten --letzte 62 --hoechstens 10 --aufraeumen
```

Im Repo muss unter Settings → Pages als Quelle „GitHub Actions“ gewählt sein. GitHub schaltet
geplante Jobs in öffentlichen Repos nach 60 Tagen ohne Aktivität ab, dann reicht ein Klick zum
Wiedereinschalten.

## Kommandozeile

Die Prüfung geht auch ohne Webseite und ohne Tagesdaten:

```bash
cp config.example.py config.py && chmod 600 config.py
.venv/bin/python -m bahnbot neu gestern "Köln Hbf" 18:24 Gummersbach --merken heim
.venv/bin/python -m bahnbot neu gestern heim
.venv/bin/python -m bahnbot neu gestern "Bonn Hbf" 17:33 Gummersbach --umstieg "Köln Hbf" 18:24
.venv/bin/python -m bahnbot bestaetige 1 --an 20:45
.venv/bin/python -m bahnbot anspruch
```

Den Antrag gibt es nur auf der Webseite. Beide Wege speichern getrennt. Ein Zugang zur DB-API ist
nicht nötig: Die Daten kommen einige Stunden nach der Fahrt aus dem öffentlichen Datensatz.

Es zählt immer die Abfahrt laut Fahrplan. Fehlen Daten, steht dort „unbekannt“ und du gibst die
Ankunft selbst an.

## Erweitern

Neue Ticketarten kommen in `bahnbot/tickets.py` und `web/js/rechnen.js`. Gemeinsame Testfälle in
`tests/faelle.json` stellen sicher, dass beide gleich rechnen.

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/playwright install chromium
.venv/bin/python -m pytest -q
```

## Änderungen veröffentlichen

Der Hauptzweig ist geschützt. Jede Änderung kommt über einen Pull Request, dort laufen alle Tests
(`.github/workflows/pruefen.yml`). Nach dem Zusammenführen laufen sie erneut, erst danach geht die
Seite online. Dependabot schlägt einmal im Monat Updates für Pakete und GitHub-Bausteine vor.

## Lizenz

Der eigene Code steht unter der [MIT-Lizenz](LICENSE). Diese Bestandteile behalten ihre eigene:

| Bestandteil | Herkunft | Lizenz |
|---|---|---|
| `web/extern/pdf-lib.min.js` | [pdf-lib](https://github.com/Hopding/pdf-lib) 1.17.1, Andrew Dillon | [MIT](web/extern/pdf-lib-LICENSE.md) |
| `web/formular/eu-antrag-de.pdf` | [Europäische Kommission](https://europa.eu/youreurope/citizens/travel/passenger-rights/rail/index_de.htm), Formular nach Durchführungsverordnung (EU) 2024/949. Die Datei ist unverändert, die Webseite füllt sie aus. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de) |
| Zugdaten und `bahnbot/bahnhoefe.csv` | Deutsche Bahn, Timetables API, über [piebro/deutsche-bahn-data](https://huggingface.co/datasets/piebro/deutsche-bahn-data), aufbereitet | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de) |
