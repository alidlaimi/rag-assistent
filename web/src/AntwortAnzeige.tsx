import type { Antwort } from "./api";

// Die Antwort kommt vom Sprachmodell und gilt als nicht vertrauenswürdig: Sie wird nur als
// reiner Text ausgegeben, nie als HTML oder Markdown (kein dangerouslySetInnerHTML).
/** Eine Antwort mit Hinweis auf entfernte Personendaten, Fristberechnung und Quellen. */
export function AntwortAnzeige({ daten }: { daten: Antwort }) {
  const zitiert = daten.quellen.filter((q) => q.zitiert);
  const frist = daten.werkzeuge.find((w) => w.name === "frist_berechnen");

  return (
    <div className="antwort" data-testid="antwort">
      {daten.personendaten.length > 0 && (
        <p className="hinweis">
          🔒 Personendaten erkannt und vor der Verarbeitung entfernt:{" "}
          {daten.personendaten.join(", ")}. Bitte keine Personendaten eingeben.
        </p>
      )}

      <p className="text">{daten.antwort}</p>

      {daten.warnungen.length > 0 && (
        <div className="warnung" role="alert">
          {daten.warnungen.map((w) => (
            <p key={w}>⚠️ {w}</p>
          ))}
        </div>
      )}

      {frist && (
        <details open>
          <summary>🗓️ Fristberechnung (VRG § 11)</summary>
          <pre>{frist.ergebnis}</pre>
        </details>
      )}

      {daten.entwurf && (
        <details open>
          <summary>✉️ Gesuchsentwurf</summary>
          <pre>{daten.entwurf}</pre>
        </details>
      )}

      {zitiert.length > 0 && (
        <details className="quellen" open>
          <summary>📚 Quellen ({zitiert.length})</summary>
          <ul>
            {zitiert.map((q) => (
              <li key={q.nr}>
                <strong>[{q.nr}]</strong>{" "}
                {q.url ? (
                  <a href={q.url} target="_blank" rel="noreferrer">
                    {q.titel}, Seite {q.seite}
                  </a>
                ) : (
                  <span>
                    {q.titel}, Seite {q.seite}
                  </span>
                )}
                <div className="auszug">{q.auszug.slice(0, 300)}…</div>
              </li>
            ))}
          </ul>
        </details>
      )}

      <p className="fuss">
        {daten.modell
          ? `${daten.modell} · ${daten.dauer_s} s`
          : `Kein Modellaufruf – nichts Passendes in den Dokumenten · ${daten.dauer_s} s`}
      </p>
    </div>
  );
}
