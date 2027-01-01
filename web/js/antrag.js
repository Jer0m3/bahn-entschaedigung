// Füllt das EU-Formular (Durchführungsverordnung (EU) 2024/949) und baut den E-Mail-Entwurf.
// Alles passiert im Browser, es wird nichts verschickt.
import { datum, euro, tagVon, uhr } from "./rechnen.js";

export const EMPFAENGER = "EUAntragFGR@deutschebahn.com";
export const BETREFF = "Fahrgastrechte: EU-Antragsformular";
const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
  "Oktober", "November", "Dezember"];
export const monatsname = (m) => `${MONATE[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;

const monatVon = (f) => tagVon(f.abPlan).slice(0, 7);
const aufzaehlung = (liste) => liste.length > 1 ? `${liste.slice(0, -1).join(", ")} und ${liste.at(-1)}` : liste[0];
const monatsliste = (antrag) => aufzaehlung(antrag.monate.map(monatsname));

// --- Betreiber ---
// „Dabei“ heißt: steht auf der Teilnehmerliste des Servicecenters Fahrgastrechte vom 14.01.2026.

const DABEI = {
  AG: "agilis Verkehrsgesellschaft", AKN: "AKN Eisenbahn", AVG: "Albtal-Verkehrsgesellschaft", ARV: "Arverio",
  CAN: "cantus Verkehrsgesellschaft", CB: "City-Bahn Chemnitz", EVB: "Eisenbahnen und Verkehrsbetriebe Elbe-Weser",
  EB: "Erfurter Bahn", EBX: "Erfurter Bahn", ERX: "erixx", ERB: "eurobahn", FEG: "Freiberger Eisenbahn",
  HLB: "HLB Hessenbahn", ME: "metronom Eisenbahngesellschaft", NX: "National Express Rail",
  NEB: "NEB Betriebsgesellschaft", NBE: "nordbahn Eisenbahngesellschaft", NEG: "Norddeutsche Eisenbahngesellschaft Niebüll",
  OE: "Ostdeutsche Eisenbahn (ODEG)", PRE: "Pressnitztalbahn", SAB: "Schwäbische Albbahn", SBB: "SBB GmbH",
  STB: "Süd-Thüringen-Bahn", STX: "Süd-Thüringen-Bahn", SWE: "SWEG Südwestdeutsche Landesverkehrs-GmbH",
  VLX: "vlexx", WEG: "Württembergische Eisenbahn-Gesellschaft",
  ...Object.fromEntries(["ALX", "VBG", "VX", "TLX", "OPB", "OPX", "TL", "RBG", "WBA", "BLB"].map((k) => [k, "Die Länderbahn"])),
};
const ANDERE = { ABR: "Abellio", BRB: "Bayerische Regiobahn", MRB: "Mitteldeutsche Regiobahn", NWB: "NordWestBahn",
  RT: "RegioTram", TR: "trans regio", VIA: "VIAS", WFB: "WestfalenBahn" };

export function betreiber({ gattung = "", betreiber: code = "" }) {
  const g = gattung.toUpperCase();
  if (DABEI[g]) return { name: DABEI[g], dabei: true };
  if (ANDERE[g]) return { name: ANDERE[g], dabei: false };
  if (code === "08") return { name: "S-Bahn Berlin GmbH", dabei: true };
  if (code === "0S") return { name: "S-Bahn Hamburg GmbH", dabei: true };
  if (/^80.{2,}/.test(code)) return { name: "DB Regio AG", dabei: true };
  return { name: null, dabei: false };
}

// --- PDF ---

let bibliothek;
function pdfLib() {
  bibliothek ??= new Promise((ok, fehler) => {
    const s = document.createElement("script");
    s.src = new URL("../extern/pdf-lib.min.js", import.meta.url);
    s.onload = () => ok(window.PDFLib);
    s.onerror = () => { bibliothek = null; fehler(new Error("Das PDF-Werkzeug konnte nicht geladen werden.")); };
    document.head.append(s);
  });
  return bibliothek;
}

const ERSATZ = { ł: "l", Ł: "L", đ: "d", "→": "-" };

/** Zeichen, die die PDF-Standardschrift nicht kennt, auf den Grundbuchstaben zurückführen. */
function druckbar(text, schrift) {
  return [...String(text ?? "")].map((z) => {
    for (const versuch of [z, ERSATZ[z], z.normalize("NFD")[0]]) {
      try { if (versuch) { schrift.encodeText(versuch); return versuch; } } catch { /* nächster Versuch */ }
    }
    return "?";
  }).join("");
}

export function formularwerte(f, person, preis, anzahl) {
  const firmen = [...new Set(f.zuege.map((z) => betreiber(z).name).filter(Boolean))];
  const geplant = f.zuege.map((z) => z.zug).join(", ");
  const text = {
    "Nome dell'impresa ferroviaria 1": firmen.join(", ") || "siehe Zugnummer",
    "Viaggio previsto 1": datum(tagVon(f.abPlan)).replaceAll(".", "/"),
    "Viaggio previsto 2": f.von,
    "Viaggio previsto 3": f.nach,
    "Viaggio previsto 4": uhr(f.abPlan),
    "Scheduled journey 5": uhr(f.anPlan),
    "Viaggio previsto 6": geplant,
    "Viaggio previsto 7": person.ticketnummer,
    "Viaggio previsto 8": `${euro(preis)} (Monatspreis ${person.ticketname})`.replace("€", "EUR"),
    "Viaggio effettivo 1": datum(tagVon(f.ankunft)).replaceAll(".", "/"),
    "Viaggio effettivo 2": f.istAb ? uhr(f.istAb) : "",
    "Viaggio effettivo 3": uhr(f.ankunft),
    "Viaggio effettivo 4": f.istZug ?? "",
    "Viaggio effettivo 5": f.verpasstIn ?? "",
    "Nome 1": person.vorname, "Nome 2": person.nachname,
    "Indirizzo 6": person.strasse, "Indirizzo 2": person.hausnummer, "Indirizzo 3": "Deutschland",
    "Indirizzo 4": person.plz, "Indirizzo 5": person.ort,
    "Dati di contatto 1": person.email, "Dati di contatto 2": person.telefon,
    "Estremi del pagamento 1": person.iban, "Estremi del pagamento 2": person.bic,
    "Estremi del pagamento 4": `${person.vorname} ${person.nachname}`,
    "Informazioni supplementari 1":
      `${person.ticketname} (Zeitkarte, 2. Klasse), Geltungsmonat ${monatsname(monatVon(f))}.\n` +
      `Verspätung am Zielbahnhof: ${f.minuten} Minuten.\n` +
      (f.grund ? `${f.grund}\n` : "") +
      (anzahl > 1 ? `Teil eines Sammelantrags mit ${anzahl} Fahrten, siehe Übersicht auf der ersten Seite.` : ""),
    "Informazioni 1": datum(person.heute).replaceAll(".", "/"),
    "Informazioni 2": person.ort,
    "Informazioni 3": `${person.vorname} ${person.nachname}`,
  };
  const kreuze = [
    "Motivi della richiesta 1",
    f.art === "ausfall" && "Motivi della richiesta 2",
    f.verpasstIn && "Motivi della richiesta 3",
    "Specificare la richiesta/le richieste 2",            // Entschädigung …
    "Selezionare una delle 3 opzioni 3",                  // … für Inhaber einer Zeitfahrkarte
    "Forma di pagamento preferita 1",                     // Geld
    `Regolamento generale sulla protezione dei dati ${person.weitergabe ? 1 : 2}`,
  ].filter(Boolean);
  return { text, kreuze };
}

async function fuelle(lib, vorlage, werte) {
  const pdf = await lib.PDFDocument.load(vorlage);
  const schrift = await pdf.embedFont(lib.StandardFonts.Helvetica);
  const formular = pdf.getForm();
  for (const [name, wert] of Object.entries(werte.text)) {
    if (!wert) continue;
    const feld = formular.getTextField(name), inhalt = druckbar(wert, schrift);
    feld.setText(feld.isMultiline() ? String(wert).split("\n").map((z) => druckbar(z, schrift)).join("\n") : inhalt);
    const breite = feld.acroField.getWidgets()[0].getRectangle().width - 6;
    let groesse = 10;
    while (!feld.isMultiline() && groesse > 5 && schrift.widthOfTextAtSize(inhalt, groesse) > breite) groesse -= 0.5;
    feld.setFontSize(feld.isMultiline() ? 9 : groesse);
  }
  for (const name of werte.kreuze) formular.getCheckBox(name).check();
  formular.updateFieldAppearances(schrift);
  formular.flatten();
  return pdf;
}

async function uebersicht(lib, pdf, antrag, person) {
  const normal = await pdf.embedFont(lib.StandardFonts.Helvetica), fett = await pdf.embedFont(lib.StandardFonts.HelveticaBold);
  const spalten = [50, 112, 318, 372, 426, 470];
  let seite, y;
  const schreib = (text, x, schrift = normal, groesse = 9) =>
    seite.drawText(druckbar(text, schrift), { x, y, size: groesse, font: schrift });
  const kopf = () => {
    ["Datum", "Strecke und Züge", "Ank. Plan", "Ank. Ist", "Min.", "Grund"].forEach((t, i) => schreib(t, spalten[i], fett));
    y -= 6;
    seite.drawLine({ start: { x: 50, y }, end: { x: 545, y }, thickness: 0.7 });
    y -= 14;
  };
  const neueSeite = () => { seite = pdf.addPage([595.28, 841.89]); y = 785; };
  neueSeite();
  schreib("Sammelantrag Fahrgastrechte", 50, fett, 16); y -= 26;
  for (const zeile of [
    ...antrag.monate.map((m) => `${person.ticketname}, Geltungsmonat ${monatsname(m)}, Monatspreis ${euro(antrag.preise[m])}`),
    `Ticketnummer: ${person.ticketnummer}`,
    `${person.vorname} ${person.nachname}, ${person.strasse} ${person.hausnummer}, ${person.plz} ${person.ort}`,
    `Antrag vom ${datum(person.heute)}`]) { schreib(zeile, 50, normal, 10); y -= 15; }
  y -= 14;
  kopf();
  const gruende = { ausfall: "Zugausfall", anschluss: "Anschluss", knapp: "Anschluss" };
  const passend = (text, breite) => {
    while (text.length > 4 && normal.widthOfTextAtSize(druckbar(text, normal), 9) > breite) text = text.slice(0, -2);
    return text;
  };
  for (const f of antrag.fahrten) {
    if (y < 70) { neueSeite(); kopf(); }
    schreib(datum(tagVon(f.abPlan)), spalten[0]);
    schreib(passend(`${f.von} - ${f.nach}`, 200), spalten[1]);
    schreib(uhr(f.anPlan), spalten[2]); schreib(uhr(f.ankunft), spalten[3]);
    schreib(String(f.minuten), spalten[4], fett); schreib(gruende[f.art] ?? "Verspätung", spalten[5]);
    y -= 11;
    schreib(passend(`ab ${uhr(f.abPlan)}, ${f.zuege.map((z) => z.zug).join(", ")}`, 200), spalten[1], normal, 8);
    y -= 17;
  }
  if (y < 90) neueSeite();
  y -= 6;
  schreib(`Beantragt: ${euro(antrag.betrag)}`, 50, fett, 11); y -= 15;
  schreib("Berechnet nach Nr. 8 der Tarifbedingungen für Zeitkarten im Deutschlandtarif (Teil C).", 50); y -= 12;
  schreib("Auf den folgenden Seiten steht für jede Fahrt ein eigenes EU-Antragsformular.", 50);
}

export async function erstellePdf(antrag, person) {
  const [lib, antwort] = await Promise.all([pdfLib(), fetch(new URL("../formular/eu-antrag-de.pdf", import.meta.url))]);
  if (!antwort.ok) throw new Error("Das Antragsformular konnte nicht geladen werden.");
  const vorlage = await antwort.arrayBuffer();
  const gesamt = await lib.PDFDocument.create();
  gesamt.setTitle(`Sammelantrag Fahrgastrechte ${monatsliste(antrag)}`);
  await uebersicht(lib, gesamt, antrag, person);
  for (const f of antrag.fahrten) {
    const einzeln = await fuelle(lib, vorlage, formularwerte(f, person, antrag.preise[monatVon(f)], antrag.fahrten.length));
    for (const seite of await gesamt.copyPages(einzeln, einzeln.getPageIndices())) gesamt.addPage(seite);
  }
  return gesamt.save();
}

// --- E-Mail-Entwurf ---

export function mailtext(antrag, person) {
  const n = antrag.fahrten.length;
  return `Guten Tag,

anbei mein Antrag auf Entschädigung für ${n === 1 ? "eine Fahrt" : `${n} Fahrten`} mit dem ${person.ticketname} im ${monatsliste(antrag)}. Das PDF enthält eine Übersicht und für jede Fahrt ein ausgefülltes EU-Antragsformular. Mein Ticket liegt bei.
${antrag.monate.length > 1 ? "\nDie Fahrten verteilen sich auf mehrere Monate desselben Abonnements. Ich bitte darum, sie zusammen zu berücksichtigen.\n" : ""}
Bitte überweisen Sie den Betrag auf das im Formular angegebene Konto.

Mit freundlichen Grüßen
${person.vorname} ${person.nachname}
`;
}

function base64(bytes) {
  let binaer = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binaer += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binaer).replace(/.{76}/g, "$&\r\n");
}
const utf8 = (text) => new TextEncoder().encode(text);
const kopfwort = (text) => (/^[\x20-\x7e]*$/.test(text) ? text : `=?UTF-8?B?${btoa(String.fromCharCode(...utf8(text)))}?=`);
export const dateiname = (name) => name.normalize("NFD").replace(/[^\w.\- ]/g, "").trim() || "Anhang";

/** anhaenge: [{name, typ, bytes}]. „X-Unsent“ lässt Mailprogramme die Datei als Entwurf öffnen. */
export function eml(antrag, person, anhaenge) {
  const grenze = "=_bahn_" + crypto.randomUUID();
  const sauber = (t) => t.replace(/[\r\n]/g, " ").trim();
  const teile = [
    `Content-Type: text/plain; charset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\n${base64(utf8(mailtext(antrag, person)))}`,
    ...anhaenge.map((a) => `Content-Type: ${a.typ}; name="${dateiname(a.name)}"\r\n` +
      `Content-Disposition: attachment; filename="${dateiname(a.name)}"\r\nContent-Transfer-Encoding: base64\r\n\r\n${base64(a.bytes)}`)];
  return [
    `From: ${kopfwort(sauber(`${person.vorname} ${person.nachname}`))} <${sauber(person.email)}>`,
    `To: ${EMPFAENGER}`, `Subject: ${BETREFF}`, "X-Unsent: 1", "MIME-Version: 1.0",
    `Content-Type: multipart/mixed; boundary="${grenze}"`, "",
    ...teile.map((t) => `--${grenze}\r\n${t}`), `--${grenze}--`, ""].join("\r\n");
}
