# Legt den lokalen Kubernetes-Cluster an und bindet das lokale Sprachmodell an.
# Aufruf im Projektordner:  .\scripts\cluster_anlegen.ps1
#
# 1. Cluster aus deploy/k3d-cluster.yaml, mit den öffentlichen PDFs (data/raw) als Ordner im Node
# 2. Ollama (Docker Compose, mit Grafikkarte) starten
# 3. Ollama mit fester IP ins Cluster-Netz hängen – nur diese Adresse erlaubt die
#    NetworkPolicy (deploy/overlays/lokal/ollama-extern.yaml). Warum nicht im Cluster: ADR 004.
$ErrorActionPreference = "Stop"
$OllamaIp = "172.28.0.100"

k3d cluster create --config deploy/k3d-cluster.yaml --volume "${PWD}\data\raw:/rag-daten/raw@server:0"
if ($LASTEXITCODE -ne 0) { throw "Cluster konnte nicht angelegt werden" }

docker compose up -d ollama
docker network connect --ip $OllamaIp k3d-rag rag-ollama
if ($LASTEXITCODE -ne 0) { throw "Ollama konnte nicht ans Cluster-Netz angebunden werden" }

Write-Host "`nCluster 'rag' bereit. Ollama im Cluster-Netz unter ${OllamaIp}:11434." -ForegroundColor Green
