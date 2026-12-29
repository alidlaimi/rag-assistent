// Anbindung an die REST-API (über den Vite-Server bzw. nginx, siehe vite.config.ts).

export type Benutzer = "studentin" | "mitarbeiter";

export const BENUTZER: Record<Benutzer, string> = {
  studentin: "Studentin",
  mitarbeiter: "Mitarbeiter",
};

export interface Quelle {
  nr: number;
  titel: string;
  seite: number;
  url: string; // leer bei erfundenen internen Testdokumenten
  score: number;
  zitiert: boolean;
  auszug: string;
}

export interface Werkzeug {
  name: string;
  ergebnis: string;
  fehler: boolean;
}

export interface Antwort {
  frage: string;
  antwort: string;
  gefunden: boolean;
  quellen: Quelle[];
  werkzeuge: Werkzeug[];
  entwurf: string | null;
  ungueltige_zitate: number[];
  warnungen: string[]; // Hinweise der Ausgabeprüfung in der API
  personendaten: string[];
  modell: string;
  input_tokens: number;
  output_tokens: number;
  dauer_s: number;
}

/** Stellt eine Frage als Testbenutzer. Welche Gruppen dazu gehören, entscheidet die API. */
export async function fragen(benutzer: Benutzer, frage: string): Promise<Antwort> {
  const r = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Testbenutzer": benutzer },
    body: JSON.stringify({ frage, agent: true }),
  });
  if (!r.ok) {
    if (r.status === 401) {
      throw new Error("Anmeldung abgelehnt. Stehen die TOKEN_-Zeilen in der .env?");
    }
    const daten = await r.json().catch(() => ({}));
    throw new Error(daten.detail ?? `Die API antwortet mit Fehler ${r.status}.`);
  }
  return r.json();
}
