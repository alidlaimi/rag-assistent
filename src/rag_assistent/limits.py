"""Begrenzungen gegen Überlastung – gemeinsam für API und MCP-Server.

Gezählt wird pro angemeldeter Person, nicht pro IP-Adresse: Hinter nginx kommen alle Anfragen
von derselben Adresse. Eine Person könnte sonst alle anderen aussperren.
"""

import time
from collections import defaultdict, deque


class RateLimit:
    """Zeitpunkte der Anfragen der letzten Minute, pro Person, im Speicher.

    Gilt pro Prozess; bei mehreren Instanzen bräuchte es einen gemeinsamen Speicher (z.B. Redis).
    """

    def __init__(self) -> None:
        self._zeiten: dict[str, deque] = defaultdict(deque)

    def erlaubt(self, person: str, pro_minute: int) -> bool:
        """Zählt die Anfrage und sagt, ob sie noch erlaubt ist. Abgelehnte zählen nicht."""
        jetzt = time.monotonic()
        zeiten = self._zeiten[person]
        while zeiten and jetzt - zeiten[0] > 60:
            zeiten.popleft()
        if len(zeiten) >= pro_minute:
            return False
        zeiten.append(jetzt)
        return True

    def leeren(self) -> None:
        self._zeiten.clear()
