# AXIOM Control Center · lesender Einstieg

Die nachfolgende Snapshotansicht und der geschützte V2.1-Runtimebereich haben
unterschiedliche Daten- und Auftragsverträge. Originalupload, Wiederaufnahme,
SCM-/CI-Aufnahme und Messbewertung sind im
[Streaming-/Measured-Leitfaden](../../docs/operations/guides/axiom-v2.1-streaming-measured.md)
beschrieben. Maßgeblich für den gesamten Entwicklungsstand bleibt das
[V2.1-Goal](../../docs/operations/planning/axiom-v2.1-goal-and-status.md).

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
- Im geschützten Modus mit dem Organisationskonto anmelden, die vom Server
  freigegebenen Repositories lesen und die lokale Control-Center-Sitzung beenden.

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
Nachweisreferenzen, Sessionvertrag, CSRF-Abmeldung und sichere Hash-Rückkehr aus. Die synthetischen Fixtures unter
`tests/` werden ausschließlich von Tests importiert. Die Anwendung lädt ihre
Daten immer über die API.

Mit installierten Python-Abhängigkeiten der Management-API steht zusätzlich ein
Integrationstest gegen die tatsächlichen öffentlichen Repository-Daten bereit:

```bash
npm run test:integration
```

Der erste Test startet einen eigenen temporären API-Prozess mit ausdrücklich
gewähltem `AXIOM_AUTH_MODE=public` auf einem freien
Loopback-Port, rendert React in jsdom und prüft Repository → gemessener Control →
gebundener Nachweis einschließlich der gespeicherten Prüfsumme. Er beendet seine
Prozesse anschließend. Der Python-Interpreter kann mit `AXIOM_TEST_PYTHON`
explizit gewählt werden; ansonsten wird `python` verwendet. Die API benötigt
`uvicorn` und ihre unter `services/control-center-api/` festgelegten Abhängigkeiten.
Es werden weder ein vorher gestarteter Server noch Docker benötigt.

Anschließend prüft ein gezielter DOM-Test mit synthetischen Antworten die
Anmeldegrenze: keine Datenanfragen vor gültigem Sessionvertrag, fehlende Freigaben,
Sessionablauf, 401, fehlgeschlagene Abmeldung sowie verspätete erfolgreiche und
abgewiesene Anfragen einer früheren Sitzung. Eine solche Antwort darf die
geschlossene Ansicht oder eine neu geprüfte Identität nicht verändern.

Dieser Test ist ein DOM-/API-Nachweis. Er ersetzt keine Browserprüfung von Layout,
Tastaturinteraktion unter realen Browserbedingungen oder Barrierefreiheit.

### OIDC-Ablauf im echten Browser

```bash
npx playwright install --with-deps chromium
npm run build
npm run test:browser
```

Der Playwright-Test startet einen ausschließlich für Tests vorhandenen
OIDC-Anbieter mit ephemerem RSA-Schlüssel, die tatsächliche Management-API und
einen HTTPS-Proxy für den gebauten Frontend-Stand. Er durchläuft den
Authorization-Code-Ablauf mit PKCE, prüft die Rückkehr zu einem Control-Link,
Repository-Freigaben, HttpOnly-/Secure-Cookies, eine abgewiesene Abmeldung ohne
CSRF-Token, die reguläre Abmeldung und ein gültiges Konto ohne Freigaben. Die
Repository-Daten stammen aus dem Checkout. Nur die Testidentitäten und ihre
Anmeldeinfrastruktur werden für diesen Lauf angelegt.

Voraussetzungen sind `openssl`, die Python-Abhängigkeiten der API und ein
installierter Playwright-Chromium. Auch hier wählt `AXIOM_TEST_PYTHON` bei Bedarf
den Python-Interpreter; Standard ist `python`. Die Loopback-Ports 9443, 9444 und
8768 müssen frei sein. Die Anwendung nutzt `https://localhost:9443`, der
Testanbieter `https://127.0.0.1:9444`. Die getrennten Hosts prüfen den Cross-Site-
Callback mit `SameSite=Lax`; Anwendungs-Cookies dürfen den Testanbieter nicht
erreichen. Der Test erstellt Zertifikat, Client-Secret und
Repository-Grants in einem temporären Verzeichnis und entfernt sie beim Ende.
Der Browser akzeptiert ausschließlich in dieser Testkonfiguration das lokale
Testzertifikat; die API prüft den Anbieter über die explizit gesetzte Test-CA.
Produktive TLS-Prüfungen werden dadurch nicht abgeschaltet.

Tests laufen ohne Wiederholungen. Bei einem Fehler kann Playwright einen
Screenshot unter `test-results/` ablegen; Authentifizierungs-Traces und persistente
Browser-Anmeldestände werden nicht erzeugt. Eine lokal fehlende Browser-Binärdatei
oder ein blockierter Download ist kein bestandener Browsernachweis. Der
GitHub-CI-Job führt denselben Browserablauf aus.

Der Build liegt anschließend unter `dist/`. Diese Dateien müssen gemeinsam mit
einem gleichursprünglichen `/api`-Reverse-Proxy ausgeliefert werden. `npm run
preview` ist nur eine lokale Vorschau statischer Assets und stellt selbst keine
Management-API bereit. Container und reguläre Auslieferung sind im
Bereitstellungsbereich des Repositories beschrieben.

## Datenvertrag

Die lesenden Ergebnisansichten verwenden diese GET-Endpunkte:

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

### Gespeicherten CI-Lauf zur Bewertung prüfen

Öffne in der Runtime einen erfolgreichen, eigenständigen Auftrag
`verify_evidence` mit verknüpften Nachweisen. Wähle **CI-Lauf und Checkout
anzeigen**. Bei Leseberechtigung prüft das Control Center die gespeicherten
Auftragsbezüge für Scan und geprüftes Artefakt. Es zeigt Laufnummer, Versuch,
CI-Quellrevision und den für die Bewertung angegebenen Checkout getrennt an.
Die Revisionen können voneinander abweichen. Ein Checkout allein belegt
keine Ausführung.

Fehlt eine eindeutige Zuordnung, bleiben die Laufdetails ausgeblendet.
Der Abruf verwendet gespeicherte Runtime-Daten. Er löst keinen neuen CI-Lauf
aus und ändert weder den Trust noch die Freigabe. Die Identität des Produzenten
lässt sich aus dieser Anzeige allein nicht ableiten.

### Anmeldung und Sitzung

Beim Öffnen der Anwendung prüft das Frontend vor den Repository-Daten mit
`GET /api/v1/auth/session` den Anmeldestatus. Der Server entscheidet ausdrücklich
zwischen `public` und `oidc`. Im öffentlichen Modus ist keine Anmeldung nötig und
die Oberfläche bezeichnet ihn als „Öffentliche Ansicht“. Im OIDC-Modus bleiben
Repository-Ansichten ohne gültige Sitzung geschlossen. Ein nicht erreichbarer
oder unlesbarer Sessionvertrag führt ebenfalls zu einer geschlossenen
Fehleransicht.

„Mit Organisationskonto anmelden“ öffnet den festen gleichursprünglichen
Endpunkt `/api/v1/auth/login` als Seitennavigation. Der Server führt Redirect,
Codeaustausch und Tokenprüfung aus. Die Sitzung liegt in einem vom Server
gesetzten HttpOnly-Cookie. OAuth-/OIDC-Tokens werden vom Frontend weder verarbeitet
noch in Browser-Speichern abgelegt. Im `sessionStorage` kann bis zur erfolgreichen
Anmeldung ausschließlich ein geprüfter kanonischer Repository-/Control-Hash
liegen; er wird anschließend einmalig entfernt. Kann der Browser diesen Speicher
nicht nutzen, funktioniert die Anmeldung weiterhin ohne diese Rückkehrhilfe.

Die Kopfzeile zeigt den vom Server gelieferten Kontonamen und „Abmelden“.
Abmelden sendet `POST /api/v1/auth/logout` mit dem Session-CSRF-Token. Dies beendet
die lokale Anwendungssitzung; eine Sitzung beim Identitätsanbieter kann bestehen
bleiben. Bei einer nicht bestätigten Abmeldung bleiben die Ergebnisdaten
ausgeblendet. „Abmeldung erneut versuchen“ prüft die Sitzung intern neu und
wiederholt die Abmeldung, ohne die Datenansicht wieder zu öffnen.

Sessionablauf und 401 schließen die gesamte Repository-/Control-Ansicht.
Rückkehr zum Tab prüft den Status erneut. Sitzungswechsel brechen laufende
Datenanfragen ab; zusätzliche Generationsprüfungen ignorieren verspätete
Antworten. Ein bestätigter Logout kann andere Tabs derselben Anwendung per
`BroadcastChannel` ebenfalls schließen. Dabei werden weder Identitäten noch
Tokens oder Ergebnisdaten übertragen.

Die API filtert das Repository-Verzeichnis und prüft jeden direkten Repository-
und Control-Zugriff. Das Frontend berechnet keine Rollen oder Freigaben.
Ein angemeldetes Konto mit leerer Liste erhält „Keine Repositories freigegeben“.
Ein nicht zugänglicher oder unbekannter direkter Prüfgegenstand bleibt eine
neutrale 404-Anzeige. Die Serverkonfiguration und HTTPS-Auslieferung sind in der
API- und Bereitstellungsanleitung beschrieben; der lokale HTTP-Vite-Server dient
der öffentlichen Entwicklung und ersetzt diese Grenze nicht.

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

Die Identitätsstufe schützt die lesende Anwendung über die Servergrenze.
Persistente Audits, Audit-Schreibaktionen und operative Steuerung sind weiterhin
eigene Entwicklungsschritte. Die angezeigten Ergebnisdaten bleiben gespeicherte
öffentliche Projektionen; eine Anmeldung macht daraus keinen Livezustand.
