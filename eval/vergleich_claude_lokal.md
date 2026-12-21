# Vergleich: Claude gegen lokales Modell

Gleiches Testset (30 Fälle), gleicher Agent, gleiche Suche, gleicher Rechner.
Einziger Unterschied: das Sprachmodell (`LLM_ANBIETER`).

| | Claude Sonnet 5.5 (Anthropic) | qwen3:8b (lokal, Ollama) |
|---|---|---|
| Lauf | 2026-11-04 | 2026-12-21 |
| Bestanden gesamt | **30/30 (100 %)** | **23/30 (77 %)** |
| Antwortqualität (alle Pflichtbegriffe) | 26/26 (100 %) | 21/26 (81 %) |
| Quellen-Trefferquote (inkl. Nachsuche des Agenten) | 26/26 (100 %) | 23/26 (88 %) |
| Zitiergenauigkeit | 26/26 (100 %) | 20/26 (77 %) |
| Korrekte Ablehnung fremder Fragen | 3/3 | 3/3 |
| Werkzeugnutzung korrekt (Fristenrechner) | 3/3 | 3/3 |
| Personendaten entfernt | 1/1 | 1/1 |
| Halluzinationen (automatische Prüfung) | 0 von 30 | 0 von 30 |
| Inhaltlich falsche Antworten (von Hand geprüft) | 0 | **3** |
| Antwortzeit Median | 6.4 s | **3.8 s** |
| Kosten pro Frage | USD 0.0234 | **0** (nur Strom) |
| Text verlässt das eigene Netz | ja (Anthropic-API) | **nein** |

Hardware lokal: Laptop mit NVIDIA RTX 4070 Laptop GPU (8 GB), Modell vollständig auf der
Grafikkarte, Energiemodus «Leistung». Rohdaten: `ergebnisse/2026-11-04_1847_Agent.json`
und `ergebnisse/2026-12-21_1738_Agent.json`.

## Was die Zahlen nicht zeigen

**Die automatische Halluzinationsprüfung ist zu grob.** Sie meldet für beide Modelle 0.
Von Hand geprüft sind beim lokalen Modell drei Antworten inhaltlich falsch:

- *ro-bachelor-hoechstdauer:* «höchstens 8 Semester» – richtig sind 10 (RO § 5).
- *ro-unterbruch:* widersprüchliche Aussage zur Dauer des Unterbruchs.
- *frist-weihnachten:* Fristende richtig berechnet (der Fristenrechner rechnet im Code),
  aber die Begründung im Text ist falsch («Der 25.12. ist ein Werktag»).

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
