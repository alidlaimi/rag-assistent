import { useState } from "react";
import { AntwortAnzeige } from "./AntwortAnzeige";
import { BENUTZER, fragen, type Antwort, type Benutzer } from "./api";

interface Eintrag {
  frage: string;
  daten?: Antwort;
  fehler?: string;
}

/** Normaler Chat als ein ausgewählter Testbenutzer. */
export function Chat() {
  const [benutzer, setBenutzer] = useState<Benutzer>("studentin");
  const [frage, setFrage] = useState("");
  const [verlauf, setVerlauf] = useState<Eintrag[]>([]);
  const [laeuft, setLaeuft] = useState(false);

  function wechseln(neu: Benutzer) {
    setBenutzer(neu);
    setVerlauf([]); // sonst stünden Antworten der anderen Person da
  }

  async function absenden(e: React.FormEvent) {
    e.preventDefault();
    const text = frage.trim();
    if (text.length < 3 || laeuft) return;
    setFrage("");
    setLaeuft(true);
    let eintrag: Eintrag;
    try {
      eintrag = { frage: text, daten: await fragen(benutzer, text) };
    } catch (fehler) {
      eintrag = { frage: text, fehler: (fehler as Error).message };
    }
    setVerlauf((vorher) => [...vorher, eintrag]);
    setLaeuft(false);
  }

  return (
    <section>
      <div className="anmeldung">
        <label htmlFor="benutzer">Angemeldet als</label>
        <select
          id="benutzer"
          value={benutzer}
          onChange={(e) => wechseln(e.target.value as Benutzer)}
        >
          {(Object.keys(BENUTZER) as Benutzer[]).map((b) => (
            <option key={b} value={b}>
              {BENUTZER[b]}
            </option>
          ))}
        </select>
      </div>
      <div className="verlauf">
        {verlauf.map((e, i) => (
          <div key={i} className="eintrag">
            <p className="frage">{e.frage}</p>
            {e.daten && <AntwortAnzeige daten={e.daten} />}
            {e.fehler && <p className="fehler">{e.fehler}</p>}
          </div>
        ))}
        {laeuft && <p className="laedt">Suche in den Dokumenten …</p>}
      </div>
      <form className="eingabe" onSubmit={absenden}>
        <label htmlFor="chat-frage">Frage</label>
        <input
          id="chat-frage"
          value={frage}
          onChange={(e) => setFrage(e.target.value)}
          placeholder="Ihre Frage …"
          maxLength={1000}
        />
        <button type="submit" disabled={laeuft}>
          Fragen
        </button>
      </form>
    </section>
  );
}
