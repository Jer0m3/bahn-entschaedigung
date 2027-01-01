# Regeln für die Entschädigung

Geprüft am 01.01.2027 an den unten genannten Quellen. Im Code stehen die Werte in
`bahnbot/tickets.py`. Das ist eine eigene Auswertung, keine Rechtsberatung.

## Deutschlandticket

| Regel | Wert | Quelle |
|---|---|---|
| Es gelten die Regeln für Zeitkarten des Deutschlandtarifs | – | [1] Nr. 1.6 |
| Pauschale je Fall ab 60 Minuten, 2. Klasse | 1,50 € | [2] Nr. 8.1 |
| Fälle ab 20 Minuten zusammenrechnen | 1,50 € je volle 60 Minuten | [2] Nr. 8.1 |
| Höchstbetrag | 25 % des gezahlten Preises | [2] Nr. 8.1 |
| Auszahlung | nur, wenn der Anspruch 4 € überschreitet | [2] Nr. 8.1 |
| Einreichen | gesammelt, nach Ablauf der Geltungsdauer | [2] Nr. 8.2 |
| Preis je Monat | 63,00 € bis 31.12.2026, 66,80 € ab 01.01.2027 | [1] Nr. 1.4 |
| Verjährung | ein Jahr nach Ablauf der Geltungsdauer | [3] Nr. 8.2.8 |
| Fernverkehr (ICE, IC, EC) | grundsätzlich nicht erlaubt | [1] Nr. 1.2 |

Wortlaut [2] Nr. 8.1: „Inhaber einer Fahrkarte oder Fahrtberechtigung als Zeitkarte können
auch wiederholte Verspätungsfälle ab 20 Minuten innerhalb der Geltungsdauer der Zeitkarte
zusammenrechnen […]. In diesen Fällen wird für jeweils volle 60 Minuten Verspätung eine
Erstattung bzw. Entschädigung in Höhe von 1,50 € für die 2. Wagenklasse […] geleistet.“

## Verspätung

- Es zählt die Ankunft am Zielbahnhof gegenüber dem veröffentlichten Fahrplan ([4] Art. 3 Nr. 17).
- „Ankunft“ ist der Moment, in dem die Türen am Bahnsteig öffnen ([4] Art. 3 Nr. 18).
- Ein Anschluss zählt nur, wenn die fahrplanmäßige Übergangszeit eingehalten war ([3] Nr. 8.1).
- Bus und Straßenbahn zählen nicht, nur die Schienenstrecke ([3] Nr. 8.1).

## Außergewöhnliche Umstände

Keine Entschädigung, wenn das Unternehmen sie nachweist: extreme Witterung, große
Naturkatastrophen, schwere Gesundheitskrisen, Verschulden des Fahrgasts, Verhalten Dritter
(Personen im Gleis, Kabeldiebstahl, Polizeieinsatz, Sabotage). Streik des Bahnpersonals
gehört **nicht** dazu ([4] Art. 19 Abs. 10). Der Bot lehnt deshalb nie selbst ab.

## Fristen

- Die 3 Monate aus [4] Art. 28 gelten für Beschwerden. Art. 28 Abs. 1 nimmt Kapitel III, also
  die Entschädigung, ausdrücklich aus.
- Die DB nennt 12 Monate nach dem Vorfall [5], der Tarif ein Jahr nach Ablauf der Karte [3].
- Der Bot warnt ab 3 Monaten und rechnet mit dem früheren Ende: 12 Monate nach der Fahrt.

## Eigene Auslegung (nicht ausdrücklich geregelt)

1. **Geltungsdauer beim Abo:** Der Tarif nennt für das Abo keine. Der Bot nimmt den
   Kalendermonat, weil Preis und Kündigung monatlich gelten. Es wird also nicht über
   Monatsgrenzen gesammelt. Reichen mehrere Monate nur zusammen für die Auszahlung, bietet die
   Webseite einen gemeinsamen Antrag an und weist darauf hin, dass die DB ihn ablehnen kann.
2. **Fälle ab 60 Minuten mit kleineren mischen:** Der Bot zählt sicher nur jeden Fall ab
   60 Minuten einmal und addiert die Fälle von 20 bis 59 Minuten getrennt. Werden alle
   Minuten zusammen gerechnet, kann mehr herauskommen. Das zeigt er als „eventuell“.

3. **Angekündigte Ausfälle:** Maßgeblich ist der veröffentlichte Fahrplan ([4] Art. 3 Nr. 17). Bei
   lange geplanten Bauarbeiten kann das der geänderte Fahrplan sein. Die Zugdaten zeigen nicht, wann
   ein Ausfall bekannt wurde, deshalb weist die Webseite nur darauf hin.

## Quellen

1. [Tarifbedingungen Deutschland-Ticket, Stand 08.12.2026](https://www.deutschlandtarifverbund.de/wp-content/uploads/2026/12/20261207_TB-DTX_V17.Dez_2026.pdf)
2. [Deutschlandtarif Teil C, Zeitkarten, Stand 14.12.2025](https://www.deutschlandtarifverbund.de/wp-content/uploads/2025/12/20251119_C_3_TB-DT-Zeitkarten_Dez2025.pdf)
3. [Deutschlandtarif Teil A, Grundsätze, Stand 13.12.2026](https://www.deutschlandtarifverbund.de/wp-content/uploads/2026/12/20261118_A-1-TB-DT-Grundsaetze_Dez2026.pdf)
4. [Verordnung (EU) 2021/782](https://eur-lex.europa.eu/eli/reg/2021/782/oj/deu)
5. [bahn.de: Fahrgastrechte](https://bahn.de/hilfe/reisetag/fahrgastrechte)
