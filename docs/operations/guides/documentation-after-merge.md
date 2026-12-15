# Dokumentation nach einem Merge aktualisieren

## Zweck

Der Workflow `Documentation Refresh` bereitet nach jedem Merge eines PRs mit
Implementierungspfaden einen Dokumentationsabgleich als Draft-PR vor. Er ergänzt
den README-Überblick, einen Eintrag im Funktionskatalog, die technischen Pfade
und einen Auditbericht. Die Änderungen werden nie direkt nach `main` geschrieben.

## Ablauf

1. Nach dem Merge in `main` prüft der Workflow die geänderten Pfade.
   Neben Skripten, Workflows, Modellen, Policies, Schemas, Architektur,
   Anwendungen, Pipeline-Baselines, Beispielen, dem Adoption Package und
   Agent-Konfigurationen berücksichtigt er auch `services/`, `infra/` und
   `config/`. In diesen drei Verzeichnissen sind `.md`- und `.rst`-Dateien,
   Unterverzeichnisse namens `tests` und `.gitignore` ausgenommen. Im
   Repository-Stamm lösen auch `requirements-*.lock` und `requirements-*.txt`
   den Abgleich aus. Bei Verschiebungen zählt der frühere Pfad ebenso wie
   der neue. So bleibt das Entfernen einer Implementierung sichtbar.
2. Für solche PRs übernimmt der Generator die nummerierte PR-Zusammenfassung
   und die geänderten Pfade. Bei rein dokumentarischen Änderungen endet der
   Lauf ohne Folge-PR; dadurch entsteht keine Rekursion.
3. Eine lokale Markdown-Linkprüfung und `mkdocs build --strict` laufen gegen
   den aktuellen Main-Stand. Ergebnisse und redaktionelle Prüfpunkte werden im
   Auditbericht festgehalten.
4. Der Workflow öffnet einen Draft-PR mit den vorgeschlagenen Dokumenten.
   Er startet erforderliche PR-Prüfungen über `workflow_dispatch`, da ein
   `GITHUB_TOKEN`-Push keine normalen `pull_request`-Läufe auslöst.
5. Ein Maintainer prüft die fachliche Zuordnung und ergänzt die Auswirkungen
   auf README, Katalog, Navigation und betroffene Betriebs- oder Governance-
   Dokumente. Erst ein menschlich freigegebener Merge veröffentlicht die
   Dokumentationsänderungen auf `main`.

## Wenn ein Abschnitt nicht aktualisiert werden kann

Der Generator prüft vor dem Schreiben die Markierungen in README,
Funktionskatalog und technischem Inventar. Fehlen beide Markierungen,
hängt er den Abschnitt an. Bei einer einzelnen, vertauschten oder
mehrfach vorhandenen Markierung bricht er ab. Den betroffenen Abschnitt
im Dokument prüfen, genau ein zusammengehöriges Paar herstellen und den
Abgleich mit demselben Git-Bereich wiederholen.

## Grenzen

Der Generator leitet keine fachliche Bedeutung aus dem Code ab. Er verwendet
die PR-Zusammenfassung und Pfadlisten als redaktionellen Ausgangspunkt. Der
Katalogeintrag muss daher im Draft-PR einem passenden Funktionsbereich
zugeordnet und fachlich vervollständigt werden. Linkprüfung und MkDocs-Build
weisen formale Probleme nach; sie bestätigen keine semantische Vollständigkeit.
Der Workflow führt keinen Document Consistency Review und keine Governance-
Entscheidung aus.
