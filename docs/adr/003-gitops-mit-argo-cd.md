# ADR 003: GitOps mit Argo CD statt `kubectl apply` von Hand

- **Status:** angenommen
- **Datum:** 2026-12-21

## Kontext

Die Anwendung läuft in einem Kubernetes-Cluster (k3d, lokal). Die Manifeste liegen in
`deploy/` (Kustomize: Basis und Overlay `lokal`). Offen ist, wie Änderungen in den Cluster
kommen:

1. **Von Hand:** Wer etwas ändert, führt `kubectl apply -k deploy/overlays/lokal` aus.
2. **GitOps:** Ein Werkzeug im Cluster (Argo CD) holt den gewünschten Zustand selbst aus
   dem Git-Repository und gleicht laufend ab.

## Entscheid

GitOps mit Argo CD. Die `Application` (`deploy/argocd/application.yaml`) zeigt auf
`deploy/overlays/lokal` im Branch `onprem`, mit automatischem Abgleich, `prune` und
`selfHeal`. `kubectl apply` von Hand gibt es nur noch beim allerersten Einrichten.

## Begründung

- **Git ist die einzige Wahrheit.** Was im Cluster läuft, steht im Repository – mit
  Historie, Autor und Commit-Nachricht. Ein Rollback ist ein `git revert`.
- **Nachvollziehbar und prüfbar.** Jede Änderung geht durch denselben Weg wie Code:
  Commit, Pipeline (M5 prüft die Manifeste), dann automatisch in den Cluster.
- **Keine schleichende Abweichung.** Ändert jemand im Cluster von Hand etwas, setzt
  `selfHeal` es auf den Stand in Git zurück. Was aus Git verschwindet, entfernt `prune`.
- **Weniger Zugriffsrechte nötig.** Niemand braucht für Deployments Schreibrechte auf den
  Cluster; Argo CD holt sich die Änderungen (Pull statt Push).

## Folgen

- **Secrets** stehen nie in Git. `rag-geheimnisse` wird einmalig von Hand angelegt
  (`deploy/vorlagen/rag-geheimnisse.md`); Argo CD lässt Objekte in Ruhe, die es nicht
  selbst angelegt hat. Im echten Betrieb: External Secrets oder Sealed Secrets.
- **Images** liegen in einer lokalen Registry. Eine neue Version ausrollen heisst: Image
  bauen und in die Registry schieben, dann im Overlay `newTag` ändern und pushen.
- **Einlesen der Dokumente** läuft als Job mit PostSync-Hook: nach jedem erfolgreichen
  Abgleich, idempotent.
- **Argo CD selbst braucht Internet** (um GitHub zu lesen). Es läuft im eigenen Namespace
  `argocd`; dort liegen keine Dokumente. Die Abschottung gilt für den Namespace `rag`, in
  dem Text verarbeitet wird. Im echten Betrieb zeigt Argo CD auf einen internen Git-Server.
- Argo CD prüft standardmässig alle drei Minuten auf Änderungen – eine Änderung ist also
  nicht sofort, aber ohne weiteren Befehl im Cluster.
