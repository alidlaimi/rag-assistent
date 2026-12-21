# ADR 002: Berechtigungsfilter vor dem Ranking statt danach

- **Status:** angenommen
- **Datum:** 2026-12-21

## Kontext

ADR 001 legt fest, dass Berechtigungen in der Datenbankabfrage durchgesetzt werden. Offen
ist, **wo** in der Suche der Filter greift. Die Suche ist hybrid: Eine Vektorsuche und eine
Volltextsuche liefern je bis zu 40 Kandidaten, Reciprocal Rank Fusion (RRF) vereint beide
Ranglisten, und eine Schwelle entscheidet, ob das Sprachmodell überhaupt gefragt wird.

Zwei Varianten:

1. **Danach filtern:** Erst normal suchen und ranken, dann gesperrte Treffer aussortieren.
2. **Davor filtern:** Nur erlaubte Abschnitte nehmen an Vektorsuche, Volltextsuche,
   Fusion und Schwelle überhaupt teil.

## Entscheid

Der Filter steht **vor** dem Ranking: Im SQL wählt der erste Schritt (`erlaubt`) nur
Abschnitte, deren Gruppen sich mit den Gruppen der Person überschneiden
(`c.gruppen && %(gruppen)s`). Vektor- und Volltextsuche arbeiten ausschliesslich auf
dieser Menge. Ein Test prüft, dass der Filter im SQL vor `vektor`, `volltext` und `fusion`
steht.

## Begründung

Nachträgliches Aussortieren klingt gleichwertig, ist es aber nicht:

- **Zu wenige Treffer.** Belegen gesperrte Abschnitte die 40 Kandidatenplätze, bleiben
  nach dem Aussortieren kaum erlaubte übrig – obwohl es passende erlaubte Abschnitte gäbe.
- **Verfälschte Reihenfolge.** RRF bewertet nach dem Rang in jeder Liste. Steht ein
  gesperrter Abschnitt auf Rang 1, rutschen alle erlaubten um einen Rang nach hinten.
  Die Fusion hängt damit von Dokumenten ab, die die Person gar nicht sehen darf.
- **Verräterische Schwelle.** Die Schwelle «ist der beste Treffer nah genug?» würde auf
  einen gesperrten Treffer reagieren. Das Modell würde gefragt, mit erlaubten, aber
  schwachen Auszügen. Aus dem unterschiedlichen Verhalten («keine Angaben» oder eine
  halbe Antwort) liesse sich ableiten, dass es zu einer Frage ein gesperrtes Dokument
  gibt.

Davor filtern heisst: Für diese Person existieren gesperrte Dokumente schlicht nicht. Ihre
Ergebnisse sind genau so, als wären die gesperrten Dokumente nie eingelesen worden.

## Folgen

- Der GIN-Index auf `chunks.gruppen` macht den Filter schnell, auch bei vielen Abschnitten.
- **Stolperstein beim Vektorindex (HNSW):** Der Index liefert zuerst die nächsten
  Nachbarn, die Bedingung wird danach geprüft. Liegen viele gesperrte Abschnitte nahe an
  der Frage, kämen zu wenige erlaubte zurück. pgvector löst das ab Version 0.8 mit
  iterativen Index-Scans: `SET LOCAL hnsw.iterative_scan = relaxed_order` sucht weiter,
  bis genug erlaubte Treffer da sind. Wichtig: Das betrifft nur die **Vollständigkeit**.
  Die **Sicherheit** hängt nie davon ab, denn die Bedingung gilt in jedem Fall.
- Gruppen gelten wörtlich: Wer nur `personal` hat und nicht `alle`, sieht keine
  öffentlichen Dokumente. Das ist gewollt und durch einen Test belegt.
