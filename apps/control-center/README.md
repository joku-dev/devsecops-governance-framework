# AXIOM Control Center · lesender Einstieg

Eigenständiges React-/TypeScript-Frontend mit Vite und echten Carbon-Komponenten.
Es zeigt angenommene öffentliche Ergebnisstände und gespeicherte gemessene
L1-Controls. Der bisherige Governance-Viewer wird dadurch nicht verändert.

## Umfang

- Repository auswählen und suchen.
- Offizielle DevSecOps- und Architektur-Ergebnisse getrennt nachvollziehen.
- Gemessene L1-Controls filtern und ihren konkreten Messlauf öffnen.
- Zugeordnete Assurance, Evidenzreferenzen, Artefakt-IDs und gespeicherte Hashes
  lesen; verfügbare feste Quelldateien öffnen.
- Repository- und Control-Kontext über Hash-Links teilen und mit Browser-Zurück
  wieder aufrufen.

Die Anwendung führt keine Prüfungen aus, ermittelt keinen Livezustand und erzeugt
keine neuen Trust-, Replay-, Freshness- oder Freigabeentscheidungen. Ein PASS ist
keine allgemeine Produktionsfreigabe. Es gibt keine Audit-Schreibfunktionen,
Browser-Snapshots, Datenbank oder simulierten Betriebsereignisse.

## Lokal starten

Node entsprechend der Repository-Vorgabe verwenden (`>=24.22.2 <25`).
Im Verzeichnis `apps/control-center`:

```bash
npm ci --ignore-scripts
npm run dev
```

Der Entwicklungsserver bindet ausschließlich an `127.0.0.1:5173`. `/api` wird
an `http://127.0.0.1:8767` weitergereicht. Die Management-API muss separat nach
ihrer Anleitung gestartet werden. Der Vite-Entwicklungsserver ist kein
Produktionsserver.

Installationsskripte werden für diesen Frontend-Build nicht benötigt.
`--ignore-scripts` unterbindet auch das optionale Installations-Telemetrieskript
der Komponentenbibliothek. Das Lockfile hält die aufgelösten Abhängigkeiten fest.

## Prüfen und bauen

```bash
npm test
npm run build
```

`npm test` führt gezielte Node-Vertragstests für Antwortzustände, Subjektbindung,
Nachweisreferenzen und Darstellung aus. Die synthetischen Fixtures unter
`tests/` werden ausschließlich von Tests importiert. Die Anwendung lädt ihre
Daten immer über die API.

Mit installierten Python-Abhängigkeiten der Management-API steht zusätzlich ein
Integrationstest gegen die tatsächlichen öffentlichen Repository-Daten bereit:

```bash
npm run test:integration
```

Der Test startet einen eigenen temporären API-Prozess auf einem freien
Loopback-Port, rendert React in jsdom und prüft Repository → gemessener Control →
gebundener Nachweis einschließlich der gespeicherten Prüfsumme. Er beendet seine
Prozesse anschließend. Der Python-Interpreter kann mit `AXIOM_TEST_PYTHON`
explizit gewählt werden; ansonsten wird `python` verwendet. Die API benötigt
`uvicorn` und ihre unter `services/control-center-api/` festgelegten Abhängigkeiten.
Es werden weder ein vorher gestarteter Server noch Docker benötigt.

Dieser Test ist ein DOM-/API-Nachweis. Er ersetzt keine Browserprüfung von Layout,
Tastaturinteraktion unter realen Browserbedingungen oder Barrierefreiheit.

Der Build liegt anschließend unter `dist/`. Diese Dateien müssen gemeinsam mit
einem gleichursprünglichen `/api`-Reverse-Proxy ausgeliefert werden. `npm run
preview` ist nur eine lokale Vorschau statischer Assets und stellt selbst keine
Management-API bereit. Container und reguläre Auslieferung sind im
Bereitstellungsbereich des Repositories beschrieben.

## Datenvertrag

Genutzt werden ausschließlich diese GET-Endpunkte:

```text
/api/v1/repositories
/api/v1/repositories/{owner}/{name}
/api/v1/repositories/{owner}/{name}/controls/{control_id}
```

Die Antwort muss API-Version `1`, `mode: public_snapshot`, `read_only: true` und
`live: false` ausweisen. Die API bleibt für die fachliche Auswahl und gültige
Zuordnung der Daten verantwortlich. Das Frontend prüft zusätzlich die benötigte
Antwortstruktur und den angefragten Repository-/Control-Kontext.

Die aktuelle Control-Ansicht verwendet die rohe gemessene L1-Bewertung. Ein
konsolidiertes Staging-Overlay ist nicht Bestandteil dieser Stufe.

`loaded_at` bezeichnet den Zeitpunkt, an dem die API den gespeicherten Snapshot
eingelesen hat, nicht den aktuellen Browserabruf. „Ansicht aktualisieren“ lädt
diesen bereitgestellten Stand erneut; es startet keine neue Messung und keinen
Intake. Ergebnis- und Messzeitpunkte werden getrennt angezeigt. Eine nicht
verifiziert verfügbare Quellrevision wird nicht
durch einen Link auf `main` ersetzt. Pfad und SHA-256 bleiben lesbar. Originale
CI-Artefakte können abgelaufen oder zugriffsgeschützt sein; eine Linkanzeige
bescheinigt keine erneute Prüfung ihrer Erreichbarkeit.

## Gestaltung und Zugänglichkeit

Die Oberfläche verwendet Carbon für unter anderem Header, Tabs, Tabellen,
Suche, Filter, Status-Tags, Accordion und Fehlermeldungen. AXIOM ergänzt eine
ruhige helle Gestaltung und die fachliche Statussemantik. Carbon-Schriftdateien
sind deaktiviert; die Systemschrift erzeugt keine externe Schriftanfrage.
Im Anwendungsbetrieb gibt es keine erforderlichen CDN- oder Font-Dienste.

Status ist mit Text erkennbar. Kernansichten besitzen Tastaturziele, sichtbaren
Fokus, beschriftete Felder und eine responsive Darstellung. Die Anwendung
behauptet damit noch keine vollständige WCAG-2.2-AA-Konformität; dazu gehört eine
vollständige manuelle und technische Abnahme der tatsächlichen Nutzerabläufe.

Geschützte Daten, Mehrbenutzerbetrieb und persistente Audits benötigen eine
gesonderte Identitäts- und Berechtigungsgrenze. Diese öffentliche lesende Stufe
erweitert keine Datenfreigabe.
