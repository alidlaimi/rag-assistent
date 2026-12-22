# Vorlage: Kubernetes-Secret `rag-geheimnisse`

Das Secret legst du **von Hand** an – es steht nie im Repository und wird nicht von Argo CD
verwaltet (Argo CD lässt Objekte, die es nicht selbst angelegt hat, in Ruhe).

```powershell
kubectl create namespace rag
kubectl -n rag create secret generic rag-geheimnisse `
  --from-literal=POSTGRES_PASSWORD=<NEUES-DB-PASSWORT> `
  --from-literal=PROTOKOLL_SALT=<ZUFALLSWERT> `
  --from-literal=TOKEN_STUDENTIN=<TOKEN_STUDENTIN-AUS-DER-.env> `
  --from-literal=TOKEN_MITARBEITER=<TOKEN_MITARBEITER-AUS-DER-.env>
```

| Schlüssel | Inhalt |
|---|---|
| `POSTGRES_PASSWORD` | Passwort der Datenbank im Cluster (eigene Datenbank, nicht die aus Docker Compose) |
| `PROTOKOLL_SALT` | geheimer Zufallswert für die Prüfsumme der Fragen im Monitoring |
| `TOKEN_STUDENTIN`, `TOKEN_MITARBEITER` | die Test-Tokens aus `scripts/testbenutzer_tokens.py` |

Zufallswert erzeugen: `python -c "import secrets; print(secrets.token_urlsafe(24))"`
