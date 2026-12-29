"""Zentrale Konfiguration.

Alle Einstellungen kommen aus Umgebungsvariablen (lokal aus der Datei .env).
Der API-Schlüssel steht nie im Code und wird nie ausgegeben.
"""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

# Liest .env ein, überschreibt aber keine bereits gesetzten Variablen
# (wichtig für Docker und CI, wo Werte von aussen kommen).
load_dotenv()

# Embedding-Modell: mehrsprachig (inkl. Deutsch), klein genug für CPU.
# Die Dimension muss zur Spalte vector(384) in der Datenbank passen.
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EMBEDDING_DIM = 384
# Feste Revision: Sonst käme bei jedem neuen Download, was gerade unter dem Namen liegt.
# Auch im Dockerfile und als Schlüssel des CI-Zwischenspeichers eingetragen.
EMBEDDING_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"

# Chunking – nach einer Änderung muss scripts/ingest.py neu laufen
# Über Umgebungsvariablen überschreibbar, damit sich Varianten ohne Codeänderung messen lassen.
CHUNK_MAX_ZEICHEN = int(
    os.getenv("CHUNK_MAX_ZEICHEN", "800")
)  # gemessen besser als 600 und 1000 (eval/)
CHUNK_UEBERLAPPUNG = int(
    os.getenv("CHUNK_UEBERLAPPUNG", "150")
)  # Satz an der Grenze nicht verlieren

# Suche (Retrieval) – hybrid: Bedeutung (Vektor) + Stichwörter (Volltext)
TOP_K = 6  # so viele Abschnitte bekommt das Modell als Kontext
MAX_PRO_DOKUMENT = 3  # verhindert, dass ein grosses Dokument alle Plätze belegt
KANDIDATEN = 40  # so viele Treffer liefert jede der beiden Suchen vor der Fusion
RRF_K = 60  # Glättungskonstante der Reciprocal Rank Fusion (Standardwert)
MIN_SCORE = 0.84  # Mindest-Ähnlichkeit des besten Treffers; kalibriert am 3.11.2026:
# Fragen aus den Dokumenten 0.88–0.90, fremde Fragen 0.79–0.80

# Missbrauchs- und Kostenschutz der API
RATE_LIMIT_PRO_MINUTE = int(
    os.getenv("RATE_LIMIT_PRO_MINUTE", "20")
)  # Anfragen pro Person
TAGESBUDGET_USD = float(
    os.getenv("TAGESBUDGET_USD", "2.0")
)  # danach keine Modellaufrufe
# Das lokale Modell kostet keine USD, aber Rechenzeit: deshalb zusätzlich eine Grenze in Tokens.
# 2 Mio. sind rund 400 Antworten mit Agent pro Tag.
TAGESBUDGET_TOKENS = int(os.getenv("TAGESBUDGET_TOKENS", "2000000"))
MAX_FRAGE_ZEICHEN = 1000  # gilt für die API und für Suchbegriffe über MCP
MCP_RATE_LIMIT_PRO_MINUTE = int(
    os.getenv("MCP_RATE_LIMIT_PRO_MINUTE", "60")
)  # ein Agent sucht mehrmals pro Frage
# Einzelne Anfragen im Monitoring sieht nur, wer den Betrieb verantwortet
MONITORING_GRUPPE = os.getenv("MONITORING_GRUPPE", "informatik")

# Listenpreise Anthropic in USD pro 1 Mio. Tokens (Input, Output), Stand November 2026,
# Quelle: https://platform.claude.com/docs/en/about-claude/pricing
PREISE_USD = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),  # gilt für Anfragen bis 100'000 Tokens
    "claude-opus-5-5": (4.00, 20.00),
}


# Lokales Sprachmodell über Ollama (LLM_ANBIETER=lokal)
# Kennung des erprobten Modells (Spalte ID in "ollama list"). Der Name qwen3:8b kann später auf
# andere Gewichte zeigen; dann gelten weder Testset noch Red-Team-Quoten mehr.
OLLAMA_MODELL_ID = {"qwen3:8b": "500a1f067a9f"}
OLLAMA_KONTEXT = 8192  # Tokens; Ollama nimmt sonst 4096 und schneidet Auszüge stillschweigend ab
OLLAMA_TIMEOUT_S = 180  # ein Modellaufruf auf dem Laptop dauert Sekunden, nicht Minuten

LLM_ANBIETER = ("claude", "lokal", "stub")


def llm_anbieter() -> str:
    """Welches Sprachmodell antwortet: 'claude' (Anthropic), 'lokal' (Ollama) oder 'stub'.

    Gesteuert über LLM_ANBIETER. Der bisherige Schalter LLM_MODUS=stub gilt weiterhin,
    damit bestehende Tests und Pipelines unverändert laufen. Ein unbekannter Wert bricht
    ab, statt stillschweigend auf Claude zu fallen: Wer 'lokal' meint und sich vertippt,
    soll nicht unbemerkt Text an einen externen Dienst schicken.
    Wird bei jedem Aufruf gelesen (nicht beim Import), damit Tests es umschalten können.
    """
    if os.getenv("LLM_MODUS", "").strip().lower() == "stub":
        return "stub"
    wert = os.getenv("LLM_ANBIETER", "claude").strip().lower() or "claude"
    if wert not in LLM_ANBIETER:
        raise ValueError(
            f"Unbekannter LLM_ANBIETER '{wert}' – erlaubt: {', '.join(LLM_ANBIETER)}"
        )
    return wert


def testmodus() -> bool:
    """Testmodus: Ein festes Testmodell (stub_llm.py) antwortet statt eines echten Modells.

    Für End-to-End-Tests: immer gleiche Antworten, keine API-Kosten, kein Schlüssel nötig.
    """
    return llm_anbieter() == "stub"


def kosten_usd(modell: str, input_tokens: int, output_tokens: int) -> float:
    """Kosten einer Anfrage in USD; unbekanntes Modell -> 0 (wird im Bericht sichtbar).

    Lokale Modelle (z.B. qwen3:8b) stehen bewusst nicht in PREISE_USD: Sie verursachen
    keine API-Kosten. Strom und Hardware sind nicht eingerechnet.
    """
    preis_in, preis_out = PREISE_USD.get(modell, (0.0, 0.0))
    return (input_tokens * preis_in + output_tokens * preis_out) / 1_000_000


@dataclass(frozen=True)
class Settings:
    # repr=False: Der Schlüssel erscheint nie in print() oder Logs.
    anthropic_api_key: str | None = field(repr=False)
    claude_model: str
    pg_user: str
    pg_password: str = field(repr=False)
    pg_db: str
    pg_host: str
    pg_port: int
    protokoll_salt: str = field(default="", repr=False)
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"

    def db_params(self) -> dict:
        """Verbindungsparameter für psycopg.connect(**params)."""
        return {
            "user": self.pg_user,
            "password": self.pg_password,
            "dbname": self.pg_db,
            "host": self.pg_host,
            "port": self.pg_port,
        }

    def modell(self) -> str:
        """Name des Modells, das gerade antwortet – für Berichte und Ausgaben."""
        return {"claude": self.claude_model, "lokal": self.ollama_model}.get(
            llm_anbieter(), "stub"
        )


def get_settings() -> Settings:
    """Liest die Einstellungen beim Aufruf (nicht beim Import) – so lassen sie sich testen."""
    return Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        claude_model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"),
        pg_user=os.getenv("POSTGRES_USER", "rag"),
        pg_password=os.getenv("POSTGRES_PASSWORD", ""),
        pg_db=os.getenv("POSTGRES_DB", "rag"),
        # 127.0.0.1 statt "localhost": Unter Windows mit Docker Desktop versucht der Treiber
        # bei "localhost" zuerst IPv6 (::1) und wartet dort bis zum Zeitlimit – gemessen 130 s.
        pg_host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        pg_port=int(os.getenv("POSTGRES_PORT", "5432")),
        protokoll_salt=os.getenv("PROTOKOLL_SALT", ""),
        ollama_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen3:8b"),
    )
