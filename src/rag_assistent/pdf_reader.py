"""Dokumente seitenweise auslesen: PDFs und – für erfundene Testdokumente – Markdown."""

import logging
from pathlib import Path

from pypdf import PdfReader

# pypdf und fontTools melden harmlose Strukturfehler mancher PDFs als Warnungen.
# Sie ändern am extrahierten Text nichts und würden die Ausgabe nur überfluten.
logging.getLogger("pypdf").setLevel(logging.ERROR)
logging.getLogger("fontTools").setLevel(logging.ERROR)


def read_pdf(path: Path) -> list[tuple[int, str]]:
    """Gibt eine Liste (Seitennummer ab 1, Text) zurück.

    Seitenweise, damit jede Antwort später die genaue Seite als Quelle nennen kann.
    """
    reader = PdfReader(str(path))
    return [
        (nr, page.extract_text() or "") for nr, page in enumerate(reader.pages, start=1)
    ]


def read_text(path: Path) -> list[tuple[int, str]]:
    """Markdown/Text; Seiten werden mit einer Zeile '--- Seite N ---' getrennt.

    Für die erfundenen internen Testdokumente (data/intern/): Sie sollen auf GitHub direkt
    lesbar sein, damit niemand sie für echte interne Dokumente hält.
    """
    import re

    teile = re.split(r"^--- Seite (\d+) ---$", path.read_text(encoding="utf-8"), flags=re.M)
    if len(teile) == 1:
        return [(1, teile[0].strip())]
    return [(int(nr), text.strip()) for nr, text in zip(teile[1::2], teile[2::2])]


def read_document(path: Path) -> list[tuple[int, str]]:
    """PDF oder Text, je nach Dateiendung."""
    return read_pdf(path) if path.suffix.lower() == ".pdf" else read_text(path)
