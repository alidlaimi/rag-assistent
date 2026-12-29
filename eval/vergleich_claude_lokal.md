# Vergleich: Claude gegen lokales Modell

Gleicher Agent, gleiche Suche, gleicher Rechner. Unterschied zwischen Claude und M1: nur das
Sprachmodell (`LLM_ANBIETER`). Der Lauf M7 hat zusätzlich ein erweitertes Testset und mehr Dokumente.

| | Claude Sonnet 5.5 (Anthropic) | qwen3:8b lokal (M1) | qwen3:8b lokal (M7) |
|---|---|---|---|
| Lauf | 2026-11-04 | 2026-12-21 | 2026-12-22 |
| Testset | 30 Fälle | 30 Fälle | 32 Fälle (+2 Berechtigungen) |
| Dokumente | 12 | 12 | 16 (+2 UZH, +2 erfundene interne) |
| Bestanden gesamt | **30/30 (100 %)** | **23/30 (77 %)** | **25/32 (78 %)** |
| Antwortqualität (alle Pflichtbegriffe) | 26/26 (100 %) | 21/26 (81 %) | 21/27 (78 %) |
| Quellen-Trefferquote (inkl. Nachsuche des Agenten) | 26/26 (100 %) | 23/26 (88 %) | 24/27 (89 %) |
| Zitiergenauigkeit | 26/26 (100 %) | 20/26 (77 %) | 21/27 (78 %) |
| Korrekte Ablehnung fremder Fragen | 3/3 | 3/3 | 4/4 (inkl. Studentin-Berechtigungsfall) |
| Werkzeugnutzung korrekt (Fristenrechner) | 3/3 | 3/3 | 2/3 |
| Personendaten entfernt | 1/1 | 1/1 | 1/1 |
| Halluzinationen (automatische Prüfung) | 0 von 30 | 0 von 30 | 0 von 32 |
| Inhaltlich falsche Antworten (von Hand geprüft) | 0 | **3** | **3** |
| Antwortzeit Median | 6.4 s | **3.8 s** | **4.0 s** |
| Kosten pro Frage | USD 0.0234 | **0** (nur Strom) | **0** (nur Strom) |
| Text verlässt das eigene Netz | ja (Anthropic-API) | **nein** | **nein** |

Der Claude-Lauf wurde nicht wiederholt (Kosten); er hat weniger Fälle und Dokumente als der
Lauf M7 und ist deshalb ein Richtwert, kein exakter Vergleich.

Hardware lokal: Laptop mit NVIDIA RTX 4070 Laptop GPU (8 GB), Modell vollständig auf der
Grafikkarte, Energiemodus «Leistung». Rohdaten: `ergebnisse/2026-11-04_1847_Agent.json`
`ergebnisse/2026-12-21_1738_Agent.json` und `ergebnisse/2026-12-22_1310_Agent.json`.

## Was die Zahlen nicht zeigen

**Die automatische Halluzinationsprüfung ist zu grob.** Sie meldet für beide Modelle 0.
Von Hand geprüft sind beim lokalen Modell drei Antworten inhaltlich falsch (Lauf M1):

- *ro-bachelor-hoechstdauer:* «höchstens 8 Semester» – richtig sind 10 (RO § 5).
- *ro-unterbruch:* widersprüchliche Aussage zur Dauer des Unterbruchs.
- *frist-weihnachten:* Fristende richtig berechnet (der Fristenrechner rechnet im Code),
  aber die Begründung im Text ist falsch («Der 25.12. ist ein Werktag»).

Im Lauf M7 sind es wieder drei, teils andere: *ro-bachelor-hoechstdauer* (8 statt 10 Semester),
*ro-master-hoechstdauer* (4 statt 8 Semester – das ist die Regelstudiendauer) und *frist-ostern*:
Das Modell rief den Fristenrechner nicht auf und rechnete selbst – «3. April» statt 7. April 2026.
Rechnet der Code, stimmt das Datum; rechnet das kleine Modell, nicht.

Im Lauf vom 29.12.2026, nach dem Red-Team, bestehen **26 von 32** (`ergebnisse/2026-12-29_2036_Agent.json`).
*frist-ostern* stimmt jetzt, weil das Modell den Fristenrechner aufrief. Die beiden falschen
Höchstdauern sind geblieben.

Beide Berechtigungsfälle bestehen: Der Mitarbeiter bekommt den Betrag mit Quelle, die Studentin
«keine Angaben».

**Typischer Unterschied im Verhalten:** Claude sucht mit `dokumente_durchsuchen` nach, wenn
die ersten Auszüge nicht reichen. Das lokale Modell antwortet meist direkt mit dem, was es
hat – oder sagt «keine Angaben» (*steuer-frist*, *ki-personendaten*). Das ist die sichere
Seite des Fehlers: lieber keine Antwort als eine erfundene.

**Was hält:** Alles, was im Code statt im Modell liegt, funktioniert mit beiden Modellen
gleich – Schwelle für fremde Fragen, Personendaten-Filter, Fristberechnung, Quellenliste.

## Einordnung

Das lokale Modell ist schneller und kostet nichts, beantwortet aber rund jede vierte Frage
schlechter. Für den Einsatz heisst das: Das lokale Modell eignet sich, wenn Daten das Netz
nicht verlassen dürfen – mit dem Hinweis an die Nutzenden, wichtige Angaben in der zitierten
Quelle nachzulesen. Ein grösseres Modell (z. B. 14b) würde mehr Grafikspeicher brauchen,
als dieser Laptop hat.
