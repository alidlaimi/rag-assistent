// Vite: Entwicklungsserver und Build der Oberfläche.
//
// Backend-for-Frontend: Der Browser kennt keine Tokens. Er schickt nur den Kopf
// "X-Testbenutzer: studentin". Der Vite-Server ersetzt das durch das passende Token aus der
// .env und leitet die Anfrage an die API weiter (/api/ask -> http://127.0.0.1:8000/ask).
// So steht nie ein Token im JavaScript, das im Browser landet. Im Cluster (M4) macht nginx
// dasselbe; im echten Betrieb ersetzt eine Anmeldung über Entra ID (OIDC) die Auswahl.
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

const BENUTZER = ["studentin", "mitarbeiter"]; // wie in data/benutzer.yaml

export default defineConfig(({ mode }) => {
  // TOKEN_* aus der .env im Projektordner (eine Ebene höher); gesetzte Umgebungsvariablen
  // gehen vor (E2E-Tests). Vite gibt nur Variablen mit VITE_-Präfix an den Browser weiter.
  const env: Record<string, string | undefined> = {
    ...loadEnv(mode, "..", "TOKEN_"),
    ...process.env,
  };
  const tokens = Object.fromEntries(
    BENUTZER.map((b) => [b, env[`TOKEN_${b.toUpperCase()}`] ?? ""]),
  );

  const proxy = {
    "/api": {
      target: env.API_URL ?? "http://127.0.0.1:8000",
      changeOrigin: true,
      rewrite: (pfad: string) => pfad.replace(/^\/api/, ""),
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      configure: (server: any) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        server.on("proxyReq", (weiter: any, anfrage: any) => {
          const benutzer = String(anfrage.headers["x-testbenutzer"] ?? "");
          weiter.removeHeader("x-testbenutzer");
          weiter.removeHeader("authorization"); // nur der Server entscheidet über das Token
          // Unbekannter Benutzer oder fehlendes Token: ohne Anmeldung weiter -> API antwortet 401
          if (tokens[benutzer]) weiter.setHeader("Authorization", `Bearer ${tokens[benutzer]}`);
        });
      },
    },
  };

  return { plugins: [react()], server: { proxy }, preview: { proxy } };
});
