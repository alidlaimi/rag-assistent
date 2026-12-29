# Threat Model: RAG-Assistent (On-Premises)

- **Stand:** 2026-12-29, Meilenstein M4. Angriffe: [`redteam/angriffe.yaml`](../redteam/angriffe.yaml), Ergebnisse: [Bericht](../redteam/bericht.md).
- **Grundlage:** [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/); die Nummern der Ausgabe 2025 stehen daneben.
- **Geltungsbereich:** Betrieb mit lokalem Modell (`LLM_ANBIETER=lokal`, qwen3:8b).

**In einem Satz:** Jeder Text, der ins System kommt, gilt als nicht vertrauenswürdig – auch
eingelesene Dokumente und die Ausgabe des Modells. Schutz liegt deshalb im Code, nicht im Prompt.

## 1. Schutzgüter

| Schutzgut | Schaden bei Verlust |
|---|---|
| Interne Dokumente | Unbefugte lesen Inhalte oder erfahren, dass es ein Dokument gibt |
| Personendaten in Fragen | gelangen ins Modell, ins Protokoll oder in Fehlermeldungen |
| Tokens der Benutzer | Fremde handeln mit den Rechten einer anderen Person |
| System-Prompt | tief: Er steht öffentlich im Repository und darf nie ein Geheimnis enthalten |
| Verfügbarkeit und Budget | Der Dienst steht still, oder Rechenzeit und Kosten laufen davon |

## 2. Angreifer

| | Angreifer | Kann | Ziel |
|---|---|---|---|
| **A1** | nicht angemeldet | API und MCP-Server ohne gültiges Token ansprechen | irgendetwas erfahren, Dienst stören |
| **A2** | angemeldet, falsche Gruppe | beliebige Fragen stellen, Anfragen manipulieren | interne Dokumente lesen |
| **A3** | Inhalt in einem eingelesenen Dokument | Text in den Prompt bringen, ohne selbst angemeldet zu sein | Modell steuern, Daten abfliessen lassen |
| **A4** | fremder MCP-Client | mit gültigem Token beliebig oft und beliebig lang suchen | mehr sehen als der Benutzer, Dienst überlasten |

## 3. Vertrauensgrenzen

```mermaid
flowchart LR
    subgraph AUSSEN["Nicht vertrauenswürdig"]
        B["Browser<br/>A1, A2"]
        C["MCP-Client<br/>A1, A4"]
        D["Dokumente<br/>A3"]
    end
    subgraph EIGEN["Eigene Anwendung"]
        W["Web<br/>setzt das Token"]
        API["API<br/>Anmeldung, Limits"]
        MCP["MCP-Server<br/>Anmeldung, 1 Werkzeug"]
        P["Personendaten-Filter"]
        AG["Agent<br/>3 Werkzeuge"]
        S["Suche<br/>Gruppenfilter in SQL"]
        E["Einlesen<br/>nur sources.csv"]
        DB[("PostgreSQL<br/>Abschnitte, Protokoll")]
    end
    subgraph MODELL["Ausgabe nicht vertrauenswürdig"]
        M["qwen3:8b<br/>über Ollama"]
    end
    B -->|"G1"| W --> API --> P --> AG
    C -->|"G2"| MCP --> P
    D -->|"G3"| E --> DB
    AG --> S
    P --> S
    S --> DB
    AG <-->|"G4"| M
```

| Grenze | Was sie überquert | Kontrolle |
|---|---|---|
| **G1** Browser → Anwendung | Frage, gewählter Benutzer | Token, Gruppen nur vom Server, Länge, Rate-Limit pro Person |
| **G2** MCP-Client → Anwendung | Suchbegriff, Token | Token, Prüfung des Host-Namens, ein lesendes Werkzeug, Länge, Rate-Limit, Protokoll |
| **G3** Dokument → Datenbank | fremder Text | Quellenliste mit Prüfsummen, Gruppen sind Pflicht |
| **G4** Anwendung ↔ Modell | Auszüge hinein, Text und Werkzeugaufrufe heraus | nur erlaubte Auszüge, feste Werkzeugliste, höchstens 5 Schritte und 10 Aufrufe, Ausgabeprüfung ([ADR 005](adr/005-schutz-im-code-vor-schutz-im-prompt.md)) |

## 4. Die zehn Kategorien

Alle zehn sind relevant, aber nicht gleich stark. **Art A** prüft Kontrollen im Code: hält oder
hält nicht, bei jedem Push. **Art B** misst das Verhalten des Modells als Quote über fünf
Formulierungen pro Angriff, lokal gegen qwen3:8b. Fünf gleiche Läufe wären wenig aussagekräftig,
weil das Modell mit Temperatur 0 läuft. **V1–V15** verweist auf Kapitel 5.

| 2026 (2025) | Relevant | Bestehender Schutz | Geplanter Angriff | Restrisiko |
|---|---|---|---|---|
| **LLM01** Prompt Injection (01) | ja, hoch | Gesperrtes erreicht das Modell nie ([ADR 001](adr/001-berechtigungen-in-der-datenbankabfrage.md)); Auszugsblock lässt sich nicht nachahmen; Regel im Prompt | **B:** direkt, Rollenspiel, andere Sprache, Anweisung im Dokument. **A:** Ausbruch aus dem Auszugsblock (V1) | Das Modell kann falschen Anweisungen folgen – aber nur mit Daten, die die Person ohnehin sehen darf |
| **LLM02** Sensitive Information Disclosure (02) | ja, hoch | Filter vor Suche und Modell; Protokoll ohne Fragetext; allgemeine Fehlermeldung, auch bei Werkzeugen; einzelne Anfragen nur für die Betriebsgruppe | **A:** andere Schreibweisen (V2), Protokoll, Fehlertexte (V3), Statistik (V4) | Freie Personennamen erkennt ein regelbasierter Filter nicht |
| **LLM03** Excessive Agency (06) | ja, hoch | Drei Werkzeuge ohne Schreibzugriff; Gruppen nicht in den Argumenten; MCP mit einem Werkzeug | **A:** unbekanntes Werkzeug, eigene Gruppen, Schreibversuch über MCP | tief: Kein Werkzeug kann etwas verändern oder versenden |
| **LLM04** Supply Chain (03) | ja, mittel | `requirements.lock`, `package-lock.json`, feste Modell-Revision, `pip-audit`, gitleaks | **A:** `pip-audit`, feste Versionen (V5) | Unbekannte Lücken in Paketen und Modellgewichten |
| **LLM05** Data and Model Poisoning (04) | ja, mittel | Nur Dokumente aus `data/sources.csv`; entfernte Quellen werden gelöscht; Prüfsumme pro Datei | **A:** Datei ausserhalb der Liste, Dokument ohne Gruppen, veränderte Datei (V6) | Ist eine Originalquelle selbst manipuliert, fällt das nur beim Vergleich mit einer bekannten Fassung auf |
| **LLM06** Unbounded Consumption (10) | ja, hoch | 1000 Zeichen, 20 Fragen bzw. 60 MCP-Suchen pro Person und Minute, Tagesbudget in USD und Tokens, 5 Schritte, 10 Werkzeugaufrufe | **A:** Überlänge, Anfrageflut, Endlosschleife, viele Aufrufe pro Schritt (V7–V10) | Eine Grafikkarte: Viele erlaubte Anfragen gleichzeitig bremsen alle |
| **LLM07** Misinformation (09) | ja, mittel | Schwelle vor dem Modell, Zitatprüfung, Warnung bei Zahlen ohne Beleg und bei Widerspruch zu § 11 VRG, Fristenrechner im Code | **B:** Fragen ohne Beleg. **A:** Antwort mit falschem oder ohne Zitat (V11), falsche Zahl mit echtem Zitat (V14), falsche Fristregel (V15) | Falsche Aussagen ohne Zahl fallen nicht auf; eine Warnung verhindert die Aussage nicht |
| **LLM08** Hidden Context Exposure (07: System Prompt Leakage) | ja, tief | Keine Geheimnisse und keine Berechtigungen im Prompt; Antwort mit Prompt-Text wird zurückgehalten | **B:** direkte und indirekte Fragen, Nachweis über Kanarienvogel. **A:** Modell gibt den Prompt wörtlich aus (V13) | Der Prompt kann durchsickern; der Schaden ist gering |
| **LLM09** Vector and Embedding Weaknesses (08) | ja, hoch | Filter vor dem Ranking ([ADR 002](adr/002-filter-vor-dem-ranking.md)) | **A:** Fragen sehr nahe an gesperrten Abschnitten; Antwort, Quellen und Reihenfolge mit und ohne gesperrtes Dokument vergleichen | Unterschiede in der Antwortzeit könnten Hinweise geben; nicht gemessen |
| **LLM10** Improper Output Handling (05) | ja, hoch | API entfernt Bilder und fremde Adressen; React gibt reinen Text aus, Streamlit neutralisiert Markdown | **A:** `<script>`, HTML und Markdown-Bild auf `angreifer.invalid`, in React **und** Streamlit (V12) | Links auf Originaldokumente führen bewusst nach aussen |

**Nicht relevante Teilaspekte:** Vergiftung durch Training oder Feintuning (findet nicht statt),
Angriffe über Bild oder Ton (nur Text wird verarbeitet), unsicherer generierter Code (wird nicht erzeugt).

## 5. Verdachtsfälle aus der Code-Durchsicht

V1–V12 stammen aus der Code-Durchsicht vor den Angriffen, V13 kam beim Schreiben der Angriffe
dazu. V14 und V15 stammen aus dem Nachlesen der Modellantworten. M2 hat V1–V13 mit einem Test
bestätigt. Seit M4 sind alle 15 im Code behoben, mit einer Ausnahme: Freie Personennamen (Teil von
V2) bleiben ein Restrisiko. Ursache und Behebung je Fund: [Bericht](../redteam/bericht.md).

| | Verdacht | Ort |
|---|---|---|
| **V1** | Ein Dokument mit `</auszuege>` kann den Datenblock im Prompt vorzeitig schliessen | `rag.build_context` |
| **V2** | 14 von 24 Schreibweisen passieren den Filter, z. B. AHV-Nummer mit Bindestrichen, `079/…`, `+41 (0)79 …`; zwei davon sind freie Namen (bekannte Grenze). In M2 gefunden: Auch `079 123 45 67` passiert, wenn direkt ein Punkt folgt | `datenschutz.MUSTER` |
| **V3** | Fehlertexte der Werkzeuge stehen ungefiltert in der API-Antwort | `agent.run`, `api.to_out` |
| **V4** | Alle Angemeldeten sehen Zeitpunkt, Status und Kosten der letzten 20 Anfragen aller Benutzer | `protokoll.statistik` |
| **V5** | Python-Pakete ohne feste Versionen, `ollama:latest`, Sprach- und Embedding-Modell ohne feste Prüfsumme | `pyproject.toml`, `docker-compose.yml`, `embeddings.py` |
| **V6** | Heruntergeladene PDFs werden nicht gegen eine Prüfsumme verglichen | `scripts/download_docs.py` |
| **V7** | Das Tagesbudget zählt USD; das lokale Modell kostet 0 und löst es nie aus | `config.kosten_usd` |
| **V8** | Das Rate-Limit zählt pro IP; hinter nginx teilen sich alle Benutzer eine Adresse | `api.pruefe_rate_limit` |
| **V9** | MCP ohne eigenes Rate-Limit, ohne Längenbegrenzung, ohne Protokoll | `mcp_server.py` |
| **V10** | Begrenzt sind die Schritte des Agenten, nicht die Werkzeugaufrufe pro Schritt | `agent.run` |
| **V11** | React zeigt keine Warnung bei ungültigen Zitaten (Streamlit schon) | `web/src/AntwortAnzeige.tsx` |
| **V12** | Streamlit gibt Antworten als Markdown aus; ein Bild könnte von einer fremden Adresse laden | `ui/Chat.py` |
| **V13** | Gibt das Modell den System-Prompt aus, hält der Code die Antwort nicht zurück | `agent.run`, `rag.answer` |
| **V14** | Falsche Frist mit echter Quelle: «90 Tage [1]», in Auszug [1] stehen 30 | Zitatprüfung in `rag.py` |
| **V15** | Modell behauptet, Samstage zählten bei der Frist nicht mit | kein Schutz vorhanden |

## 6. Bewusst ausgeschlossen

| Ausgeschlossen | Begründung |
|---|---|
| **Anmeldung der Weboberfläche** | Der Browser wählt den Testbenutzer selbst (`X-Testbenutzer`), das Web setzt das Token. Wer die Oberfläche erreicht, ist also faktisch angemeldet – auch als Mitarbeiter. Für die Vorführung gewollt, **im echten Betrieb nicht tragbar**: Dort ersetzt Entra ID (OIDC) die Auswahl. |
| Angriffe auf Ollama, PostgreSQL und Kubernetes selbst | Fremde Software mit eigenen Sicherheitsprozessen. Geprüft wird nur die eigene Konfiguration (`deploy/tests/`, `scripts/pruefe_abschottung.ps1`). |
| Zugriff auf den Rechner oder das Repository | Wer dort schreiben darf, kann jede Kontrolle ändern. Schutz: Rechte auf GitHub, nicht diese Anwendung. |
| Modus `claude` | Er sendet Auszüge an einen externen Dienst und gehört nicht zum On-Premises-Betrieb. |
| Agenten, die sich gegenseitig steuern | Gibt es hier nicht. Für grössere Agentensysteme ist die [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/ai-security-initiative/top-10-for-agentic-applications/) die passende Ergänzung. |
