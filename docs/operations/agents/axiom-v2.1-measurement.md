# AXIOM V2.1 — Messung im VS-Code-/Codex-Alltag

Der [Beschluss zum Kernprodukt vom 16. Dezember 2026](../planning/axiom-v2.1-goal-and-status.md#16-dezember-2026-lieferumfang-des-kernprodukts)
legt den Lieferumfang für die Messbaseline **1.1** fest. Auf dem
Integrationsbranch aktiviert `--core` diese Fassung. Der Recorder erzeugt sie
reproduzierbar aus der unveränderten Baseline 1.0, dem eingefrorenen Inventar
und `measurements/axiom-v2.1/scope-changes/2026-12-16-core.json`. Er prüft die
SHA-256-Werte der Eingaben und der aufgelösten Definition vor dem Import.

| Profil 1.1 | Technische Outcomes | Technische Kriterien | Pflichtkriterien |
| --- | ---: | ---: | ---: |
| `local` | 29 | 58 | 13 |
| `full` (Kernprodukt) | 31 | 63 | 15 |

Beide Profile teilen sich die fachlichen IDs. O32 bleibt im historischen
Verzeichnis und ist für die spätere Unternehmensqualifikation reserviert.
O21, HTTPS und die reale O19-Abnahme im Kern bleiben erforderlich. Für positive
O30- und O31-Nachweise sind im Feld `environment.provider` die Werte `github`
bzw. `github-actions` und echte Runtimeprüfungen erforderlich. G06-C2 prüft
das benannte Kernprofil. Die acht zurückgestellten Einstiegspunkte bleiben
sichtbar. 202 der 210 Inventareinträge gehören zum Kern.

Ohne `--core` bleibt die ursprüngliche Baseline 1.0 mit 32 Outcomes und
65 technischen Kriterien im Vollprofil verfügbar. Ein neuer Store startet
ohne aktuelle Nachweise. Jede Übernahme erfordert eine neue Prüfung der
Anwendbarkeit. `compare` liefert bei einem Wechsel der Baseline
`scope_changed=true` und `current_verified_delta=null`. Frühere Ergebnisse
bleiben dem damaligen Lieferumfang zugeordnet.

Die Implementierung heißt `axiom-measurement-infrastructure/1.0`. Bei ihrer
Einrichtung fehlten der ursprüngliche Skill `measure-development-progress`
0.2.0 und seine Originalskripte. `installation.json` und frühere Messstände
bewahren diesen historischen Befund unverändert.

`profile-inputs`, `snapshot`, `compare` und `calibration` sind eigene
Projektfunktionen. Der Recorder führt keine Originalskripte aus und prüft nicht,
ob der Skill auf dem jeweiligen Rechner installiert ist. Neue Profileingaben,
die CLI-Zusammenfassungen von `profile-inputs` und `checkpoint` sowie neue
Einrichtungsproben melden deshalb
`original_skill_validation: not_run_by_project_recorder`. Das bezeichnet den
Ausführungsumfang des Recorders; es behauptet weder aktuelle Nichtverfügbarkeit
noch eine ausgeführte Skill-Validierung.

Eine gesonderte Ausführung der Originalskripte benötigt ihren eigenen Nachweis
mit Methoden-/Skriptversion, Eingabe- und Quellenbindung sowie tatsächlichen
Befehlen und Ergebnissen. Eine strukturelle Prüfung übersetzter Eingaben
bestätigt deren Konsistenz, authentifiziert aber keine zugrunde liegenden
Testnachweise. Sie schreibt frühere Snapshots und deren damaligen
Validierungsstatus nicht um. Die Installation des Skills allein startet keine
Erfassung oder automatische Validierung.

## Einmal starten

Im geöffneten Arbeitsbaum auf `feat/axiom-v2.1`, mit Python 3.10 oder neuer:

```bash
python3 scripts/axiom_measurements.py --core init \
  --boundary measurements/axiom-v2.1/capture-boundary.json
python3 scripts/axiom_measurements.py --core regime \
  measurements/axiom-v2.1/regime-template.json
python3 scripts/axiom_measurements.py --core profile-inputs \
  --output-dir .axiom-measurements/core-1.1/inputs
```

Das erste Initialisieren setzt den tatsächlichen Beginn eines neuen Messfensters.
Wiederholtes Initialisieren setzt ihn nicht zurück. Modell, Kontext, Reasoning
und menschliche Kapazität bleiben im ersten Regime unbekannt. Für eine Änderung
eine neue Regime-ID mit tatsächlichen Werten und Änderungsgrund registrieren;
das alte Regime wird nicht überschrieben. Unbekannte Vergleichbarkeit/Kapazität
sperrt Prognosen.

SQLite liegt lokal unter `.axiom-measurements/core-1.1/ledger.sqlite3`, ist ignoriert und
privat. Für einen abweichenden Ort verwende bei jedem Aufruf
`--core --store /privater/pfad/ledger.sqlite3`. Der Kernmodus ignoriert
die Umgebungsvariable des bisherigen Recorders. Setze sie für den
Review-Runner separat auf denselben Pfad. Der ursprüngliche Store unter
`.axiom-measurements/ledger.sqlite3` bleibt getrennt.
Parallel schreibende Agenten verwenden Transaktionen statt gemeinsamer JSONL-Appends.

## Codex-Aufrufe und Reviews

Einen **ohnehin beabsichtigten** JSON-Codex-Aufruf durch den Recorder starten:

```bash
python3 scripts/axiom_measurements.py --core run \
  --outcome AX21-O27 --criterion AX21-O27-C1 \
  --regime AX21-local-initial --timeout 3600 \
  --client-version '<tatsächliche Ausgabe von codex --version>' \
  -- codex exec --json 'Dein eigentlicher Arbeitsauftrag'
```

Der Wrapper erfasst Launch, Fortsetzung, empfangene terminale Turn-Usage und
Prozessabschluss. Danach schreibt er automatisch getrennte lokale/vollständige
Messstände mit gleichem Stichtag. Er startet keine zusätzlichen Modellaufrufe.
Blockierte oder abgeschlossene Episoden müssen ausdrücklich entsperrt bzw.
wieder geöffnet werden. Bereits begonnene historische Arbeit erhält keinen
erfundenen Gesamtstart; der erste beobachtete Zeitpunkt bleibt davon getrennt.

Der bestehende optionale `scripts/run_agent_reviews.py`-Runner schreibt jetzt bei
ausdrücklich ausgeführten Reviews automatisch private Usage-Metadaten pro Rolle,
auch vor ungültigen Antworten und bei Prozessfehlern. Sein Prepare-only-Standard,
`--execute`, Read-only-Sandbox, keine automatischen Retries und das CI-Verbot für
Live-Provideraufrufe bleiben bestehen. Für dieselbe zentrale Inventur:

```bash
export AXIOM_MEASUREMENT_STORE="$PWD/.axiom-measurements/core-1.1/ledger.sqlite3"
export AXIOM_MEASUREMENT_CLIENT_VERSION='<tatsächlich geprüfte Clientversion>'
# Anschließend nur den ohnehin autorisierten Review-Runner verwenden.
```

Gemeinsame Planung/Reviews bleiben zunächst einmaliger `shared_role_review`-
Overhead. Mit `allocate datei.json` lässt sich eine Beobachtung genau einmal
unter dokumentiertem `single_owner_v1` einem Outcome/Kriterium zuweisen; der
Originaldatensatz bleibt erhalten. Eine Capture darf nicht mehrfach vollständig
auf verschiedene Outcomes verteilt werden. Elternaggregat plus Kindcapture oder
Turn-/Leaf-/kumulative Überlappungen werden verweigert, solange ihre Abdeckung
nicht getrennt ist. Kumulative Werte werden nicht zu additiven Summen addiert.

Nach einem Recorderabbruch bleiben bestätigte SQLite-Metadaten lesbar. Fehlende
Terminals sind offene Ausführungen. Der vorbestehende private Review-Rohstream
bleibt an seinem privaten Ort; er gehört nicht in den Messindex. Einen einzelnen
vorhandenen geordneten Codex-CLI-Stream kann man mit `import-codex` übernehmen:

```bash
python3 scripts/axiom_measurements.py --core import-codex /privater/pfad/events.jsonl \
  --capture-id stabile-capture-id --execution-id stabile-execution-id
```

Bei Wiederholung dieselben IDs verwenden. Widersprüche werden abgewiesen, nicht
aufaddiert. Dieser Projektimporter heißt `axiom-codex-terminal-turn/1`; er ersetzt
keine validierte Original-Skill-Importerinstallation. Codex-Turn-Aggregate sind
keine nachgewiesenen einzelnen Leaf-Modellaufrufe. Input enthält Cache-Anteile,
Output gegebenenfalls Reasoning-Anteile; diese werden nicht nochmals addiert.
Fehlende Zähler bleiben `null`, auch bei fehlgeschlagenen/abgebrochenen Turns.

## Kriterien, Arbeitsereignisse und CI

`evidence datei.json` nimmt inspizierte Kriterienreceipts mit Outcome/Kriterium,
Profil, Ergebnis (`pass/fail/skip/unknown`), tatsächlicher Source-/Tree-Bindung,
Umgebung, Ausführungs-ID und prüfbarer Quelle auf. Der aktuelle Stand kann nur
durch anwendbare Belege geschlossen werden; eine schmutzige oder abweichende
Quelle wird nicht als exakter früherer Pass behandelt. Ein Container-Pass ersetzt
kein natives Paketprofil, ein Test-IdP nicht O32 und synthetischer Consent nicht
die volle reale Lifecycle-Autorität.

`synthetic=true` bezeichnet erfundene Mess-/Usage-/Ergebnisrecords einer
Einrichtungsprobe. Solche Records bleiben von Projektabschluss und Durchsatz
ausgeschlossen. Ein tatsächlich ausgeführter Produkt-Test mit Testdaten ist
ein realer Ausführungsnachweis (`synthetic=false`); seine Grenzen gehören separat
in `environment.fixture_usage`. Dort benennen optionale boolesche Felder
`identity`, `provider`, `input_data`, `consent` und `signing_key` die verwendeten
Fixtures. Fehlende Angaben sind unbekannt, nicht automatisch `false`.
Test-IdP und synthetische Eingaben dürfen die dafür zugelassenen lokalen
technischen Kriterien belegen. Ein kontrollierter Provider belegt keine echte
Zielmatrix, Testidentität keinen echten IdP und synthetischer Consent keine
menschliche oder vollständige reale Lifecycle-Freigabe. Die Metadaten selbst
authentifizieren weder einen Lauf noch eine Freigabe; Quelle, Verhalten und
Anwendbarkeit müssen weiterhin geprüft werden.

Snapshots zeigen unter `criterion_evidence` die jeweils ausgewählten Receipts
mit Quellbindung, Ergebnis, Anwendbarkeit, Messprobenkennzeichnung und getrennten
Fixtureangaben. So bleibt ein bestandener älterer Komponentenlauf sichtbar,
auch wenn er den aktuellen Stand nicht schließt. Ein neuer Quellenstand oder
ein schmutziger Arbeitsbaum wird dadurch nicht automatisch freigegeben.
Eine korrigierte Klassifikation erhält eine neue Evidence-ID und eine erläuterte
Bezugnahme auf den alten Record; bestehende Records werden nicht überschrieben.
Das liefert keinen neuen Implementierungsdurchsatz und keine neue Ausführung.

`collect-ci export.json --mappings mappings.json` importiert bereits ausgeführte
GitHub-REST-Exporte und zugehörige inspizierte Kriterienzuordnungen. Es startet
keine CI und benötigt selbst keine Tokens. Der versionierte
`measurements/axiom-v2.1/evidence/ci-refresh-27569d58.json` enthält die tatsächlich
erneut gelesenen 14 Workflow-Läufe (13 success/1 failure), 27 Checks
(24 success/2 failure/1 skipped) und die gleiche Tree-ID von Branch und Test-Merge.
Ohne Kriterienmapping gibt es daraus keinen technischen Fortschritt. Der
Collector behält alle Run-/Attempt-Identitäten; für denselben Lauf zählt die
neueste relevante Versuchsaussage statt eines nachträglich importierten alten Passes.
Testsemantik, übersprungene Zielprüfungen, Checkout-/Artefaktbindung und reale
Umgebungsqualifikation müssen im Mapping weiterhin inspiziert werden.

`event datei.json` erfasst `ready`, `started`, `continued`, `blocked`, `unblocked`,
`candidate`, `technically_verified`, `reopened`, `invalidated` und `scope_changed`.
Jedes Ereignis bindet Outcome, Episode, Ausführung, Regime, Zeitpunkt und Quelle.
Technische Verifikation benötigt passende Pass-Belege für **alle** Kriterien des
Profils. `verification_origin` trennt `new_work`, `evidence_discovery` und
`reverification`. Wiederöffnen erzeugt eine verknüpfte neue Episode; alte Arbeit
bleibt sichtbar. Beispielrecords und ein vollständiger Ablauf entstehen im
synthetischen Probelauf unten.

## Messstände und Prognosen

```bash
python3 scripts/axiom_measurements.py --core checkpoint
python3 scripts/axiom_measurements.py --core usage-report
python3 scripts/axiom_measurements.py --core compare voriger-local.json neuer-local.json
```

In VS Code unter **Tasks: Run Task** nach **AXIOM V2.1 · Messbaseline 1.1**
suchen. Die drei Aufgaben initialisieren den separaten Store, erstellen
beide Messstände oder prüfen die Einrichtung mit synthetischen Daten.
Den Regime-Eintrag für den Wrapper einmalig wie oben anlegen. Das Öffnen
des Ordners löst keine Erfassung aus. Der Wrapper erstellt beim Abschluss
automatisch beide Messstände. Ohne Wrapper dient `checkpoint` als manueller
Abschluss einer Arbeitssitzung.

Perioden sind exakt `period_days × 24h` in UTC, einschließlich null
Erstverifikationen. Europe/Berlin dient der Anzeige. Bürgerliche Wochen über eine
Zeitumstellung werden nicht als 168 Stunden unterstellt. Historisch schon
belegte Outcomes, neu gefundene alte Evidenz und Rework erhöhen nicht erneut den
Erstverifikationsdurchsatz. Agenten-/Prozesszeiten werden nicht als menschliche
Stunden oder Lieferkalender ausgegeben; Summe und Vereinigungsintervall paralleler
Ausführungen bleiben getrennt. Unbeobachteter aktiver Aufwand bleibt unbekannt.

Jeder Snapshot führt getrennte Readiness für technischen Scope, Kalender und
Token. Das v0.2-Tokenmodell unterstützt keinen bereits begonnenen, blockierten,
Candidate-/Reopen-/Invalidated-Rest und keinen Rest mit vorhandener Evidenz/Usage.
Für den aktuellen AXIOM-Rest gibt es **keine numerische Tokenprognose**.
Mehr Daten allein beseitigt diese Modellgrenze nicht. Einfache gleiche Gewichte
machen Outcomes nicht vergleichbar; Durchsatz wird nicht mit Agentenzahlen
multipliziert. Es gibt keine Aussage zu Rechnung, Abo-Guthaben oder Tokenbudget.

`forecast datei.json` archiviert einen prospektiven, an Snapshot/Scope/Regime/
Kohorte gebundenen Prognoserecord. Jetzt werden blockierte Records mit
`p50/p85=null` und Gründen archiviert. Zahlen eines später separat qualifizierten
Modells benötigen passende Readiness und den vollständigen Restbestand; MC-07
berechnet keine Zahlen. `observe datei.json` erhält completed/open/scope_changed
einschließlich später Abschlüsse. `calibration` trennt Kohorten und behält immer
`calibration_claim=not_established`, solange keine separate belastbare Kalibrierung
vorliegt. Prognosen werden nicht nach dem Ergebnis rekonstruiert/überschrieben.

## Einrichtung prüfen

```bash
python3 -B -m unittest tests.test_axiom_measurements tests.agent_harness.test_agent_execution
python3 scripts/qualify_axiom_measurements.py --core
```

Der zweite Befehl erzeugt einen neuen getrennten `SYNTHETIC-probe-*`-Store unter
`.axiom-measurements/`, zwei Profile, einen Block-/Resume-/Reopen-Ablauf,
echte kleine Python-Prozesse mit Erfolg und Timeout, idempotenten Import,
eine blockierte Prognose und ihre Beobachtung. Die gezielten Tests ergänzen
Cancellation, Nonzero-Exit, hartes Recorderende sowie JSON-/Schema-/Scopefehler.
Es werden **keine echten Modellaufrufe** gestartet. Das ist Infrastrukturprüfung,
keine Produkt-, Quellen- oder menschliche Gesamtannahme.

## Verbleibende Erfassungslücken

Der versionierte [Einrichtungsnachweis](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/measurements/axiom-v2.1/qualification-20261212.json)
und die [Fixture-Qualifikation](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/measurements/axiom-v2.1/evidence/fixture-metadata-qualification-20261212.json)
trennen Implementierung und tatsächlich ausgeführte Infrastrukturprüfungen:

| MC | Eingerichteter Weg und gezielter Nachweis | Grenze |
| --- | --- | --- |
| MC-01 | Unveränderte Baseline, 32 Outcomes, 65 Kriterien, 210 Inventar-IDs; Referenzaudit und getrennte Profile | Original-Skill-Prüfung ist eine gesondert nachzuweisende Ausführung |
| MC-02 | Kriterienreceipts, CI-Export, Versuchs-/Source-Auswahl, getrennte Fixtureangaben und sichtbare ausgewählte Evidenz | Fachliche Zuordnung benötigt Prüfung; kein automatisches CI-Polling |
| MC-03 | Start, Blockierung, Fortsetzung, Verifikation und verknüpftes Reopen; unbekannter Altstart bleibt unbekannt | Manuelle Arbeitsgrenzen brauchen Ereignisse |
| MC-04 | Prozesswrapper und Reviewhook sichern empfangene Usage vor Antwortvalidierung; Fehler, Timeout, SIGINT und Recorderabbruch geprüft | Nicht gesendete Usage bleibt unbekannt |
| MC-05 | Getrennte Turn-/Leaf-/kumulative Ebenen, Reimport und Konfliktprüfung, einmalige Overheadzuordnung | IDE-/Collaboration-Aufrufe außerhalb der Hooks fehlen |
| MC-06 | Wiederholbare lokale/vollständige Snapshots, feste UTC-Nullperioden und Regime | Keine erfundenen historischen Aufwände oder Kalenderdauer aus Agentensummen |
| MC-07 | Getrennte Readiness, unveränderliche Prognose und spätere offene/späte/geänderte Beobachtung | Keine numerische Prognose für den begonnenen AXIOM-Rest; Kalibrierung offen |

- Diese bereits laufende IDE-/Chatunterhaltung und Collaboration-Tool-Subagenten
  werden von den lokalen Prozesshooks nicht automatisch beobachtet. Andere Web-,
  IDE- und API-Aufrufe außerhalb der Einstiegspunkte fehlen ebenfalls.
- Usage, die ein Client nicht sendet, bleibt unbekannt. Ohne explizite Clientversion
  bleibt die konkrete Clientsemantik ungeprüft. Ein Turn ist kein Leaf-Call-Roster.
- Historische Starts, Tokens, menschliche/aktive Agentenstunden und Warteintervalle
  werden nicht aus Commits, PRs oder CI-Laufzeiten erfunden; Work-Events müssen an
  der tatsächlichen Arbeitsgrenze gepflegt werden.
- Der CI-Collector braucht explizite Exporte/Receipts und fachliche Kriterien-
  Zuordnungen; er verfolgt keine neuen Runs im Hintergrund. Manuelle Nachweise
  bleiben deklarierte, zu prüfende Evidenz.
- Historische Baseline-Verweise können auf externe Scratch- und ursprüngliche
  Snapshotdateien zeigen. Der Referenzaudit benennt deren Verfügbarkeit zum
  jeweiligen Prüfzeitpunkt. Der Einrichtungsnachweis dokumentiert die damals
  fehlenden Originalskripte; spätere Installation oder gesonderte Ausführung
  erhalten einen eigenen Nachweis. Statistische Kalibrierung bleibt offen.
