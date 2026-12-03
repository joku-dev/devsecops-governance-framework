# AXIOM Control Center: lesender API-Pilot

Dieser Adapter liefert bereits veröffentlichte, versionierte AXIOM-Ergebnisse
für das Control Center. Er lädt beim Start einen konsistenten Snapshot. Er führt
keine Sammlung, OPA-Auswertung, neue Trust- oder Freshness-Bewertung aus und
schreibt weder Governance-Dateien noch Audit-Daten. Die bestehende Workbench
wird weder importiert noch als Remote-API veröffentlicht.

Der Pilot enthält **keine Authentifizierung**. Er ist für den lokalen Zugriff auf
die hier ausdrücklich ausgewählten öffentlichen Daten bestimmt. Geschützte
Daten, Mehrbenutzerbetrieb, Remote-Freigabe und schreibende Funktionen sind
separate Arbeitspakete mit einem eigenen Zugriffsschutz.

## Start und Test

Vom Repository-Wurzelverzeichnis, mit Python 3.12:

```bash
python3.12 -m venv services/control-center-api/.venv
services/control-center-api/.venv/bin/python -m pip install --require-hashes -r services/control-center-api/requirements-dev.lock
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m unittest discover -s services/control-center-api/tests -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m uvicorn axiom_control_center.app:create_app --factory --host 127.0.0.1 --port 8767
```

Für die Laufzeit genügt `requirements.lock`. Die API-Tests sind vom bestehenden
Repository-Testlauf getrennt und fügen dessen Umgebung keine Web-Abhängigkeiten
hinzu. Die Lock-Dateien pinnen alle Abhängigkeiten und enthalten die SHA256-Hashes
der PyPI-Release-Artefakte. Regeneration erfolgt kontrolliert aus den jeweiligen
`requirements*.txt`, z. B. mit `pip-compile --generate-hashes`.

## HTTP-Vertrag v1

| Route | Inhalt |
| --- | --- |
| `GET /api/v1/health` | `200`, wenn der beim Start geladene Snapshot validiert wurde; andernfalls `503`. Kein Collector-Heartbeat. |
| `GET /api/v1/repositories` | `{meta, repositories}` mit getrennten offiziellen Domainresultaten und gemessener L1-Zusammenfassung. |
| `GET /api/v1/repositories/{owner}/{name}` | `{meta, repository}`; gemessene Controls, Verifikationsgrenzen und gegebenenfalls exakt gebundene Assurance. |
| `GET /api/v1/repositories/{owner}/{name}/controls/{control_id}` | `{meta, repository_id, assessment, control, evidence_sources, assurance, assurance_source, assurance_verified_at}`. |
| `GET /api/v1/openapi.json` | Maschinenlesbarer Pydantic-/OpenAPI-Vertrag. |

Swagger-/ReDoc-Seiten sind deaktiviert; der Dienst lädt keine UI-Skripte von
externen CDNs. Es gibt keine Datei-, URL-, Download-, Workbench- oder Schreib-API.
Unbekannte Repositories/Controls ergeben `404`, Schreibmethoden auf vorhandenen
Routen `405`, ungültige oder inkonsistente Quelldaten `503`.

Jede Datenantwort enthält dieselben Metadaten:

```json
{
  "api_version": "1",
  "mode": "public_snapshot",
  "read_only": true,
  "live": false,
  "loaded_at": "<Zeitpunkt des Ladens>",
  "source_revision": "<geprüfter Git-Commit oder null>",
  "source_revision_verified": true,
  "index_generated_at": {
    "devsecops": "<gespeicherter Indexzeitpunkt>",
    "architecture": "<gespeicherter Indexzeitpunkt>"
  }
}
```

`loaded_at` ist kein Ausführungs- oder Nachweiszeitpunkt. Ein Neustart lädt den
Snapshot neu; einzelne Requests führen keinen Intake und kein Nachladen aus.
Health prüft den geladenen Snapshot, nicht fortlaufend geänderte Dateien.

`source` enthält `{path, sha256, revision, url}` für die tatsächlich gelesene
JSON-Datei. Im lokalen Git-Checkout werden **alle gelesenen Eingabebytes** gegen
denselben Commit geprüft. Abweichende oder nicht versionierte Eingaben führen
zu `503`, während Änderungen außerhalb der Eingaben die Aussage nicht ändern.
Ein SHA256 ist hier eine Inhaltsreferenz, keine Signatur oder neue Trust-Stufe.

## Quellen und fachliche Grenzen

Die offiziellen Ergebnisse kommen ausschließlich aus
`status/repository-results-index.json` und `status/architecture-results-index.json`.
`latest_result` bleibt maßgeblich; neuere Diagnose-/PR-Einträge in `history`
ersetzen ihn nicht. Ausgewählte JSON-Nachweise müssen hinsichtlich Repository,
Commit, Run, Baseline, Ergebnis und gespeichertem Trust zum Index passen.
Für diese beiden historischen Domain-Snapshot-Formate gibt es im Kern kein
vollständiges eigenes JSON-Schema. Der Adapter behauptet deshalb keine solche
Vollvalidierung: Er validiert die vorhandenen Indexschemata, die genannten
Quellbindungen und vorhandenes `trust` gegen `evidence-trust-record.schema.json`.
Der bereits vorhandene `evidence_trust.project_trust()` wird ausschließlich zum
Abgleich der gespeicherten Indexprojektion verwendet.

Für gemessene L1-Controls verwendet der Adapter
`measured_l1.load_snapshots()` und die bestehende Auswahl von
`viewer_app.project()`. Die Validatoren prüfen die vorhandene Projektion gegen
ihre gespeicherten Beobachtungen; sie starten keinen neuen Messlauf. Diese
Messungen bleiben `report-only`, `official_compliance_result: false`,
`production_approval: false` und `risk_acceptance: false`.
Security-, Staging- und konsolidierte L1-Ansichten gehören nicht zu diesem Slice.

`control_evidence_assurance.load_snapshots()` und zusätzlich
`validate_assurance_source()` validieren die gespeicherte Assurance. Da der
Viewer diese zeitlich unabhängig auswählt, wird sie hier nur dann am Control
angezeigt, wenn Run **einschließlich Attempt**, Commit, Baseline, Profil und
`evidence_binding` zum gewählten Assessment passen. Sonst ist `assurance: null`.
Historische Freshness-/Trust-Werte und ihre Bewertungszeitpunkte bleiben erhalten.

`evidence_sources` löst die `evidence_refs` eines Controls ausschließlich in
`sources` desselben Assessments auf. Es enthält vorhandene Artefakt-ID,
Byteanzahl, SHA256 und Verifikationsart. Dies sagt nicht, dass die Rohdatei heute
heruntergeladen werden kann oder inhaltlich richtig ist. Fehlende Daten werden
als `null` oder expliziter Fehler dargestellt, nicht als PASS.

## Explizites öffentliches Datenpaket

`AXIOM_DATA_ROOT` kann auf ein separates, schreibgeschütztes Paket zeigen. Es
benötigt die beiden Indexdateien, deren ausgewählte Nachweise unter
`status/results/` und `status/architecture-results/`, die Verzeichnisse
`status/measured-l1-results/` und `status/control-evidence-assurance/` sowie die
fünf in `source.py::SCHEMAS` genannten Schema-Dateien.

Die unveränderten Kernmodule liegen weiterhin unter `scripts/lib/` relativ zum
Repository-/Image-Wurzelverzeichnis. Der bestehende Viewer importiert außerdem
`scripts/generate_document_consistency_review_model.py`; dieses Modul muss als
Code mitgeliefert werden, wird vom API-Pilot jedoch nicht ausgeführt.
Die beiden Legacy-Validatoren verwenden
dort `schemas/`; deshalb prüft der Adapter, dass die Schemata im Datenpaket
bytegleich mit diesen Kernschemata sind. Ein Paket darf ausschließlich die
bereits öffentlichen Dateien enthalten; Workbench-Sitzungen, lokale Entwürfe,
Credentials und private Audit-Daten gehören nicht hinein.

Ein absichtlich ohne `.git`/Git ausgeliefertes Paket kann seine öffentliche
Commit-Herkunft zur Laufzeit nicht erneut bestätigen. Dann sind
`source_revision`, `source.revision` und `source.url` ausdrücklich `null` und
`source_revision_verified` ist `false`; die Dateihashes bleiben verfügbar.
Die Paketierung muss daher die Auswahl bereits veröffentlichter Dateien
sicherstellen. Symlinks, aus dem Paket herausführende Verweise, inkonsistente
Bindings und externe Schema-Referenzen werden abgewiesen.
