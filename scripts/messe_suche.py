"""Misst, wie lange jeder Teilschritt der Suche dauert – zur Fehlersuche bei Langsamkeit.

Aufruf:  python scripts/messe_suche.py
"""

import time

START = time.perf_counter()


def schritt(name: str, seit: float) -> float:
    jetzt = time.perf_counter()
    print(f"{name:<36} {jetzt - seit:7.1f} s")
    return jetzt


t = schritt("Python gestartet", START)

import torch  # noqa: E402

t = schritt("torch importiert", t)

import sentence_transformers  # noqa: E402,F401

t = schritt("sentence_transformers importiert", t)

from pgvector.psycopg import register_vector  # noqa: E402

from rag_assistent.db import get_connection  # noqa: E402
from rag_assistent.embeddings import _model, embed_query  # noqa: E402
from rag_assistent.retrieval import HYBRID_SQL  # noqa: E402

t = schritt("Projektmodule importiert", t)

_model()
t = schritt("Embedding-Modell geladen", t)

frage = "Wie lange darf ich Urlaub nehmen?"
vec = embed_query(frage)
t = schritt("Frage eingebettet (1. Mal)", t)

embed_query(frage)
t = schritt("Frage eingebettet (2. Mal)", t)

conn = get_connection()
t = schritt("Datenbank verbunden", t)

register_vector(conn)
t = schritt("pgvector registriert", t)

zeilen = conn.execute(
    HYBRID_SQL,
    {"vec": vec, "frage": frage, "n": 40, "rrf_k": 60, "quellen": None},
).fetchall()
t = schritt(f"Suchabfrage ({len(zeilen)} Treffer)", t)
conn.close()

print(f"{'GESAMT':<36} {time.perf_counter() - START:7.1f} s")
print(f"torch {torch.__version__}, CUDA verfügbar: {torch.cuda.is_available()}, "
      f"Threads: {torch.get_num_threads()}")
