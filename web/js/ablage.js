// Speichert alles nur im Browser: Fahrten und Angaben im localStorage, Dateien in IndexedDB.
const SCHLUESSEL = "bahn-entschaedigung";
const leer = () => ({ person: {}, fahrten: [], antraege: [], strecke: {} });

export function lade() {
  try {
    return { ...leer(), ...JSON.parse(localStorage.getItem(SCHLUESSEL) ?? "{}") };
  } catch {
    return leer();
  }
}
export const sichere = (zustand) => localStorage.setItem(SCHLUESSEL, JSON.stringify(zustand));

function dateien(modus, tu) {
  return new Promise((ok, fehler) => {
    const oeffnen = indexedDB.open(SCHLUESSEL, 1);
    oeffnen.onupgradeneeded = () => oeffnen.result.createObjectStore("dateien");
    oeffnen.onerror = () => fehler(oeffnen.error);
    oeffnen.onsuccess = () => {
      const vorgang = oeffnen.result.transaction("dateien", modus);
      const anfrage = tu(vorgang.objectStore("dateien"));
      vorgang.oncomplete = () => { oeffnen.result.close(); ok(anfrage.result); };
      vorgang.onerror = () => { oeffnen.result.close(); fehler(vorgang.error); };
    };
  });
}
export const merkeDatei = async (name, datei) => {
  const inhalt = { name: datei.name, typ: datei.type || "application/octet-stream", bytes: new Uint8Array(await datei.arrayBuffer()) };
  return dateien("readwrite", (s) => s.put(inhalt, name));
};
export const holeDatei = (name) => dateien("readonly", (s) => s.get(name));
export const loescheDatei = (name) => dateien("readwrite", (s) => s.delete(name));
export async function loescheAlles() {
  localStorage.removeItem(SCHLUESSEL);
  await dateien("readwrite", (s) => s.clear());
}
