// Zeiten, Verspätung und Anspruch. Spiegelt bahnbot/pruefung.py und bahnbot/tickets.py,
// gemeinsame Testfälle stehen in tests/faelle.json. Quellen der Regeln: REGELN.md.
//
// Zeitpunkte sind Minuten seit 1970 in deutscher Ortszeit ohne Zonenangabe, Geld sind Cent.

// --- Zeit ---

export const TAG = 1440;
export const ausText = (t) => Date.parse(t + (t.length === 10 ? "T00:00" : "") + "Z") / 60000;
export const alsText = (n) => new Date(n * 60000).toISOString().slice(0, 16);
export const tagVon = (n) => alsText(n).slice(0, 10);
export const uhr = (n) => alsText(n).slice(11);
export const datum = (t) => `${t.slice(8, 10)}.${t.slice(5, 7)}.${t.slice(0, 4)}`;
export const euro = (cent) => (cent / 100).toFixed(2).replace(".", ",") + " €";

const berlin = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Berlin", dateStyle: "short", timeStyle: "short" });
const ortszeit = (utc) => ausText(berlin.format(new Date(utc * 60000)).replace(" ", "T"));
export const jetzt = () => ortszeit(Math.floor(Date.now() / 60000));

function utc(ort) {
  const versuch = ort - 60;                       // Winterzeit annehmen, dann berichtigen
  return ort - (ortszeit(versuch) - versuch);
}

/** Echte Minuten zwischen zwei Ortszeiten, auch über die Zeitumstellung. */
export const minuten = (von, bis) => utc(bis) - utc(von);

export function plusMonate(tag, monate) {
  const [j, m, t] = tag.split("-").map(Number);
  const letzter = new Date(Date.UTC(j, m - 1 + monate + 1, 0));
  letzter.setUTCDate(Math.min(t, letzter.getUTCDate()));
  return letzter.toISOString().slice(0, 10);
}

// --- Verspätung ---

/** Abschnitt: {von, nach, zug, abPlan, anPlan, abIst, anIst, ausfall, vorlaeufig}, Zeiten oder null. */
export function pruefe(abschnitte, zeit, knapp = 5) {
  let vorher = null;
  for (const a of abschnitte) {
    if (vorher && a.abPlan < vorher.anPlan) {
      return { art: "unbekannt", text: `${a.zug} fährt laut Plan vor der Ankunft von ${vorher.zug} ab.` };
    }
    if (a.ausfall) return { art: "ausfall", ort: a.von, ab: vorher?.anIst ?? a.abPlan, text: `${a.zug} ab ${a.von} ist ausgefallen.` };
    if (vorher && vorher.anIst != null && a.abIst != null) {
      const rest = minuten(vorher.anIst, a.abIst), geplant = minuten(vorher.anPlan, a.abPlan);
      if (rest < 0) return { art: "anschluss", ort: a.von, ab: vorher.anIst, text: `${a.zug} war in ${a.von} schon ${-rest} Min. weg.` };
      if (rest < Math.min(knapp, geplant)) {
        return { art: "knapp", ort: a.von, ab: vorher.anIst, text: `In ${a.von} blieben nur ${rest} statt ${geplant} Min. zum Umsteigen.` };
      }
    }
    vorher = a;
  }
  const ziel = abschnitte.at(-1);
  if (zeit < abschnitte[0].abPlan) return { art: "geplant", text: "Diese Fahrt liegt noch vor dir." };
  const fehlt = abschnitte.find((a, i) => a.anIst == null || (i > 0 && a.abIst == null));
  if (fehlt) {
    if (zeit < ziel.anPlan) return { art: "laeuft", text: "Du bist noch unterwegs." };
    return { art: "unbekannt", text: `Zu ${fehlt.zug} gibt es keine Ist-Daten.` };
  }
  if (zeit < ziel.anIst) return { art: "laeuft", text: "Du bist noch unterwegs." };
  if (ziel.vorlaeufig) return { art: "unbekannt", text: "Die Daten enden vor der Ankunft." };
  return { art: "berechnet", minuten: Math.max(0, minuten(ziel.anPlan, ziel.anIst)),
    text: `Ankunft ${uhr(ziel.anIst)} statt ${uhr(ziel.anPlan)}.` };
}

// --- Ticketarten ---
// Neue Ticketart: weiterer Eintrag mit denselben Funktionen.

function zeitkarte({ name, pauschale, preise, einheit = 60, sammelnAb = 20, anteil = 0.25, grenze = 400 }) {
  return {
    name, sammelnAb, grenze, pauschale,
    zeitraum: (tag) => tag.slice(0, 7),
    einreichbarAb: (zeitraum) => plusMonate(zeitraum + "-01", 1),
    preis: (zeitraum) => preise.find(([ab]) => zeitraum >= ab)?.[1] ?? null,
    /** Wie weit es bis zur Auszahlung ist: Fälle, nötige Fälle und angefangene Minuten des nächsten Falls. */
    fortschritt(verspaetungen) {
      const klein = verspaetungen.filter((m) => m >= sammelnAb && m < einheit).reduce((a, b) => a + b, 0);
      return { noetig: Math.floor(grenze / pauschale) + 1, angefangen: klein % einheit, einheit,
        hat: verspaetungen.filter((m) => m >= einheit).length + Math.floor(klein / einheit) };
    },
    /** schon: Cent, die im selben Zeitraum bereits beantragt sind. */
    bewerte(verspaetungen, preis, schon = 0) {
      const faelle = verspaetungen.filter((m) => m >= einheit).length;
      const klein = verspaetungen.filter((m) => m >= sammelnAb && m < einheit);
      const alle = verspaetungen.filter((m) => m >= sammelnAb);
      const summe = (liste) => liste.reduce((a, b) => a + b, 0);
      const sicher = faelle + Math.floor(summe(klein) / einheit);
      // Zusammenrechnen setzt laut Tarif „wiederholte Verspätungsfälle“ voraus.
      const eventuell = Math.max(sicher, alle.length > 1 ? Math.floor(summe(alle) / einheit) : 0);
      const hoechst = Math.floor(preis * anteil);
      const [betrag, mehr] = [sicher, eventuell].map((n) => Math.min(n * pauschale, Math.max(0, hoechst - schon)));
      return { betrag, eventuell: mehr, faelle, kleineMinuten: summe(klein), hoechst,
        auszahlbar: betrag > grenze, eventuellAuszahlbar: mehr > grenze };
    },
  };
}

export const TICKETS = {
  deutschlandticket: zeitkarte({
    name: "Deutschlandticket", pauschale: 150, preise: [["2027-01", 6680], ["2026-01", 6300]] }),
};

export const warnungAb = (tag) => plusMonate(tag, 3);
export const letzterTag = (tag) => plusMonate(tag, 12);

export function ibanGueltig(iban) {
  const s = iban.replace(/\s/g, "").toUpperCase();
  if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(s) || (s.startsWith("DE") && s.length !== 22)) return false;
  const ziffern = (s.slice(4) + s.slice(0, 4)).replace(/[A-Z]/g, (b) => b.charCodeAt(0) - 55);
  let rest = 0;
  for (const z of ziffern) rest = (rest * 10 + Number(z)) % 97;
  return rest === 1;
}
