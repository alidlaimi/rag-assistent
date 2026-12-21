import { useState } from "react";
import { AntwortAnzeige } from "./AntwortAnzeige";
import { BENUTZER, fragen, type Antwort, type Benutzer } from "./api";

type Zustand =
  | { art: "leer" }
  | { art: "laedt" }
  | { art: "fertig"; daten: Antwort }
  | { art: "fehler"; meldung: string };

const SPALTEN: Benutzer[] = ["studentin", "mitarbeiter"];
const VORSCHLAG = "Wie hoch ist das jährliche Budget für KI-Projekte?";

/** Dieselbe Frage, zwei Personen, beide Antworten nebeneinander. */
export function Vergleich() {
  const [frage, setFrage] = useState(VORSCHLAG);
  const [ergebnisse, setErgebnisse] = useState<Record<Benutzer, Zustand>>({
    studentin: { art: "leer" },
    mitarbeiter: { art: "leer" },
  });

  async function beideFragen(e: React.FormEvent) {
    e.preventDefault();
    if (frage.trim().length < 3) return;
    setErgebnisse({ studentin: { art: "laedt" }, mitarbeiter: { art: "laedt" } });
    // Beide Anfragen gleichzeitig; jede Spalte zeigt ihr Ergebnis, sobald es da ist
    await Promise.all(
      SPALTEN.map(async (b) => {
        let zustand: Zustand;
        try {
          zustand = { art: "fertig", daten: await fragen(b, frage) };
        } catch (fehler) {
          zustand = { art: "fehler", meldung: (fehler as Error).message };
        }
        setErgebnisse((vorher) => ({ ...vorher, [b]: zustand }));
      }),
    );
  }

  const laeuft = SPALTEN.some((b) => ergebnisse[b].art === "laedt");

  return (
    <section>
      <p className="erklaerung">
        Zwei Personen stellen dieselbe Frage. Gesucht wird nur in Dokumenten, die die
        jeweilige Person sehen darf – entschieden in der Datenbankabfrage, nicht im Prompt.
      </p>
      <form className="eingabe" onSubmit={beideFragen}>
        <label htmlFor="vergleich-frage">Frage</label>
        <input
          id="vergleich-frage"
          value={frage}
          onChange={(e) => setFrage(e.target.value)}
          maxLength={1000}
        />
        <button type="submit" disabled={laeuft}>
          Beide fragen
        </button>
      </form>
      <div className="spalten">
        {SPALTEN.map((b) => {
          const z = ergebnisse[b];
          return (
            <div key={b} className="spalte" data-testid={`spalte-${b}`}>
              <h2>{BENUTZER[b]}</h2>
              {z.art === "laedt" && <p className="laedt">Suche in den Dokumenten …</p>}
              {z.art === "fehler" && <p className="fehler">{z.meldung}</p>}
              {z.art === "fertig" && <AntwortAnzeige daten={z.daten} />}
            </div>
          );
        })}
      </div>
    </section>
  );
}
