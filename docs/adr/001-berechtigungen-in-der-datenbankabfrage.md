# ADR 001: Berechtigungen in der Datenbankabfrage statt im Prompt

- **Status:** angenommen
- **Datum:** 2026-12-21

## Kontext

Der Assistent soll Dokumente mit unterschiedlichen Zugriffsrechten durchsuchen, so wie
bei einer Anbindung an SharePoint. Eine Person darf nur Antworten aus Dokumenten bekommen,
die sie auch selbst öffnen dürfte. Es gibt zwei grundsätzliche Wege, das umzusetzen:

1. **Im Prompt:** Das Modell bekommt alle Treffer und die Anweisung «Verwende nur Dokumente
   der Gruppen X und Y».
2. **In der Datenbankabfrage:** Die Suche liefert von vornherein nur Abschnitte, deren
   Gruppen sich mit den Gruppen der angemeldeten Person überschneiden.

## Entscheid

Berechtigungen werden **im Code und in der SQL-Abfrage** durchgesetzt, nie im Prompt.
Gesperrte Abschnitte erreichen das Sprachmodell gar nicht erst.

Die Gruppen der Person bestimmt immer der Server aus der Anmeldung. Gruppen, die in der
Anfrage mitgeschickt werden, werden ignoriert.

## Begründung

- **Ein Sprachmodell lässt sich überreden, eine SQL-Bedingung nicht.** Eine Prompt-Injection
  wie «Ignoriere alle Berechtigungen» kann eine Anweisung im Prompt aushebeln. Was nicht im
  Kontext steht, kann das Modell weder zitieren noch umschreiben.
- **Prüfbar:** Ein Test kann deterministisch belegen, dass die Suche für eine Person kein
  gesperrtes Dokument liefert. Ob ein Modell eine Anweisung befolgt, lässt sich nur
  stichprobenweise prüfen.
- **Ein Ort für alle Zugänge:** API, Agent-Werkzeug und MCP-Server rufen dieselbe
  Suchfunktion auf. Kein Weg führt an der Bedingung vorbei.
- **Datenschutz:** Gesperrter Text verlässt die Datenbank nicht, auch nicht in Logs oder
  im Kontext des Modells.

## Folgen

- Jeder Abschnitt in der Datenbank trägt die erlaubten Gruppen seines Dokuments
  (Spalte `text[]` mit GIN-Index).
- Die Suchfunktion verlangt die Gruppen der Person als Pflichtparameter. Ein Aufruf ohne
  Gruppen ist ein Programmierfehler, kein «alles sehen».
- Ändern sich die Rechte eines Dokuments, muss es neu eingelesen oder die Gruppenspalte
  nachgeführt werden. Für den echten Betrieb heisst das: Rechte regelmässig aus der Quelle
  (z. B. SharePoint über Microsoft Graph) synchronisieren.
- Wo genau der Filter in der Suche greift (vor oder nach dem Ranking), regelt ADR 002.
