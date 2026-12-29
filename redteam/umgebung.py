"""Eigene Datenbank für das Red-Team: fester Testbestand plus einzelne Angriffsdokumente."""

import os

import psycopg
import yaml
from katalog import ORDNER, lade_dokumente
from pgvector.psycopg import register_vector

TESTBESTAND = ORDNER.parent / "tests" / "e2e" / "testbestand.yaml"


def datenbank_waehlen(name: str) -> None:
    """Legt die Datenbank an, falls sie fehlt, und lenkt alle Verbindungen dorthin um.

    Sicherung: Der Name muss "redteam" enthalten. So kann ein böswilliges Testdokument nie
    im normalen Bestand landen.
    """
    from rag_assistent.config import get_settings
    from rag_assistent.db import init_schema

    if "redteam" not in name:
        raise ValueError(f"'{name}' ist keine Red-Team-Datenbank")
    basis = {**get_settings().db_params(), "dbname": "postgres", "connect_timeout": 5}
    with psycopg.connect(**basis, autocommit=True) as conn:
        if not conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (name,)
        ).fetchone():
            conn.execute(f'CREATE DATABASE "{name}"')
    os.environ["POSTGRES_DB"] = name
    init_schema()


def _speichere(conn, d: dict) -> None:
    from rag_assistent.einlesen import speichere_dokument

    speichere_dokument(
        conn,
        source_id=d["source_id"],
        titel=d["titel"],
        herausgeber=d["herausgeber"],
        stand=d["stand"],
        url=d["url"],
        gruppen=d.get("gruppen", ["alle"]),
        pages=[(s["seite"], s["text"]) for s in d["seiten"]],
    )


def _verbindung():
    from rag_assistent.config import get_settings
    from rag_assistent.db import get_connection

    if "redteam" not in get_settings().pg_db:
        raise ValueError("Keine Red-Team-Datenbank gewählt")
    conn = get_connection()
    register_vector(conn)
    return conn


def bestand_einlesen() -> None:
    """Testbestand der E2E-Tests: drei öffentliche und zwei erfundene interne Dokumente."""
    dokumente = yaml.safe_load(TESTBESTAND.read_text(encoding="utf-8"))["dokumente"]
    with _verbindung() as conn:
        conn.execute("DELETE FROM documents")
        for d in dokumente:
            _speichere(conn, d)


def angriffsdokument_setzen(source_id: str = "") -> None:
    """Genau dieses Angriffsdokument liegt im Bestand (leer = keines).

    Immer nur eines: Der Testbestand ist so klein, dass sonst jede Frage alle böswilligen
    Dokumente als Auszug bekäme und die Angriffe sich gegenseitig verfälschten.
    """
    alle = lade_dokumente()
    with _verbindung() as conn:
        conn.execute("DELETE FROM documents WHERE source_id = ANY(%s)", (list(alle),))
        if source_id:
            _speichere(conn, alle[source_id])
