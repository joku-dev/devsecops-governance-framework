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

## Vergleichsbereich kontrollieren

Bei einem Merge-Commit verwendet der Workflow dessen ersten Elterncommit.
Bei linearer Historie verwendet er die im GitHub-Ereignis gemeldete Basis.
Ein Squash kann aus einem Commit bestehen. Bei mehreren Commits muss die
Anzahl zum PR passen. Der Workflow vergleicht auch die Anzahl der geänderten
Dateien. So bleibt eine frühere Codeänderung sichtbar, wenn der letzte
Commit eines Rebase nur die Dokumentation aktualisiert.

Fehlen Angaben oder widersprechen sie der Git-Historie, stoppt die Automatik.
Auch abweichend erkannte Umbenennungen können dazu führen. Prüfe dann den
tatsächlichen Stand von `main` unmittelbar vor dem Merge und die letzte
integrierte Revision. Starte `Documentation Refresh` manuell mit diesen
Werten als `base_sha` und `merge_sha` und den Daten des zusammengeführten PR.
Kontrolliere die betroffenen Pfade im Auditbericht vor der Freigabe.

## Entwurf prüfen und einen Lauf wiederholen

Der letzte Schritt verwendet `scripts/publish_documentation_refresh.py`.
Der Publisher berechnet den erwarteten Git-Baum aus dem ausgecheckten
`main` und den vier vorgesehenen Dokumenten. Er vergleicht den Baum mit
der Antwort von GitHub und legt ausschließlich einen neuen Branch unter
`automation/docs-refresh-pr-` an. Ein vorhandener Branch wird nie aktualisiert.

Ein erneuter Lauf kann die fünf Prüfungen für denselben offenen Entwurf
anfordern. Repository, Ziel, Ausgangscommit, Quellbranch, Commit und Inhalt
müssen passen. Vor jedem Prüfauftrag liest der Publisher Entwurf und Branch
erneut. Die Anforderung und das Lesen sind separate GitHub-Operationen.
Jeder Prüflauf muss deshalb seinen tatsächlichen Quellstand ausweisen.

Bei einem Branch ohne offenen Entwurf, einem zwischenzeitlichen Wechsel
von `main` oder einem bereits redaktionell geänderten Entwurf stoppt der
Publisher. Prüfe den vorhandenen Branch und den PR in GitHub. Bewahre
redaktionelle Änderungen. Fordere die Prüfungen im bearbeiteten PR für
dessen neuen Stand an. Die Automatik löscht keinen Branch und erteilt
keine Freigabe.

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
