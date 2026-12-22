# Doc-as-Code-Pilot

Diese Pilotpublikation zeigt, wie ein professionelles Dokument vollständig in
Git gepflegt und reproduzierbar als HTML, Word und PDF veröffentlicht wird.

Die publizierte Fassung wird aus
[`publication.yaml`](publication.yaml) erzeugt. Das Manifest legt die
Reihenfolge der Kapitel und der einzeln pflegbaren Anforderungen fest. Die
Dateien unter `requirements/`, zum Beispiel
[`DAC-REQ-001`](requirements/DAC-REQ-001.md), sind dadurch unabhängig änderbar,
bleiben aber Teil einer kontrollierten Gesamtpublikation.

Die Quellen dieser Seite und die Exportquellen haben unterschiedliche Aufgaben:
Diese Seite dient der Navigation in MkDocs. Das Manifest ist der technische
Einstiegspunkt für die Exportpipeline.

## Lokale Prüfung

```bash
python3 doc-as-code/scripts/build_publication.py --validate-only
```

## Lokaler Export

```bash
python3 doc-as-code/scripts/build_publication.py
```

## Prüfung in der CI

Vorschau und Pages verwenden den Build aus der jeweiligen Git-Arbeitskopie.
Für Pull Requests ist das der ausgecheckte Testmerge. Die CI prüft das
Pandoc-Archiv anhand des festgelegten Hashs. Ein lokaler Export ohne diesen
Nachweis genügt für die redaktionelle Arbeit. Die Übergabe an die CI setzt
den Nachweis voraus.

Nach dem Build liegen genau sechs Dateien unter `build/doc-as-code/`.
Die Prüfung vergleicht den Commit, die Git-Inhalte, das Manifest, die
Werkzeugeingaben, das Stylesheet, die Prüfsummen der Exporte und den aus den
Quellen neu berechneten Anforderungsindex.

```bash
python3 doc-as-code/scripts/stage_publication.py preview
```

Erst danach ergänzt der PR-Job die Änderungsübersicht. Für die lokale Prüfung
der Website mit dem gleichen CI-Build dient ein frisch erzeugtes
MkDocs-Verzeichnis.

```bash
mkdocs build --strict
python3 doc-as-code/scripts/stage_publication.py site
```

Der zweite Befehl legt sechs Dateien unter `site/downloads/doc-as-code/` ab
und ergänzt fünf Links auf der Pilotseite. Das Stylesheet wird von der
HTML-Datei geladen. Bei vorhandenen Downloads oder einer bereits ergänzten
Seite bricht die Übergabe ab. Die Prüfung umfasst weder die visuelle Freigabe
noch eine unabhängige Bestätigung des Renderers. Nur der getrennte Pages-Job
kann die Website veröffentlichen.
