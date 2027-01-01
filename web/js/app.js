import { BETREFF, EMPFAENGER, betreiber, eml, erstellePdf, mailtext, monatsname } from "./antrag.js";
import { holeDatei, lade, loescheAlles, loescheDatei, merkeDatei, sichere } from "./ablage.js";
import { bahnhoefe, sucheBahnhof, verzeichnis, zuege } from "./daten.js";
import { TAG, TICKETS, ausText, datum, euro, ibanGueltig, jetzt, letzterTag, minuten, pruefe, tagVon, uhr,
  warnungAb } from "./rechnen.js";

const ticket = TICKETS.deutschlandticket;
const MAX_ANHANG = 5e6;
const ENDUNGEN = /\.(pdf|png|jpe?g)$/i;
let zustand = lade();

const $ = (wahl) => document.querySelector(wahl);

/** Element bauen. Text landet immer als Text im Dokument, nie als HTML. */
function el(name, merkmale = {}, ...kinder) {
  const e = document.createElement(name);
  for (const [k, v] of Object.entries(merkmale)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== "list") e[k] = v;
    else if (v != null && v !== false) e.setAttribute(k, v);
  }
  e.append(...kinder.flat().filter((x) => x != null && x !== false));
  return e;
}
const knopf = (text, onclick, klasse = "still") => el("button", { type: "button", className: klasse, onclick }, text);
const meldung = (text, art = "") => el("p", { className: `meldung ${art}`, role: art === "fehler" ? "alert" : "status" }, text);

/** Kurze Ansage für Screenreader, damit nie eine ganze Liste vorgelesen wird. */
const sage = (text) => { $("#ansage").textContent = text; };

/** Nach jedem Umbau der Seite den Fokus mitnehmen, sonst beginnen Tastatur und Screenreader wieder oben. */
function fokussiere(ziel) {
  if (!ziel) return;
  if (!ziel.matches("input, button, a, summary")) ziel.tabIndex = -1;
  ziel.focus();
}

const strecke = (von, nach) => [von, el("span", { "aria-hidden": "true" }, " → "), el("span", { className: "nur-vorlesen" }, " nach "), nach];

function merke() {
  try {
    sichere(zustand);
  } catch {
    alert("Dein Browser lässt gerade kein Speichern zu. Im privaten Modus geht das oft nicht.");
  }
  const imStand = $("#stand").contains(document.activeElement);
  zeigeStand();
  if (imStand) fokussiere($("#t-stand"));
}

// --- Suche ---

const suche = $("#suche"), auswahl = $("#auswahl");

async function vorschlagen(ereignis) {
  const feld = ereignis.target;
  if (feld.getAttribute("list") !== "orte") return;
  const namen = await sucheBahnhof(feld.value).catch(() => []);
  $("#orte").replaceChildren(...namen.map((value) => el("option", { value })));
}

function umstiegsfeld(wert = "") {
  const zeile = el("div", { className: "strecke" },
    el("label", {}, "Umstieg in ", el("input", { name: "via", list: "orte", required: true, value: wert })),
    knopf("Entfernen", () => { zeile.remove(); $("#umstieg").focus(); }));
  $("#umstiege").append(zeile);
  return zeile;
}

/** Eingabe auf einen echten Bahnhof zurückführen. Bei mehreren Treffern nachfragen statt raten. */
async function bahnhof(eingabe) {
  const suchwort = eingabe.trim().replace(/\s+/g, " ").toLowerCase();
  const genau = Object.keys(await bahnhoefe()).find((n) => n.toLowerCase() === suchwort);
  if (genau) return genau;
  const nah = await sucheBahnhof(eingabe);
  if (nah.length === 1) return nah[0];
  const fehler = new Error(nah.length ? `„${eingabe}“ ist nicht eindeutig. Welchen Bahnhof meinst du?` : `„${eingabe}“ kenne ich nicht.`);
  fehler.vorschlaege = nah;
  throw fehler;
}

async function starteSuche() {
  const werte = new FormData(suche), tag = werte.get("tag");
  auswahl.replaceChildren(meldung("Suche Züge …"));
  try {
    const orte = [];
    const felder = [suche.elements.von, ...suche.querySelectorAll("[name=via]"), suche.elements.nach];
    for (const feld of felder) orte.push(await bahnhof(feld.value).catch((e) => { throw Object.assign(e, { feld }); }));
    if (orte.some((ort, i) => ort === orte[i + 1])) throw new Error("Start, Umstieg und Ziel müssen verschieden sein.");
    zustand.strecke = { von: orte[0], via: orte.slice(1, -1), nach: orte.at(-1) };
    sichere(zustand);
    const von = ausText(tag) + (werte.get("ab") ? ausText(`1970-01-01T${werte.get("ab")}`) - 30 : 0);
    await zeigeZuege({ orte, tag, gewaehlt: [] }, von, ausText(tag) + TAG - 1);
  } catch (e) {
    auswahl.replaceChildren(meldung(e.message, "fehler"), el("div", { className: "chips" }, (e.vorschlaege ?? []).map((name) =>
      knopf(name, () => { e.feld.value = name; starteSuche(); }))));
    fokussiere(auswahl.querySelector(".chips button") ?? e.feld);
  }
}

async function zeigeZuege(reise, von, bis) {
  const i = reise.gewaehlt.length, [start, ziel] = [reise.orte[i], reise.orte[i + 1]];
  const ergebnis = await zuege(start, ziel, von, bis);
  const selbst = knopf("Selbst eintragen", () => zeigeSelbst(reise));
  if (!ergebnis.datenDa) {
    const tage = Object.keys((await verzeichnis()).tage);
    auswahl.replaceChildren(
      meldung(`Für den ${datum(tagVon(von))} gibt es hier noch keine Zugdaten. Vorhanden sind ${tage.length} Tage` +
        (tage.length ? `, zuletzt der ${datum(tage.at(-1))}.` : "."), "fehler"), selbst);
    fokussiere(selbst);
    return;
  }
  const kopf = el("h3", {}, reise.orte.length > 2 && `${i + 1}. Zug: `, strecke(start, ziel));
  const frage = el("p", { className: "leise" }, i ? "Welchen Anschluss wolltest du nehmen?" : "Welchen Zug wolltest du nehmen?");
  const liste = el("ul", { className: "tafel" }, ergebnis.zuege.map((z) => el("li", {}, zugzeile(z, () => waehle(reise, z)))));
  const luecke = ergebnis.fehlt.length ? [meldung(`An diesem Tag fehlen Zugdaten für ${stundenText(ergebnis.fehlt)}. Fehlt dein Zug, trag ihn selbst ein.`, "warnung")] : [];
  auswahl.replaceChildren(kopf, ...luecke, ...(ergebnis.zuege.length ? [frage, liste] :
    [meldung("Kein direkter Nahverkehrszug gefunden. Fehlt ein Umstieg?", "fehler")]), selbst);
  sage(`${ergebnis.zuege.length} Züge gefunden.`);
  fokussiere(kopf);
}

/** [3, 4, 5, 9] wird zu „3–6 Uhr, 9–10 Uhr“. */
function stundenText(stunden) {
  const bloecke = [];
  for (const h of stunden) {
    if (bloecke.at(-1)?.[1] === h) bloecke.at(-1)[1] = h + 1;
    else bloecke.push([h, h + 1]);
  }
  return bloecke.map(([a, b]) => `${a}–${b} Uhr`).join(", ");
}

function zugzeile(z, onclick) {
  const spaet = z.anIst == null || z.vorlaeufig ? null : Math.max(0, minuten(z.anPlan, z.anIst));
  const [text, klasse] = z.ausfall ? ["fällt aus", "rot"] : spaet == null ? ["unbekannt", "leise"] :
    [spaet ? `+${spaet} Min.` : "pünktlich", spaet >= ticket.sammelnAb ? "rot" : "leise"];
  return el("button", { type: "button", className: "zug", onclick },
    el("span", { className: "uhr" }, `${uhr(z.abPlan)} – ${uhr(z.anPlan)}`),
    el("span", { className: "linie" }, z.linie), el("span", { className: `plus ${klasse}` }, text));
}

async function waehle(reise, zug) {
  const neu = { ...reise, gewaehlt: [...reise.gewaehlt, zug] };
  try {
    if (neu.gewaehlt.length < reise.orte.length - 1) await zeigeZuege(neu, zug.anPlan, zug.anPlan + 180);
    else await zeigeErgebnis(neu);
  } catch (e) {
    auswahl.replaceChildren(meldung(e.message, "fehler"));
  }
}

// --- Ergebnis und Bestätigung ---

const ueberschriften = { berechnet: "", ausfall: "Zugausfall", anschluss: "Anschluss verpasst", knapp: "Knapper Umstieg",
  unbekannt: "Ankunft unbekannt", geplant: "Noch nicht gefahren", laeuft: "Noch unterwegs" };

async function zeigeErgebnis(reise) {
  const z = reise.gewaehlt, ziel = z.at(-1), e = pruefe(z, jetzt());
  const zurueck = knopf("Andere Züge", starteSuche);
  const weg = el("p", { className: "leise" }, z.map((x) => `${uhr(x.abPlan)} ${x.zug}`).join(", dann "));
  const titel = e.art === "berechnet" ? (e.minuten ? `${e.minuten} Min. zu spät` : "Pünktlich") : ueberschriften[e.art];
  const kopf = el("h3", {}, titel), karte = el("div", { className: "karte" }, kopf, el("p", {}, e.text), weg);
  auswahl.replaceChildren(karte);
  fokussiere(kopf);
  if (e.art === "geplant" || e.art === "laeuft") return karte.append(zurueck);

  const fahrt = { von: z[0].von, nach: ziel.nach, abPlan: z[0].abPlan, anPlan: ziel.anPlan, art: e.art,
    zuege: z.map(({ zug, gattung, betreiber: b }) => ({ zug, gattung, betreiber: b })), istAb: z[0].ausfall ? null : z[0].abIst,
    grund: e.art === "berechnet" ? "" : e.text, verpasstIn: ["anschluss", "knapp"].includes(e.art) ? e.ort : null };

  if (e.art === "berechnet") {
    if (e.minuten < ticket.sammelnAb) {
      karte.append(el("p", {}, `Unter ${ticket.sammelnAb} Minuten zählt die Fahrt nicht.`));
    } else {
      karte.append(el("p", { className: "frage" }, "Bist du so gefahren?"), screenshot(),
        knopf("Ja, übernehmen", () => uebernimm({ ...fahrt, ankunft: ziel.anIst, istZug: z.map((x) => x.zug).join(", ") }), "haupt"));
    }
    karte.append(el("details", {}, el("summary", {}, "Ich war zu einer anderen Zeit da"), ankunftsfeld(fahrt)), zurueck);
    return;
  }

  if (e.art === "ausfall") {
    karte.append(el("p", { className: "leise" }, "War der Ausfall vorher angekündigt, etwa wegen Bauarbeiten, kann die DB ablehnen."));
  }
  karte.append(el("p", { className: "frage" }, `Wann bist du in ${ziel.nach} angekommen?`));
  if (e.ort) {
    // Züge, mit denen es weitergegangen sein kann. Ein Tipp genügt, geraten wird nichts.
    const spaeter = (await zuege(e.ort, ziel.nach, e.ab - 90, e.ab + 300)).zuege
      .filter((x) => !x.ausfall && !x.vorlaeufig && x.anIst != null &&
        (x.lauf === ziel.lauf ? e.art === "knapp" : (x.abIst ?? x.abPlan) >= e.ab))
      .sort((a, b) => a.anIst - b.anIst).slice(0, 4);
    const davor = z.slice(0, z.findIndex((x) => x.von === e.ort)).map((x) => x.zug);
    if (spaeter.length) {
      karte.append(el("div", { className: "chips" }, spaeter.map((x) => knopf(
        `${uhr(x.anIst)} mit ${x.linie} um ${uhr(x.abIst ?? x.abPlan)}`,
        () => uebernimm({ ...fahrt, verpasstIn: x.lauf === ziel.lauf ? null : fahrt.verpasstIn, ankunft: x.anIst,
          art: x.lauf === ziel.lauf ? "berechnet" : fahrt.art, grund: x.lauf === ziel.lauf ? "" : fahrt.grund,
          istAb: davor.length ? fahrt.istAb : x.abIst, istZug: [...davor, x.zug].join(", ") })))));
    }
  }
  karte.append(screenshot(), ankunftsfeld(fahrt), zurueck);
}

const screenshot = () => el("label", { className: "datei" }, "Screenshot der Verspätung ", el("small", {}, "(freiwillig)"),
  el("input", { type: "file", id: "bild", accept: ".pdf,.png,.jpg,.jpeg" }));

function ankunftsfeld(fahrt) {
  const feld = el("input", { type: "time", required: true });
  return el("form", { className: "zeile", onsubmit: (ev) => {
    ev.preventDefault();
    uebernimm({ ...fahrt, ankunft: nachZeit(fahrt.abPlan, feld.value), selbst: true });
  } }, el("label", {}, "Ankunft ", feld), el("button", { className: "haupt" }, "Übernehmen"));
}

/** Erster Zeitpunkt mit dieser Uhrzeit ab der Abfahrt, also auch nach Mitternacht. */
function nachZeit(ab, zeit) {
  const n = ausText(`${tagVon(ab)}T${zeit}`);
  return n >= ab ? n : n + TAG;
}

function zeigeSelbst(reise) {
  const feld = (name, text, type = "time") => el("label", {}, text, " ", el("input", { name, type, required: true }));
  const von = reise.orte[0], nach = reise.orte.at(-1);
  auswahl.replaceChildren(el("form", { className: "karte", onsubmit: (ev) => {
    ev.preventDefault();
    const w = new FormData(ev.target), abPlan = ausText(`${reise.tag}T${w.get("ab")}`);
    uebernimm({ von, nach, abPlan, anPlan: nachZeit(abPlan, w.get("plan")), ankunft: nachZeit(abPlan, w.get("ist")), art: "berechnet",
      zuege: w.get("zug").split(",").map((t) => ({ zug: t.trim() })).filter((t) => t.zug), istAb: null, istZug: null, grund: "", selbst: true });
  } }, el("h3", {}, strecke(von, nach), `, ${datum(reise.tag)}`),
  el("p", { className: "leise" }, "Ohne Zugdaten zählen nur deine Angaben. Ein Screenshot hilft dann als Nachweis."),
  el("div", { className: "raster" }, feld("zug", "Zug, z. B. RB25", "text"), feld("ab", "Abfahrt laut Plan"),
    feld("plan", "Ankunft laut Plan"), feld("ist", "Tatsächliche Ankunft")),
  screenshot(), el("button", { className: "haupt" }, "Übernehmen")));
  fokussiere(auswahl.querySelector("h3"));
}

const zugKennung = (f) => f.zuege.map((z) => `${tagVon(f.abPlan)} ${z.zug}`);

async function uebernimm(fahrt) {
  const fehler = (text) => { auswahl.querySelector(".meldung")?.remove(); auswahl.append(meldung(text, "fehler")); };
  fahrt.minuten = Math.max(0, minuten(fahrt.anPlan, fahrt.ankunft));
  if (fahrt.ankunft > jetzt()) return fehler("Diese Ankunft liegt in der Zukunft.");
  if (fahrt.minuten < ticket.sammelnAb) return fehler(`Das sind ${fahrt.minuten} Min. Verspätung. Erst ab ${ticket.sammelnAb} zählt die Fahrt.`);
  const kennung = zugKennung(fahrt);
  const doppelt = zustand.fahrten.find((f) => (f.abPlan === fahrt.abPlan && f.von === fahrt.von) ||
    zugKennung(f).some((k) => kennung.includes(k)));
  if (doppelt) return fehler(`Diese Fahrt hast du schon: ${doppelt.von} → ${doppelt.nach} am ${datum(tagVon(doppelt.abPlan))}.`);
  const bild = $("#bild")?.files[0];
  fahrt.id = crypto.randomUUID();
  try {
    if (bild) {
      pruefeDatei(bild);
      await merkeDatei(`bild-${fahrt.id}`, bild);
      fahrt.bild = true;
    }
  } catch (e) {
    return fehler(e.message);
  }
  zustand.fahrten.push(fahrt);
  merke();
  auswahl.replaceChildren(meldung(`Gespeichert: ${fahrt.minuten} Min. Verspätung am ${datum(tagVon(fahrt.abPlan))}.`, "gut"));
  fokussiere(auswahl.firstChild);
}

function pruefeDatei(datei) {
  if (!ENDUNGEN.test(datei.name)) throw new Error("Bitte ein PDF, PNG oder JPG auswählen.");
  if (datei.size > MAX_ANHANG) throw new Error("Die Datei ist größer als 5 MB.");
}

// --- Gesammelt ---

const monatVon = (f) => ticket.zeitraum(tagVon(f.abPlan));
const fahrtenVon = (a) => zustand.fahrten.filter((f) => a.fahrten.includes(f.id)).sort((x, y) => x.abPlan - y.abPlan);
const antragVon = (f) => zustand.antraege.find((a) => a.fahrten.includes(f.id));
const preis = (monat) => zustand.person.preis || ticket.preis(monat);

function zeigeStand() {
  const monate = [...new Set(zustand.fahrten.map(monatVon))].sort().reverse();
  const gemeinsam = zustand.antraege.filter((a) => a.monate.length > 1).map((a) =>
    el("article", { className: "monat" }, el("h3", {}, a.monate.map(monatsname).join(" + ")), zeigeAntrag(a, fahrtenVon(a))));
  $("#stand").replaceChildren(...(monate.length ? [...zeigeReste(monate), ...gemeinsam, ...monate.map(zeigeMonat).filter(Boolean)] :
    [el("p", { className: "leise" }, `Noch nichts gesammelt. Ausgezahlt wird ab drei Fällen zu je ${euro(ticket.pauschale)} im selben Monat.`)]));
  $("#person-stand").textContent = personFehlt().length ? "" : "vollständig";
}

function zeigeMonat(monat) {
  const frei = freie(monat), antraege = zustand.antraege.filter((a) => a.monate.length === 1 && a.monate[0] === monat);
  if (!frei.length && !antraege.length) return null;       // steckt ganz in einem gemeinsamen Antrag
  const box = el("article", { className: "monat" }, el("h3", {}, monatsname(monat)));
  if (frei.length) box.append(...zeigeOffene(monat, frei));
  for (const a of antraege) box.append(zeigeAntrag(a, fahrtenVon(a)));
  return box;
}

const fahrtzeile = (f, mitLoeschen) => el("li", {},
  el("span", { className: "uhr" }, datum(tagVon(f.abPlan)).slice(0, 6)),
  el("span", { className: "strecke-text" }, strecke(f.von, f.nach), f.bild && el("small", {}, " mit Screenshot")),
  el("span", { className: "plus rot" }, `+${f.minuten} Min.`),
  mitLoeschen && el("button", { type: "button", className: "weg", "aria-label": `Fahrt am ${datum(tagVon(f.abPlan))} löschen`, onclick: async () => {
    if (!confirm(`Fahrt ${f.von} → ${f.nach} löschen?`)) return;
    zustand.fahrten = zustand.fahrten.filter((x) => x !== f);
    merke();
    if (f.bild) await loescheDatei(`bild-${f.id}`);
  } }, "×"));

const freie = (monat) => zustand.fahrten.filter((f) => monatVon(f) === monat && !antragVon(f)).sort((a, b) => a.abPlan - b.abPlan);

/** Fertige Monate, die allein nicht reichen. Zusammen können sie über die Grenze kommen. */
function zeigeReste(monate) {
  const heute = tagVon(jetzt());
  const reste = monate.toReversed().filter((m) => preis(m) && heute >= ticket.einreichbarAb(m))
    .map((monat) => ({ monat, fahrten: freie(monat) }))
    .filter((r) => r.fahrten.length && heute <= letzterTag(tagVon(r.fahrten[0].abPlan)))
    .map((r) => ({ ...r, b: rechne(r.monat, r.fahrten) }))
    .filter((r) => r.b.betrag > 0 && !r.b.eventuellAuszahlbar);
  if (reste.length < 2) return [];
  const summe = reste.reduce((s, r) => s + r.b.betrag, 0);
  const box = el("article", { className: "monat" }, el("h3", {}, "Übrig aus früheren Monaten"), el("p", { className: "betrag" }, euro(summe)),
    el("p", { className: "leise" }, `${reste.map((r) => `${monatsname(r.monat)}: ${euro(r.b.betrag)}`).join(", ")}.`));
  if (summe > ticket.grenze) {
    box.append(el("p", {}, "Allein reicht keiner dieser Monate, zusammen schon. Ob die DB Monate zusammenrechnet, regelt der Tarif nicht. Du kannst es versuchen, sie kann aber ablehnen."),
      knopf("Gemeinsam beantragen", () => erstelle(reste), "haupt"));
  } else box.append(el("p", { className: "leise" }, `Auch zusammen noch nicht über ${euro(ticket.grenze)}.`));
  return [box];
}

/** Zeigt, wie viele Fälle noch fehlen und wie man sie erreicht. */
function zeigeFortschritt(fahrten) {
  const { hat, noetig, angefangen, einheit } = ticket.fortschritt(fahrten.map((f) => f.minuten));
  const offen = noetig - hat, rest = einheit - angefangen;
  const text = offen === 1
    ? `${hat} von ${noetig} Fällen. Es fehlt noch eine Fahrt ab ${einheit} Min. oder ${rest} Min. aus Fahrten ab ${ticket.sammelnAb} Min.`
    : `${hat} von ${noetig} Fällen. Ein Fall ist eine Fahrt ab ${einheit} Min., Fahrten ab ${ticket.sammelnAb} Min. werden dafür addiert` +
      (angefangen ? ` (gerade ${angefangen} von ${einheit}).` : ".");
  return [el("progress", { max: noetig, value: hat + angefangen / einheit, "aria-label": "Fortschritt bis zur Auszahlung" }), el("p", {}, text)];
}

function rechne(monat, fahrten) {
  const schon = zustand.antraege.filter((a) => a.status !== "abgelehnt").reduce((s, a) => s + (a.anteile[monat] ?? 0), 0);
  return ticket.bewerte(fahrten.map((f) => f.minuten), preis(monat), schon);
}

function zeigeOffene(monat, fahrten) {
  const liste = el("ul", { className: "fahrten" }, fahrten.map((f) => fahrtzeile(f, true)));
  if (!preis(monat)) return [liste, meldung("Für diesen Monat ist kein Ticketpreis hinterlegt. Trag ihn unter „Meine Daten“ ein.", "fehler")];
  const b = rechne(monat, fahrten), heute = tagVon(jetzt());
  const aelteste = tagVon(fahrten[0].abPlan), frist = letzterTag(aelteste), ab = ticket.einreichbarAb(monat);
  const teile = [el("p", { className: "betrag" }, euro(b.betrag)), liste];
  if (b.kleineMinuten && b.auszahlbar) teile.push(el("p", { className: "leise" }, `Fahrten von 20 bis 59 Minuten werden addiert: zusammen ${b.kleineMinuten} Min., je volle 60 zählen ${euro(ticket.pauschale)}.`));
  if (b.eventuell > b.betrag) teile.push(el("p", { className: "leise" }, `Eventuell ${euro(b.eventuell)}, falls die DB alle Minuten zusammenrechnet.`));
  if (heute > frist) return [...teile, meldung(`Die Frist ist am ${datum(frist)} abgelaufen.`, "fehler")];
  if (heute >= warnungAb(aelteste)) teile.push(meldung(`Die älteste Fahrt ist über 3 Monate her. Spätestens am ${datum(frist)} einreichen.`, "warnung"));
  if (!b.eventuellAuszahlbar) {
    if (heute < ab) teile.push(...zeigeFortschritt(fahrten));
    else teile.push(meldung(`Der Monat ist vorbei und reicht allein nicht: Ausgezahlt wird erst über ${euro(ticket.grenze)}. ` +
      `Die Fahrten bleiben bis zum ${datum(frist)} liegen, falls ein weiterer Monat dazukommt.`));
  }
  else if (heute < ab) teile.push(meldung(`Reicht für eine Auszahlung. Einreichen kannst du ab dem ${datum(ab)}.`, "gut"));
  else teile.push(knopf("Antrag erstellen", () => erstelle([{ monat, fahrten, b }]), "haupt"),
    el("p", { className: "leise" }, `Frist: ${datum(frist)}`));
  return teile;
}

const STATUS = { Entwurf: "Entwurf", gesendet: "Gesendet", bezahlt: "Bezahlt", abgelehnt: "Abgelehnt" };

function zeigeAntrag(a, fahrten) {
  const setze = (status) => () => { a.status = status; a.am = tagVon(jetzt()); merke(); };
  const box = el("div", { className: "antrag" },
    el("p", {}, el("strong", {}, `Antrag über ${euro(a.betrag)}: ${STATUS[a.status]}`), a.status === "Entwurf" ? "" : ` am ${datum(a.am)}`),
    el("ul", { className: "fahrten" }, fahrten.map((f) => fahrtzeile(f, false))));
  if (a.status === "Entwurf") {
    const fremd = [...new Set(fahrten.flatMap((f) => f.zuege).map(betreiber).filter((x) => !x.dabei).map((x) => x.name ?? "unbekanntes Unternehmen"))];
    box.append(el("ol", {},
      el("li", {}, "Entwurf herunterladen, im Mailprogramm öffnen, prüfen und absenden. ",
        knopf("E-Mail-Entwurf (.eml)", (ev) => ladeHerunter(a, fahrten, "eml", ev.target), "haupt"),
        el("br"), el("small", {}, "Öffnet dein Programm ihn nur zum Lesen, wähle dort „Als neu bearbeiten“.")),
      el("li", {}, "Oder du schreibst im Browser, etwa mit Gmail: PDF laden und mit Ticket und Screenshots selbst anhängen. ",
        knopf("PDF herunterladen", (ev) => ladeHerunter(a, fahrten, "pdf", ev.target)), " ",
        el("a", { className: "still knopf", href: `mailto:${EMPFAENGER}?subject=${encodeURIComponent(BETREFF)}&body=${encodeURIComponent(mailtext({ ...a, fahrten }, personFuerAntrag()))}` }, "Mail öffnen"))),
      ...(fremd.length ? [el("p", { className: "leise" }, `Nicht auf der Teilnehmerliste der DB: ${fremd.join(", ")}. Das Servicecenter leitet den Antrag laut DB weiter.`)] : []),
      el("p", { className: "leise" }, "Bei Naturkatastrophen, Personen im Gleis oder Polizeieinsätzen darf die DB ablehnen. Beantragen kannst du trotzdem."),
      el("div", { className: "zeile" }, knopf("Ist abgeschickt", setze("gesendet"), "haupt"),
        knopf("Entwurf verwerfen", () => { zustand.antraege = zustand.antraege.filter((x) => x !== a); merke(); })));
  } else if (a.status === "gesendet") {
    box.append(el("div", { className: "zeile" }, knopf("Geld ist da", setze("bezahlt")), knopf("Wurde abgelehnt", setze("abgelehnt"))));
  }
  return box;
}

// --- Antrag ---

const PFLICHT = { vorname: "Vorname", nachname: "Nachname", strasse: "Straße", hausnummer: "Nr.", plz: "PLZ", ort: "Ort",
  email: "E-Mail", iban: "IBAN", ticketnummer: "Ticketnummer", ticket: "Ticket als Datei" };
const personFehlt = () => Object.keys(PFLICHT).filter((k) => !zustand.person[k]).map((k) => PFLICHT[k]);
const personFuerAntrag = () => ({ ...zustand.person, bic: "", telefon: "", ticketname: ticket.name, heute: tagVon(jetzt()) });

/** teile: [{monat, fahrten, b}], mehrere Monate nur beim gemeinsamen Antrag */
function erstelle(teile) {
  const fehlt = personFehlt();
  if (fehlt.length) {
    $("#person-box").open = true;
    $("#person-meldung").replaceChildren(meldung(`Für den Antrag fehlt noch: ${fehlt.join(", ")}.`, "fehler"));
    fokussiere([...person.elements].find((x) => x.required && !x.value));
    return;
  }
  zustand.antraege.push({ id: crypto.randomUUID(), status: "Entwurf", am: tagVon(jetzt()),
    monate: teile.map((t) => t.monat), anteile: Object.fromEntries(teile.map((t) => [t.monat, t.b.betrag])),
    betrag: teile.reduce((s, t) => s + t.b.betrag, 0), fahrten: teile.flatMap((t) => t.fahrten.map((f) => f.id)) });
  merke();
  sage("Antrag ist erstellt.");
}

async function ladeHerunter(a, fahrten, art, taste) {
  taste.disabled = true;
  try {
    const person = personFuerAntrag();
    const antrag = { ...a, fahrten, preise: Object.fromEntries(a.monate.map((m) => [m, preis(m)])) };
    const pdf = await erstellePdf(antrag, person), name = `Antrag_Fahrgastrechte_${a.monate.join("_")}`;
    if (art === "pdf") return speichereDatei(`${name}.pdf`, "application/pdf", pdf);
    const anhaenge = [{ name: `${name}.pdf`, typ: "application/pdf", bytes: pdf }];
    const ticketDatei = await holeDatei("ticket");
    if (!ticketDatei) throw new Error("Die Ticketdatei fehlt. Bitte unter „Meine Daten“ neu auswählen.");
    anhaenge.push({ ...ticketDatei, name: `Ticket.${ticketDatei.name.split(".").pop()}` });
    for (const f of fahrten.filter((x) => x.bild)) {
      const bild = await holeDatei(`bild-${f.id}`);
      if (bild) anhaenge.push({ ...bild, name: `Screenshot_${tagVon(f.abPlan)}_${uhr(f.abPlan).replace(":", "")}.${bild.name.split(".").pop()}` });
    }
    speichereDatei(`${name}.eml`, "message/rfc822", eml(antrag, person, anhaenge));
  } catch (e) {
    taste.parentElement.append(meldung(e.message, "fehler"));
  } finally {
    taste.disabled = false;
  }
}

function speichereDatei(name, type, inhalt) {
  const url = URL.createObjectURL(new Blob([inhalt], { type }));
  el("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// --- Meine Daten ---

const person = $("#person");

function zeigePerson() {
  const p = zustand.person;
  for (const feld of person.elements) {
    if (!feld.name || feld.type === "file") continue;
    if (feld.type === "checkbox") feld.checked = Boolean(p[feld.name]);
    else feld.value = feld.name === "preis" ? (p.preis ? (p.preis / 100).toFixed(2).replace(".", ",") : "") : p[feld.name] ?? "";
  }
  person.elements.ticket.required = !p.ticket;
}

person.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const w = Object.fromEntries(new FormData(person)), melde = (t, art) => $("#person-meldung").replaceChildren(meldung(t, art));
  const { ticket: datei, preis: preisText, ...rest } = w;
  for (const k in rest) rest[k] = rest[k].trim();
  const falsch = (name, text) => {
    person.elements[name].setAttribute("aria-invalid", "true");
    fokussiere(person.elements[name]);
    return melde(text, "fehler");
  };
  for (const name of ["iban", "preis"]) person.elements[name].removeAttribute("aria-invalid");
  if (!ibanGueltig(rest.iban)) return falsch("iban", "Die IBAN stimmt nicht. Bitte prüfe die Ziffern.");
  const cent = preisText.trim() ? Math.round(Number(preisText.trim().replace(",", ".")) * 100) : null;
  if (cent !== null && !(cent > 0 && cent < 100000)) return falsch("preis", "Der Monatspreis ist keine gültige Zahl.");
  try {
    if (datei.size) {
      pruefeDatei(datei);
      await merkeDatei("ticket", datei);
    }
  } catch (e) {
    return melde(e.message, "fehler");
  }
  rest.iban = rest.iban.replace(/\s/g, "").toUpperCase().replace(/(.{4})(?=.)/g, "$1 ");
  zustand.person = { ...rest, weitergabe: person.elements.weitergabe.checked, preis: cent, ticket: datei.size ? datei.name : zustand.person.ticket };
  merke();
  zeigePerson();
  melde("Gespeichert.", "gut");
});

// --- Sichern ---

$("#sichern").addEventListener("click", () => {
  const { fahrten, antraege } = zustand;
  speichereDatei(`bahn-sicherung-${tagVon(jetzt())}.json`, "application/json", JSON.stringify({ version: 1, fahrten, antraege }, null, 1));
});
$("#einlesen").addEventListener("change", async (ev) => {
  const melde = (t, art) => $("#sichern-meldung").replaceChildren(meldung(t, art));
  try {
    const daten = JSON.parse(await ev.target.files[0].text());
    const gut = daten.version === 1 && Array.isArray(daten.antraege) && Array.isArray(daten.fahrten) &&
      daten.fahrten.every((f) => f.id && f.von && f.nach && Array.isArray(f.zuege) && [f.abPlan, f.anPlan, f.ankunft, f.minuten].every(Number.isFinite)) &&
      daten.antraege.every((a) => STATUS[a.status] && Array.isArray(a.monate) && Array.isArray(a.fahrten) && a.anteile && Number.isFinite(a.betrag));
    if (!gut) throw new Error();
    if (zustand.fahrten.length && !confirm("Die Sicherung ersetzt deine jetzigen Fahrten und Anträge. Fortfahren?")) return;
    Object.assign(zustand, { fahrten: daten.fahrten.map((f) => ({ ...f, bild: false })), antraege: daten.antraege });
    merke();
    melde(`Fahrten eingelesen: ${daten.fahrten.length}. Screenshots sind nicht Teil der Sicherung.`, "gut");
  } catch {
    melde("Diese Datei ist keine gültige Sicherung.", "fehler");
  } finally {
    ev.target.value = "";
  }
});
$("#alles-weg").addEventListener("click", async () => {
  if (!confirm("Alle Fahrten, Anträge und persönlichen Daten aus diesem Browser löschen?")) return;
  await loescheAlles();
  zustand = lade();
  zeigePerson();
  zeigeStand();
  $("#sichern-meldung").replaceChildren(meldung("Alles gelöscht.", "gut"));
});

// --- Start ---

suche.addEventListener("input", vorschlagen);
suche.addEventListener("submit", (ev) => { ev.preventDefault(); starteSuche(); });
$("#umstieg").addEventListener("click", () => umstiegsfeld().querySelector("input").focus());
$("#tauschen").addEventListener("click", () => {
  const { von, nach } = suche.elements;
  [von.value, nach.value] = [nach.value, von.value];
});
suche.elements.tag.max = tagVon(jetzt());
suche.elements.tag.value = tagVon(jetzt() - TAG);
suche.elements.von.value = zustand.strecke.von ?? "";
suche.elements.nach.value = zustand.strecke.nach ?? "";
(zustand.strecke.via ?? []).forEach(umstiegsfeld);
zeigePerson();
zeigeStand();
