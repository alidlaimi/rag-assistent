"""REST-API (FastAPI) für den RAG-Assistenten.

Start:  uvicorn rag_assistent.api:app --reload
Doku:   http://localhost:8000/docs  (automatisch erzeugt, im Browser ausprobierbar)
"""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from rag_assistent import agent, ollama_llm, protokoll, rag, stub_llm
from rag_assistent.benutzer import Benutzer, anmelden
from rag_assistent.config import (
    MAX_FRAGE_ZEICHEN,
    MONITORING_GRUPPE,
    RATE_LIMIT_PRO_MINUTE,
    TAGESBUDGET_TOKENS,
    TAGESBUDGET_USD,
    llm_anbieter,
    testmodus,
)
from rag_assistent.db import get_connection
from rag_assistent.limits import RateLimit
from rag_assistent.rag import Answer

log = logging.getLogger("rag_assistent.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Embedding-Modell einmal beim Start laden statt bei der ersten Frage
    from rag_assistent.embeddings import _model

    _model()
    log.info("Embedding-Modell geladen")
    if llm_anbieter() == "lokal" and (abweichung := ollama_llm.modell_abweichung()):
        log.warning(abweichung)  # nur melden: Ollama darf auch später starten
    yield


app = FastAPI(
    title="RAG-Assistent für Verwaltungsdokumente",
    description="Beantwortet Fragen zu Reglementen, Weisungen und Merkblättern der ZHdK und "
    "des Kantons Zürich mit Quellenangabe. Agent-Werkzeuge: Fristenrechner "
    "(VRG § 11) und Gesuchsentwurf.",
    version="0.1.0",
    lifespan=lifespan,
)


class FrageIn(BaseModel):
    # Unbekannte Felder werden verworfen. Schickt jemand selbst "gruppen" mit, landet das
    # nirgends: Die Gruppen kommen ausschliesslich aus der Anmeldung (aktueller_benutzer).
    model_config = ConfigDict(extra="ignore")

    frage: str = Field(
        min_length=3,
        max_length=MAX_FRAGE_ZEICHEN,
        examples=[
            "Ich habe den Entscheid am 4. März 2026 erhalten. "
            "Bis wann kann ich Rekurs einlegen?"
        ],
    )
    agent: bool = Field(
        True, description="Agent mit Werkzeugen (true) oder einfaches RAG (false)"
    )


class QuelleOut(BaseModel):
    nr: int
    titel: str
    seite: int
    url: str  # öffnet das PDF direkt auf der richtigen Seite
    score: float
    zitiert: bool
    auszug: str


class WerkzeugOut(BaseModel):
    name: str
    eingabe: dict
    ergebnis: str
    fehler: bool


class AntwortOut(BaseModel):
    frage: str
    antwort: str
    gefunden: bool
    quellen: list[QuelleOut]
    werkzeuge: list[WerkzeugOut]
    entwurf: str | None
    ungueltige_zitate: list[int]
    warnungen: list[str]  # Hinweise der Ausgabeprüfung, von der Oberfläche anzuzeigen
    personendaten: list[str]  # Arten der vor dem Modellaufruf entfernten Personendaten
    modell: str
    input_tokens: int
    output_tokens: int
    dauer_s: float


def to_out(a: Answer) -> AntwortOut:
    zitiert = {h.chunk_id for h in a.quellen}
    return AntwortOut(
        frage=a.frage,
        antwort=a.antwort,
        gefunden=a.gefunden,
        quellen=[
            QuelleOut(
                nr=i,
                titel=h.titel,
                seite=h.seite,
                # Erfundene interne Testdokumente haben keine Web-Adresse -> kein Link
                url=f"{h.url}#page={h.seite}" if h.url else "",
                score=round(h.score, 3),
                zitiert=h.chunk_id in zitiert,
                auszug=h.text,
            )
            for i, h in enumerate(a.treffer, start=1)
        ],
        werkzeuge=[
            WerkzeugOut(
                name=w.name, eingabe=w.eingabe, ergebnis=w.ergebnis, fehler=w.fehler
            )
            for w in a.werkzeuge
        ],
        entwurf=a.entwurf,
        ungueltige_zitate=a.ungueltige_zitate,
        warnungen=a.warnungen,
        personendaten=a.personendaten,
        modell=a.modell,
        input_tokens=a.input_tokens,
        output_tokens=a.output_tokens,
        dauer_s=round(a.dauer_s, 2),
    )


def db_ok() -> bool:
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


@app.get("/health")
def health() -> dict:
    """Prüft, ob API und Datenbank erreichbar sind (für Docker und Monitoring)."""
    datenbank = db_ok()
    return {
        "status": "ok" if datenbank else "eingeschraenkt",
        "datenbank": datenbank,
        "testmodus": testmodus(),  # E2E-Tests prüfen das, bevor sie Fragen stellen
    }


_rate_limit = RateLimit()


def pruefe_rate_limit(kennung: str) -> None:
    if not _rate_limit.erlaubt(kennung, RATE_LIMIT_PRO_MINUTE):
        raise HTTPException(
            status_code=429,
            detail="Zu viele Anfragen. Bitte in einer Minute erneut versuchen.",
        )


def pruefe_tagesbudget() -> None:
    kosten, tokens = protokoll.verbrauch_heute()
    if kosten >= TAGESBUDGET_USD or tokens >= TAGESBUDGET_TOKENS:
        raise HTTPException(
            status_code=503,
            detail="Das Tagesbudget für Modellaufrufe ist "
            "aufgebraucht. Bitte morgen erneut versuchen.",
        )


def aktueller_benutzer(
    authorization: str | None = Header(default=None, include_in_schema=False),
) -> Benutzer:
    """Anmeldung: Token aus `Authorization: Bearer <token>` -> Benutzer mit Gruppen.

    Ohne gültiges Token: 401, bevor irgendetwas gesucht wird. Die Meldung ist immer gleich,
    egal ob das Token fehlt, falsch ist oder zu einem gelöschten Benutzer gehörte.
    """
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    benutzer = anmelden(token)
    if benutzer is None:
        raise HTTPException(
            status_code=401,
            detail="Anmeldung erforderlich.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return benutzer


@app.get("/ich")
def ich(benutzer: Benutzer = Depends(aktueller_benutzer)) -> dict:
    """Wer ist angemeldet? Für die Oberfläche (Anzeige des Namens)."""
    return {"kennung": benutzer.kennung, "name": benutzer.name, "gruppen": list(benutzer.gruppen)}


@app.post("/ask", response_model=AntwortOut)
def ask(req: FrageIn, benutzer: Benutzer = Depends(aktueller_benutzer)) -> AntwortOut:
    """Stellt eine Frage an den Assistenten. Jede Anfrage wird protokolliert (ohne Fragetext).

    Leitplanken: Anmeldung, Rate-Limit pro Person, Tagesbudget, Personendaten-Filter.
    Gesucht wird nur in Dokumenten, die die angemeldete Person sehen darf.
    """
    pruefe_rate_limit(benutzer.kennung)
    pruefe_tagesbudget()
    modus = "agent" if req.agent else "rag"
    start = time.perf_counter()
    try:
        gruppen = list(benutzer.gruppen)
        a = (
            agent.run(req.frage, gruppen=gruppen)
            if req.agent
            else rag.answer(req.frage, gruppen=gruppen)
        )
    except Exception as exc:
        # Keine internen Details nach aussen geben; vollständig ins Log schreiben
        log.exception("Fehler bei der Beantwortung")
        protokoll.schreibe(
            protokoll.eintrag(
                req.frage, modus, dauer_s=time.perf_counter() - start, fehler=exc
            )
        )
        raise HTTPException(
            status_code=502,
            detail="Die Anfrage konnte nicht beantwortet "
            "werden. Bitte später erneut versuchen.",
        ) from exc
    protokoll.schreibe(
        protokoll.eintrag(req.frage, modus, a, dauer_s=time.perf_counter() - start)
    )
    return to_out(a)


@app.get("/testmodus/letzte-modellanfrage", include_in_schema=False)
def letzte_modellanfrage() -> dict:
    """Nur im Testmodus: Was hat das (Test-)Modell zuletzt erhalten?

    Damit belegen E2E-Tests, dass z.B. eine E-Mail-Adresse nie beim Modell ankommt.
    Im Betrieb gibt es den Endpunkt nicht (404) – er würde sonst Anfragen offenlegen.
    """
    if not testmodus():
        raise HTTPException(status_code=404, detail="Not Found")
    return stub_llm.letzte_anfrage()


@app.get("/statistik")
def statistik(
    tage: int = Query(30, ge=1, le=365),
    benutzer: Benutzer = Depends(aktueller_benutzer),
) -> dict:
    """Nutzung, Kosten und Antwortzeiten für das Monitoring-Dashboard.

    Auch hier gelten die Berechtigungen: Die Liste der meistzitierten Dokumente zeigt nur
    Dokumente, die die angemeldete Person sehen darf – sonst verriete das Monitoring,
    dass es ein gesperrtes Dokument gibt. Einzelne Anfragen (Zeitpunkt, Status) sieht nur die
    Betriebsgruppe: Aus ihnen liesse sich ablesen, wann andere arbeiten.
    """
    daten = protokoll.statistik(tage, gruppen=list(benutzer.gruppen))
    if MONITORING_GRUPPE not in benutzer.gruppen:
        daten["letzte"] = []
    return daten
