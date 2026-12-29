# CLAUDE.md – Arbeitsregeln für dieses Projekt

## Projekt
RAG-Assistent mit Agent-Funktionen für Verwaltungsdokumente (Reglemente, Weisungen,
Merkblätter). Portfolio-Projekt für Bewerbungen auf KI-Stellen; das öffentliche
GitHub-Repository wird technisch begutachtet. Fortschritt: Tabelle in README.md.

## Sprache
- Antworten, Kommentare, Docstrings und Commit-Vorschläge auf Deutsch.
- Schweizer Rechtschreibung: immer "ss", nie "ß".

## Arbeitsweise
- Ein Meilenstein nach dem anderen; nicht vorgreifen, ohne dass ich es verlange.
- Bei jedem Schritt kurz das Warum erklären – ich muss jede Komponente im
  Vorstellungsgespräch in eigenen Worten erklären können.
- Einfach und lauffähig vor gross und halbfertig. Keine unnötigen Abhängigkeiten.
- Vom Stack nur begründet abweichen und vorher fragen.
- Ehrlich sagen, wenn etwas länger dauert oder nicht funktioniert.
- Git-Commits mache ich selbst; du darfst eine Commit-Nachricht vorschlagen.

## Sicherheit
- Die Datei `.env` nie lesen, nie ausgeben, nie committen.
- API-Schlüssel und Passwörter nie in Code, Tests, Logs oder Ausgaben.
- Keine Personendaten an das Sprachmodell senden.
  Gilt auch für das lokale Modell; der Personendaten-Filter bleibt aktiv.
- Kubernetes-Secrets legt Ali von Hand an. Im Repository nur Vorlagen mit Platzhaltern.
- `kubectl` und `argocd` nur gegen den lokalen Testcluster (Kontext `k3d-rag`).
- Testdokumente mit eingeschränktem Zugriff sind erfunden und im Titel als
  «fiktives Testdokument» gekennzeichnet. Keine echten internen Dokumente, keine fremden Logos.

## Stack
Python 3.11+, pypdf, sentence-transformers (intfloat/multilingual-e5-small),
PostgreSQL + pgvector (Docker), FastAPI, Streamlit, pytest, Docker / docker-compose,
GitHub Actions.

Sprachmodell, umschaltbar über `LLM_ANBIETER` (ab M1, Wechsel nur in `llm.py`):
- `claude` – Anthropic-API, Modell in `.env`: CLAUDE_MODEL
- `lokal` – Ollama mit Open-Weight-Modell `qwen3:8b` (Denkmodus aus), GPU: RTX 4070 Laptop, 8 GB
- `stub` – festes Testmodell ohne Kosten (bisher `LLM_MODUS=stub`, bleibt nutzbar)

On-Premises-Ausbau (entwickelt im Branch `onprem`, seit M7 in `main`):
- Berechtigungen: Gruppen pro Abschnitt, Filter in der SQL-Abfrage vor dem Ranking
- Oberfläche: React mit TypeScript und Vite (`web/`); Streamlit bleibt fürs Monitoring
- Kubernetes lokal mit k3d (k3s setzt NetworkPolicies durch), Manifeste mit Kustomize (`deploy/`);
  Ollama läuft lokal neben dem Cluster (GPU unter WSL2, ADR 004)
- GitOps mit Argo CD, Default-Deny-Egress
- MCP-Server mit einem Werkzeug (`dokumente_durchsuchen`), gleiche Suche und Berechtigungen
- Architektur-Entscheide: `docs/adr/`

## Umgebung
- Windows, PowerShell, VS Code.
- Virtuelle Umgebung: `.venv`, angelegt mit uv (aktivieren mit `.\.venv\Scripts\Activate.ps1`).
  Pakete installieren mit `uv pip install -e ".[dev,e2e]" -c requirements.lock` (feste Versionen) – in der Umgebung gibt es kein `pip`.
- Datenbank: `docker compose up -d`; ganze Anwendung: `docker compose --profile app up -d --build`; Prüfung: `python scripts/check_setup.py`.
- Dokumente laden: `python scripts/download_docs.py`; einlesen: `python scripts/ingest.py`.
- API: `uvicorn rag_assistent.api:app --reload`; Chat: `streamlit run ui/Chat.py`.
- Testset: `python scripts/evaluate.py --nur-suche` (gratis) bzw. ohne Flag (kostet ca. USD 0.60).
- Tests: `pytest` – müssen vor jedem Commit grün sein.
- E2E-Tests (Browser, Testmodus ohne Kosten, Datenbank muss laufen): `pytest -m e2e`;
  gegen das echte Modell: `$env:E2E_ECHTES_MODELL=1; pytest -m e2e` (kostet wenige Rappen).

- On-Premises (ab dem genannten Meilenstein):
  - Ollama starten (M1): `docker compose up -d ollama`
  - Lokales Modell einmalig laden (M1): `docker compose exec ollama ollama pull qwen3:8b`
  - Vergleich Claude gegen lokal: `eval/vergleich_claude_lokal.md`
  - Langsamkeit eingrenzen: `python scripts/messe_suche.py` (Zeit pro Teilschritt)
  - Mit lokalem Modell starten (M1): `$env:LLM_ANBIETER="lokal"`
  - Testbenutzer-Tokens erzeugen (M2): `python scripts/testbenutzer_tokens.py` -> Zeilen in `.env`
  - Als bestimmter Benutzer fragen (M2): `python scripts/ask.py --als mitarbeiter "..."`
  - Berechtigungstests (M2, Datenbank muss laufen): `pytest tests/test_berechtigungen.py`
  - Oberfläche (M3): `cd web; npm install; npm run dev`
  - Cluster anlegen (M4): `.\scripts\cluster_anlegen.ps1` (k3d aus `deploy/k3d-cluster.yaml`,
    Ollama mit fester IP ins Cluster-Netz); löschen: `k3d cluster delete rag`
  - Images (M4): `docker build -t 127.0.0.1:5111/rag-api:<tag> .` bzw. `... rag-web:<tag> web`,
    dann `docker push` (127.0.0.1 statt localhost: sonst versucht Windows IPv6 und läuft ins Leere); ausrollen = `newTag` in `deploy/overlays/lokal/kustomization.yaml` ändern und pushen
  - Secret (M4): von Hand nach `deploy/vorlagen/rag-geheimnisse.md`
  - Argo CD (M4): `kubectl apply -f deploy/argocd/application.yaml`; Oberfläche:
    `kubectl -n argocd port-forward svc/argocd-server 8443:443` -> https://localhost:8443
  - Anwendung im Cluster: `kubectl -n rag port-forward svc/web 8080:8080` -> http://localhost:8080
  - Abschottung prüfen (M4): `.\scripts\pruefe_abschottung.ps1`
  - Nach einem Neustart von Docker Desktop startet der Cluster NICHT von selbst:
    `k3d cluster start rag; docker start rag-registry; docker compose up -d; docker compose up -d ollama`
  - MCP-Server (M6): lokal `python -m rag_assistent.mcp_server`, im Cluster
    `kubectl -n rag port-forward svc/mcp 8001:8001`; ausprobieren mit `npx @modelcontextprotocol/inspector`
    (Streamable HTTP, http://localhost:8001/mcp, Header `Authorization: Bearer <TOKEN_...>`)
  - MCP-Berechtigungstests (M6, Datenbank muss laufen): `pytest tests/test_mcp_berechtigungen.py`
  - Red-Team, Kontrollen im Code (Datenbank muss laufen): `pytest tests/redteam -rx` (-rx zeigt offene Funde);
    im Browser: `pytest -m e2e tests/e2e/test_redteam_ausgabe.py -rx`
  - Red-Team gegen das lokale Modell: `python scripts/redteam_lokal.py` (Katalog: `redteam/angriffe.yaml`)
  - Red-Team-Bericht aus echten Läufen erzeugen: `python scripts/redteam_bericht.py` -> `redteam/bericht.md`
    (Text von Hand nur in `redteam/anmerkungen.md`)
  - Bekannte Lücken in Paketen: `uvx pip-audit --path .venv\Lib\site-packages --ignore-vuln CVE-2026-137940`
  - Für Messungen mit dem lokalen Modell: Laptop am Netz, Energiemodus «Beste Leistung».

## Projektstruktur
- `src/rag_assistent/` – Anwendungscode (Konfiguration nur über `config.py`)
- `scripts/` – Hilfsskripte
- `tests/` – pytest-Tests; `requirements.lock` – feste Paketversionen für CI, Images und Laptop
- `redteam/` – Angriffs-Katalog, Angriffsdokumente, Ergebnisse (nicht im Image der Anwendung)
- `db/init.sql` – Datenbank-Initialisierung
- `data/raw/` – PDF-Dokumente (nicht im Repository)
