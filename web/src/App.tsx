import { useState } from "react";
import { Chat } from "./Chat";
import { Vergleich } from "./Vergleich";

type Ansicht = "vergleich" | "chat";

export function App() {
  const [ansicht, setAnsicht] = useState<Ansicht>("vergleich");

  return (
    <main>
      <header>
        <h1>Auskunft zu Verwaltungsdokumenten</h1>
        <nav>
          <button
            className={ansicht === "vergleich" ? "aktiv" : ""}
            onClick={() => setAnsicht("vergleich")}
          >
            Vergleich
          </button>
          <button
            className={ansicht === "chat" ? "aktiv" : ""}
            onClick={() => setAnsicht("chat")}
          >
            Chat
          </button>
        </nav>
      </header>
      {ansicht === "vergleich" ? <Vergleich /> : <Chat />}
      <footer>
        Testbenutzer statt echter Anmeldung · Keine Rechtsberatung – massgebend sind die
        Originaldokumente · Bitte keine Personendaten eingeben.
      </footer>
    </main>
  );
}
