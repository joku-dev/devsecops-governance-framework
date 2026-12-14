# AXIOM V2.1 — lokales Betreiberprofil und Readiness

Dieser Leitfaden bündelt die vorhandenen Betriebsverträge für die lokale
V2.1-Prüfung. Das Profil `axiom-v2.1-local-single-host/1` beschreibt einen
verifizierten installierten Paketstand, getrennte API-/Workerprozesse auf
demselben Host und einen privaten Zustandsbereich. Die Datenbankachse wird
explizit als SQLite oder PostgreSQL erfasst. Anzahl der API-/Workerprozesse,
Betriebssystem, Architektur, Python-/Datenbankversion, Paketrevision und
Konfigurationsbudgets gehören zu jedem tatsächlichen Nachweis.

Das Profil ergänzt die [native Betriebsanleitung](axiom-v2-runtime-platforms.md)
und den [Streaming-/Recoveryvertrag](axiom-v2.1-streaming-measured.md).
Synthetische Eingaben, Testsignierer und simulierte Anmeldung sind beim lokalen
Meilenstein zulässig und werden einzeln gekennzeichnet. Die benötigten realen
SCM-/CI-/IdP-Ziele und menschlichen Freigaben bleiben eigene Abnahmebedingungen.
Der Modus bleibt wie beauftragt report-only.

## Grenzen erfassen

Die folgenden Werte sind vorhandene Zulässigkeitsgrenzen. Ein tatsächlicher
Kapazitätsnachweis benennt zusätzlich seine Eingabegröße, Umgebung, Quelle und
Ausführung. Eine kleine Archivprüfung, ein SQLite-Restore und eine
PostgreSQL-Prüfung behalten ihre jeweiligen Geltungsbereiche.

| Bereich | Vorhandener Vertrag | Maßgebliche Quelle |
| --- | --- | --- |
| Job-/HTTP-JSON | 24 MiB einschließlich JSON-/Base64-Darstellung | `contracts.py`, `runtime_api.py` |
| Jobübersicht | höchstens 100 Einträge je Abfrage | `jobs.py` |
| Workerlease | standardmäßig 300 s mit Erneuerung; Leaseverlust und Abbruch bleiben eigene Zustände | `jobs.py` |
| Recoveryinventur | höchstens 10.000 Jobs; vollständige Wartungsinventur im exklusiven Betriebsmodus | `recovery.py` |
| Dauerhafte gemeinsame Anmeldung | insgesamt 2.304 Sessions und Loginflows; der native Bootstrap verwendet 900 s TTL, zusätzlich durch Tokenablauf begrenzt | `shared_identity.py`, `bootstrap.py` |
| Kleine Evidenz | der native Bootstrap verwendet 16 MiB je Objekt | `evidence.py`, `bootstrap.py` |
| Quellenimport | 16 MiB Eingang, höchstens 100.000 Anforderungen; benötigtes PDF-Profil separat installieren | `sources.py`, [Importanleitung](versioned-source-import.md) |
| Kleine CI-Archive | 16 MiB und 256 Mitglieder | `ci_artifacts.py` |
| Streaming-Originale | ausdrücklich konfiguriertes Gesamtquota; höchstens 2 GiB + 128 MiB je Original im beschriebenen großen Profil | `originals.py`, Streaminganleitung |
| Großes CI-Profil | höchstens 2 GiB je Mitglied; Expansion separat, im Referenzausschnitt 16 GiB | `ci_original_jobs.py`, Streaminganleitung |
| Streaming-Snapshot | explizites Bytebudget; kryptographische Obergrenze 64 GiB − 32 Byte; standardmäßig 100.000 Dateien und 1.000.000 Zeilen je Tabelle | `streaming_snapshots.py` |
| Datenbankzugriff | SQLite-Verbindungs-/Busywartezeit 30 s; PostgreSQL-Verbindungsaufbau 10 s | `store.py` |

Die Runtimequellen liegen unter `scripts/lib/axiom_runtime/`, die API-/Identity-
Quellen unter `services/control-center-api/axiom_control_center/`. Der separate
Snapshot-Webbetrieb verwendet eigene prozesslokale Sessions/Flows; dessen
256-/2.048-Grenzen werden nicht als zusätzliche Kontingente des dauerhaften
gemeinsamen Stores gezählt.

Für Originale, verschlüsselte Objekte, temporäre Prüfdateien und frische
Wiederherstellungsziele ist Platz für gleichzeitig vorhandene Kopien einzuplanen.
Snapshotbudgets, Originalquota und Objektgrenzen decken unterschiedliche Daten ab.
Eine Jobliste mit 100 Zeilen beweist keine vollständige Queueinventur. Eine
allgemeine Queuegröße, Aufbewahrungsdauer, Datenbankgröße oder Durchsatz-SLA wird
hier nicht eingeführt. Mehrere Worker behalten ihre nachgewiesenen Lease-/Fence-
und Parallelitätsverträge; jede Lastmessung erfasst ihre tatsächliche Anzahl.

## Signale richtig lesen

| Signal | Aussage und weiterer Nachweis |
| --- | --- |
| `check-config` | Prüft die private Konfiguration und meldet ausdrücklich, dass Datenbank- und Dienstgesundheit nicht geprüft wurden. |
| `GET /api/runtime/v1/health` | Öffentliche Liveness: der Runtime-HTTP-Pfad antwortet. |
| Authentifiziertes `GET /api/runtime/v1/capabilities` | Konfigurierte Plattform-/Adaptermerkmale und aktuelle rollenbezogene Sicht; erfolgreiche Anbieterkommunikation wird separat nachgewiesen. |
| Authentifizierte Repository-/Job-/Event-/Artefaktlesepfade | Prüfen die tatsächlich gespeicherten Daten und Berechtigungen im benannten Ziel. |
| `GET /api/v1/health` im öffentlichen Snapshotbereich | Benötigt die passende öffentliche Projektion. Ein reines natives Prüfpaket kann diesen Bereich bewusst auslassen; der Scope muss das ausweisen. |
| Tatsächlicher Workerauftrag | Belegt die benannte dauerhafte Arbeit einschließlich Fehler-/Abbruchverhalten. Ein Workeraufruf verarbeitet vorhandene Aufgaben und ist daher kein unverbindlicher Health-Ping. |

Die Konfigurationsprüfung läuft im verifizierten Installationsverzeichnis:

```bash
python scripts/axiom_runtime.py check-config --config /absolute/operator/runtime.json
```

Ein lokaler Readinessnachweis verbindet diese Signale mit einem tatsächlich
ausgeführten, zulässigen Prüfauftrag, dem erwarteten Modus und den benötigten
Zielversionen/Fähigkeiten. Er enthält auch fehlende Identitäten, unzulässige
Profile, überschrittene Grenzen und gestörte Abhängigkeiten. Die CLI gibt
begrenzte Fehlercodes wie `runtime_configuration_or_operation_failed` oder
`runtime_os_error_<errno>` aus; private Konfiguration, Schlüssel und Rohfehler
gehören nicht in öffentliche Diagnosen oder Messbelege.

## Erhaltene Readinessberichte verwenden

Die drei vorhandenen Projektionen beantworten unterschiedliche Fragen:

- [Blocking Readiness](../status/blocking-readiness.md) verbindet die benannten
  automatisierten Voraussetzungen mit der separat aufgezeichneten Entscheidung.
  Explizite Commitidentitäten und der belegbare Baselinepin gehören zur Prüfung.
- [Multi-Consumer Readiness](../status/multi-consumer-readiness.md) prüft
  strukturelle Verbraucher-/Pfadisolation und Konsistenz. Optionale Domänen bleiben
  optional; dieser Bericht erteilt keine Frische- oder Produktionsfreigabe.
- `generate_portfolio_onboarding_status.py` zeigt Registryziel, aufgezeichneten
  Modus und zeitbezogenen Evidenzzustand. Seine Anzeige aktiviert keinen Modus.
  Der Repository-Onboardingscanner ergänzt heuristische Hinweise auf vorhandene
  Dateien und CI-Marker.

Die Generatoren laufen im vollständigen Governance-Checkout. Quell-/Zielbezüge,
Modus, Frische und Diagnosen werden aus den tatsächlichen Eingaben beurteilt;
Regeneration aktualisiert keine historischen Producerdaten. Die vollständige
O28-Abnahme verlangt den verbundenen Nachweis der benötigten Wirkungen. Die
[Messanleitung](../agents/axiom-v2.1-measurement.md) bewahrt stabile Kriterien-IDs,
historische Stichtage und getrennte lokale/vollständige Profile.
