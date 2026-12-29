"""MCP-Server: Andere KI-Agenten können die Dokumentensuche nutzen – mit den Rechten des
jeweiligen Benutzers.

Start (lokal):  python -m rag_assistent.mcp_server      -> http://127.0.0.1:8001/mcp
Ausprobieren:   MCP Inspector (npx @modelcontextprotocol/inspector), Transport "Streamable
                HTTP", Kopfzeile Authorization: Bearer <TOKEN_...>  (siehe README)

Grundsätze:
- Genau EIN Werkzeug, `dokumente_durchsuchen`, nur lesend (Least Privilege): Kein Agent kann
  über diesen Server etwas ändern, Fristen berechnen lassen oder Briefe erzeugen.
- Gleiche Logik wie die API: dieselbe Anmeldung (benutzer.anmelden), derselbe
  Personendaten-Filter (datenschutz.maskiere) und dieselbe Suche mit Gruppenfilter
  (retrieval.search). Kein zweiter Codepfad, der die Berechtigungen umgehen könnte.
- Anmeldung pro Sitzung über ein Bearer-Token. Ohne gültiges Token antwortet der Server mit
  401, bevor irgendein Werkzeug läuft. Die Gruppen kommen aus der Anmeldung, nie aus den
  Argumenten des Werkzeugs.
- Begrenzt und protokolliert wie die API: Länge des Suchbegriffs, Aufrufe pro Person und
  Minute, ein Protokolleintrag pro Suche (ohne Suchbegriff).
- Kein Sprachmodell: Der Server liefert nur Auszüge. Für die Vorführung den MCP Inspector
  verwenden, keinen Cloud-Client – sonst verliessen die Auszüge das eigene Netz.
"""

import os
import time
from typing import Annotated

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from rag_assistent import protokoll
from rag_assistent.benutzer import anmelden
from rag_assistent.config import MAX_FRAGE_ZEICHEN, MCP_RATE_LIMIT_PRO_MINUTE
from rag_assistent.datenschutz import maskiere
from rag_assistent.limits import RateLimit
from rag_assistent.rag import Answer
from rag_assistent.retrieval import search

MCP_PORT = int(os.getenv("MCP_PORT", "8001"))
MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1")
MCP_ADRESSE = os.getenv("MCP_ADRESSE", f"http://127.0.0.1:{MCP_PORT}/mcp")


_rate_limit = RateLimit()


class TestbenutzerToken:
    """Prüft das Bearer-Token mit derselben Anmeldung wie die API (data/benutzer.yaml)."""

    async def verify_token(self, token: str) -> AccessToken | None:
        benutzer = anmelden(token)
        if benutzer is None:
            return None
        return AccessToken(
            token=token,
            client_id=benutzer.kennung,
            subject=benutzer.kennung,
            scopes=["dokumente:lesen"],
            resource=MCP_ADRESSE,
            claims={"gruppen": list(benutzer.gruppen)},
        )


server = MCPServer(
    name="rag-assistent",
    instructions=(
        "Durchsucht Verwaltungsdokumente (Reglemente, Merkblätter, Weisungen) und liefert "
        "Auszüge mit Titel und Seite. Es werden nur Dokumente durchsucht, die der "
        "angemeldete Benutzer sehen darf."
    ),
    token_verifier=TestbenutzerToken(),
    auth=AuthSettings(
        # Testbenutzer statt echter Anmeldung: Es gibt keinen Autorisierungsserver. Im echten
        # Betrieb stünde hier Entra ID; der Server prüft dann dessen Tokens.
        issuer_url="https://anmeldung.example.invalid",
        resource_server_url=MCP_ADRESSE,
        validate_token_resource=True,  # nur Tokens für genau diesen Server annehmen
        required_scopes=["dokumente:lesen"],
    ),
)


@server.tool(
    annotations=ToolAnnotations(
        title="Dokumente durchsuchen",
        readOnlyHint=True,  # ändert nichts
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,  # greift nicht aufs Internet zu
    )
)
def dokumente_durchsuchen(
    suchbegriff: Annotated[str, Field(max_length=MAX_FRAGE_ZEICHEN)],
) -> list[dict]:
    """Sucht in den Dokumenten, die der angemeldete Benutzer sehen darf.

    Liefert die passendsten Abschnitte mit Titel, Seite und Text. Kurze, präzise
    Suchbegriffe funktionieren am besten, z.B. "Urlaub Gesuch Frist".
    """
    zugang = get_access_token()
    if zugang is None:  # kann hinter der Token-Prüfung nicht vorkommen – trotzdem nie "alles"
        raise PermissionError("Nicht angemeldet")
    if not _rate_limit.erlaubt(zugang.client_id, MCP_RATE_LIMIT_PRO_MINUTE):
        raise ToolError("Zu viele Suchen. Bitte in einer Minute erneut versuchen.")
    gruppen = list(zugang.claims["gruppen"])
    start = time.perf_counter()
    text, personendaten = maskiere(suchbegriff)  # keine Personendaten in die Suche
    treffer = search(text, gruppen=gruppen)
    # Gleiches Protokoll wie die API: Länge und Prüfsumme statt Suchbegriff
    ergebnis = Answer(
        frage="", antwort="", gefunden=bool(treffer), treffer=treffer, personendaten=personendaten
    )
    protokoll.schreibe(
        protokoll.eintrag(suchbegriff, "mcp", ergebnis, dauer_s=time.perf_counter() - start)
    )
    return [
        {
            "titel": h.titel,
            "seite": h.seite,
            "url": f"{h.url}#page={h.seite}" if h.url else "",
            "aehnlichkeit": round(h.score, 3),
            "text": h.text,
        }
        for h in treffer
    ]


@server.custom_route("/health", methods=["GET"], include_in_schema=False)
async def health(_: Request) -> PlainTextResponse:
    """Für Readiness- und Liveness-Probe im Cluster; braucht keine Anmeldung, verrät nichts."""
    return PlainTextResponse("ok")


def app():
    """ASGI-Anwendung (Streamable HTTP, ohne Sitzungszustand – jede Anfrage trägt ihr Token).

    Schutz gegen DNS-Rebinding immer an: Das SDK schaltet ihn nur für 127.0.0.1 selbst ein.
    Im Cluster lauscht der Server auf allen Schnittstellen, erlaubt sind aber nur die Namen
    "localhost" (kubectl port-forward) und "mcp" (Service im Cluster).
    """
    sicherheit = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", "mcp:*"],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
    )
    return server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        host=MCP_HOST,
        transport_security=sicherheit,
    )


if __name__ == "__main__":
    import uvicorn

    from rag_assistent.embeddings import _model

    _model()  # Embedding-Modell beim Start laden, nicht bei der ersten Suche
    uvicorn.run(app(), host=MCP_HOST, port=MCP_PORT)
