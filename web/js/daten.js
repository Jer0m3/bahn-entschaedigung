// Lädt Bahnhöfe und Tagesdateien. Aufbau der Dateien: siehe bahnbot/tagesdaten.py.
import { TAG, ausText, tagVon } from "./rechnen.js";

const BASIS = new URL("../daten/", import.meta.url);
const speicher = new Map();

function einmal(schluessel, lade) {
  if (!speicher.has(schluessel)) {
    speicher.set(schluessel, lade().catch((e) => { speicher.delete(schluessel); throw e; }));
  }
  return speicher.get(schluessel);
}

async function hole(pfad) {
  const antwort = await fetch(new URL(pfad, BASIS)).catch(() => null);
  if (!antwort?.ok) throw new Error("Die Zugdaten sind gerade nicht erreichbar.");
  return antwort;
}

export const verzeichnis = () => einmal("index", async () =>
  (await fetch(new URL("index.json", BASIS), { cache: "no-cache" }).catch(() => hole("index.json"))).json());
export const bahnhoefe = () => einmal("bahnhoefe", async () => (await hole("bahnhoefe.json")).json());

export async function sucheBahnhof(eingabe, anzahl = 7) {
  const suche = eingabe.trim().replace(/\s+/g, " ").toLowerCase();
  if (!suche) return [];
  const rang = (n) => (n === suche ? 0 : n.startsWith(suche) ? (n.includes("hbf") ? 1 : 2) : n.includes(" " + suche) ? 3 : 4);
  return Object.keys(await bahnhoefe())
    .map((name) => [name, name.toLowerCase()])
    .filter(([, n]) => n.includes(suche))
    .sort(([a, x], [b, y]) => rang(x) - rang(y) || a.length - b.length || a.localeCompare(b, "de"))
    .slice(0, anzahl).map(([name]) => name);
}

/** {Bahnhofsnummer: [Halt]} eines Teils. */
function teil(tag, nr, stand) {
  return einmal(`${tag}/${nr}/${stand}`, async () => {
    const antwort = await hole(`${tag}/${nr}.gz?stand=${encodeURIComponent(stand)}`);
    const text = await new Response(antwort.body.pipeThrough(new DecompressionStream("gzip"))).text();
    return lies(text, tag);
  });
}

export function lies(text, tag) {
  const null0 = ausText(tag), linien = [], orte = {};
  let halte = null;
  const zahl = (t) => (t ? Number(t) : null);
  for (const zeile of text.split("\n")) {
    if (zeile[0] === "L") {
      const [gattung, linie, betreiber] = zeile.slice(1).split("|");
      linien.push({ gattung, betreiber, linie: !linie ? gattung : /^\d/.test(linie) ? gattung + linie : linie });
    } else if (zeile[0] === "#") {
      halte = orte[zeile.slice(1)] = [];
    } else if (zeile) {
      const [zug, l, nummer, nr, ab, abPlus, an, anPlus, zeichen = ""] = zeile.split(",");
      const [abPlan, anPlan] = [ab, an].map((t) => (t ? null0 + Number(t) : null));
      halte.push({
        lauf: `${tag}/${zug}`, nr: Number(nr), ...linien[l], zug: `${linien[l].linie} (${nummer})`,
        abPlan, anPlan,
        abIst: abPlus ? abPlan + zahl(abPlus) : null, anIst: anPlus ? anPlan + zahl(anPlus) : null,
        abAus: zeichen.includes("a"), anAus: zeichen.includes("n"), vorlaeufig: zeichen.includes("v"),
      });
    }
  }
  return orte;
}

async function halte(name, tag, index) {
  const evas = (await bahnhoefe())[name] ?? [];
  const teile = await Promise.all(evas.map((e) => teil(tag, e % index.teile, index.tage[tag].stand)));
  return evas.flatMap((e, i) => teile[i][e] ?? []);
}

/** Alle direkten Züge zwischen zwei Bahnhöfen mit planmäßiger Abfahrt im Zeitraum. */
export async function zuege(von, nach, abZeit, bisZeit) {
  const index = await verzeichnis();
  const gesucht = tagVon(abZeit);
  const tage = [tagVon(abZeit - TAG), gesucht, tagVon(bisZeit)];   // Züge können am Vortag gestartet sein
  const vorhanden = [...new Set(tage)].filter((t) => index.tage[t]);
  const funde = [];
  for (const tag of vorhanden) {
    const [start, ziel] = await Promise.all([halte(von, tag, index), halte(nach, tag, index)]);
    const ziele = new Map(ziel.map((z) => [z.lauf, z]));
    for (const a of start) {
      const z = ziele.get(a.lauf);
      if (!z || z.nr <= a.nr || a.abPlan == null || z.anPlan == null || a.abPlan < abZeit || a.abPlan > bisZeit) continue;
      funde.push({ lauf: a.lauf, zug: a.zug, linie: a.linie, gattung: a.gattung, betreiber: a.betreiber, von, nach,
        abPlan: a.abPlan, abIst: a.abIst, anPlan: z.anPlan, anIst: z.anIst,
        ausfall: a.abAus || z.anAus, vorlaeufig: z.vorlaeufig });
    }
  }
  return { datenDa: Boolean(index.tage[gesucht]), fehlt: index.tage[gesucht]?.fehlt ?? [], zuege: funde.sort((a, b) => a.abPlan - b.abPlan || a.anPlan - b.anPlan) };
}
