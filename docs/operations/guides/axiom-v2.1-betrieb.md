# AXIOM V2.1 installieren und betreiben

**Bezugsstand** [Integration vom 31. Dezember 2026](https://github.com/joku-dev/devsecops-governance-framework/commit/86cd3d95df3a0ff9e64d371032a77999be33f256) · [Bedienung](axiom-v2.1-bedienung.md) · [Architektur](../../governance/architecture/governance-as-code-system-architecture.md#axiom-v21)

Wer die geschützte Runtime mit Control Center betreiben will, beginnt hier. Für einen vorhandenen Workbench-Dienst gelten die [Workbench-Installation](linux-vm-installation.md) und ihr [eigener Wiederanlauf](portable-vm-update-and-recovery.md). Den öffentlichen [Lesepiloten](control-center.md) kann man unabhängig davon verwenden.

## Vor dem ersten Start

| Entscheidung | Lokaler Test | Gemeinsamer Betrieb |
| --- | --- | --- |
| Ziel und Daten | macOS oder isoliertes Linux, SQLite als Referenz, gekennzeichnete Testdaten | Freigegebenes Ziel, PostgreSQL, getrennte private Ablage für Originale |
| Identität | Für den [lokalen Meilenstein](axiom-v2.1-local-operating-profile.md) darf ein Test-IdP die Anmeldung simulieren | Bestätigter IdP, geprüfte Rollen je Repository und HTTPS |
| Nachweis | Testsignaturen, Testkonten und synthetische Ergebnisse benennen | Paket, Herausgeber, Konfiguration, Zielprofil und Freigabe einzeln belegen |

1. Den freigegebenen Zielhost, freien Port, Datenbank, privaten Speicher für Zustand und Originale sowie eine getrennte Sicherungsablage festlegen. Installationskennung, Paketkennung, Revision und Verantwortlichen im privaten Betriebsprotokoll erfassen.
2. Das signierte Archiv mit Control-Center-Webbuild, die unabhängige Vertrauensliste und den vertrauenswürdigen Prüfcontroller bereitstellen. Die [Paketbeschreibung](axiom-v2-runtime-platforms.md#build-and-verify-an-immutable-package) trennt Herstellung beim Herausgeber von der Installation. Der Zielhost benötigt keinen privaten Herausgeberschlüssel.
3. Private Runtime-Konfiguration mit Datenbank, Speichergrenzen, Repository-IDs, Provider-Zuordnungen und Identität bereitstellen. Schlüssel, Konfiguration, Daten und virtuelle Umgebung außerhalb des unveränderlichen Pakets halten. Die [Kapazitätsgrenzen](axiom-v2.1-streaming-measured.md#configure-explicit-capacity) vor großen Importen prüfen.
4. Signatur, Inhalte und erwartete Release-ID prüfen. Bei unbekanntem Herausgeber, Prüfsummenfehler oder abweichendem Zielverzeichnis anhalten. Die Installation eines neuen Pakets über eine vorhandene Instanz ist ein [Paketwechsel](#paketwechsel).

## macOS

Unter [Native macOS](axiom-v2-runtime-platforms.md#native-macos) stehen die Befehle für `extract` und die hashgebundene Installation. Python 3.13 verwenden. Für jede Release-ID ein eigenes Codeverzeichnis und eine eigene virtuelle Umgebung anlegen. Die folgenden Beispiele setzen vorhandene absolute Pfade in `RELEASE`, `VENV` und `CONFIG` voraus. `CERT` und `KEY` bezeichnen die TLS-Dateien des Servers. Die Variablen in beiden Terminals setzen.

**Terminal 1** prüft die Konfiguration. Nur bei Erfolg startet es die API auf der lokalen Schnittstelle.

```bash
"$VENV/bin/python" "$RELEASE/scripts/axiom_runtime.py" check-config \
  --config "$CONFIG" --tls-cert-file "$CERT" --tls-key-file "$KEY" &&
"$VENV/bin/python" "$RELEASE/scripts/axiom_runtime.py" serve \
  --config "$CONFIG" --tls-cert-file "$CERT" --tls-key-file "$KEY"
```

**Terminal 2** startet den Worker für dieselbe Installation. Der API-Schlüssel bleibt beim Server.

```bash
"$VENV/bin/python" "$RELEASE/scripts/axiom_runtime.py" worker --config "$CONFIG"
```

Im lokalen Test ohne natives TLS gilt das getrennte Loopback-Beispiel der [Plattformanleitung](axiom-v2-runtime-platforms.md#native-macos). Für den Browser die konfigurierte HTTPS-Adresse verwenden. Ein erfolgreicher CLI-Start belegt noch keine Anmeldung.

## Ubuntu

Das [native Playbook](axiom-v2-runtime-platforms.md#automated-linux-vm-installation) unterstützt Ubuntu 24.04 und 26.04 auf amd64 und arm64. Das Inventar muss genau den vorgesehenen Host in der Gruppe `axiom` enthalten. SSH-Hostschlüssel vorher bestätigen. Für Ansible und die Signaturprüfung die dort angegebenen getrennten Python-Umgebungen verwenden.

1. Im privaten Variablensatz Archiv, SHA-512, Vertrauensliste, Controller-Python, Runtime-Konfiguration, TLS und PostgreSQL-Ziel festlegen. Lokales PostgreSQL ist die Voreinstellung. Bei externer Datenbank die lokale Bereitstellung ausdrücklich ausschalten.
2. `ansible-playbook -i "$INVENTORY" infra/ansible/runtime.yml -e "@$VARS" --check` aus dem vertrauenswürdigen Checkout ausführen. Ziel, Dienstnamen und bestehende Installation separat prüfen. Der Prüflauf deckt Paket und TLS-Voraussetzungen ab. Der Prüflauf installiert keine betriebsbereite Instanz.
3. Erst für eine freigegebene Erstinstallation denselben Aufruf ohne `--check` ausführen. Prüfergebnis des Controllers, Zielprüfung und Start der beiden systemd-Dienste festhalten.
4. Mit dem Standardpräfix prüfen. Bei abweichendem Präfix die Namen anpassen.

```bash
systemctl is-active axiom-v2-api.service axiom-v2-worker.service
journalctl -u axiom-v2-api.service -u axiom-v2-worker.service --since today --no-pager
```

Dienstprotokolle privat halten. Die Ergebnisse der [Runtime-Prüfung](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/52929198640) und [VM-Prüfung](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/52929198680) betreffen Testsysteme.

## Anmeldung und Rechte

Der Betreiber registriert die exakte Rücksprungadresse `https://<host>/api/v1/auth/callback` einschließlich eines gegebenenfalls verwendeten Ports. Die alte Adresse unter `/api/runtime/v1/auth/callback` wird abgewiesen. Issuer, Audience, Discovery, JWKS, erlaubte Endpunkte und CA mit der [Browserkonfiguration](axiom-v2-runtime-platforms.md#one-browser-identity-for-v21-workspaces) abgleichen. Den Schlüssel für die Sitzungsverschlüsselung über Neustarts erhalten.

| Zugriff | Vergabe und Gegenprobe |
| --- | --- |
| Gespeicherte Projektion | `snapshot_policy` separat pflegen. Ohne Lesezuordnung darf kein gespeichertes Ergebnis verfügbar sein. |
| Runtime | `oidc.grants` an Subject und stabile Repository-ID binden. Mit einem Leser die zulässige Ansicht öffnen und die Ablehnung eines Operatorauftrags im isolierten Test prüfen. |
| Operator und Reviewer | Nur benötigte Rollen vergeben. Ein Quellenreview benötigt die Reviewer-Berechtigung. Ein Operatorauftrag ersetzt keine fachliche Zustimmung. |

Bei Linux-Diensten die geänderten Zugriffsregeln über das Playbook mit Neustart beider Dienste verteilen. systemd übernimmt die privaten Zugangsdaten beim Dienststart. Bei Entzug die betroffene Zuordnung entfernen, Abruf und Berechtigung vor Ausführung prüfen. Geänderte Identitätsprofile erfordern einen kontrollierten API-Neustart und erneute Anmeldung. Benutzer, Token und Schlüssel gehören weder in den Quelltext noch in ein Ticket.

## Schichtbeginn und Störungen

Bei lokalem TLS mit passendem Zertifikatsnamen und Standardport prüft `curl --fail --cacert "$CA" https://localhost:8768/api/runtime/v1/health` die API. Anschließend den Worker separat prüfen, im Browser anmelden und einen bekannten Auftrag mit passender Repository-ID, Revision und gespeichertem Ergebnis aufrufen. In einer Testumgebung zusätzlich einen freigegebenen Testauftrag bis zum Endzustand verfolgen. Beginn, Ende, Auftrags-ID, Ergebnis und Abweichungen protokollieren.

| Beobachtung | Nächster Schritt | Erfolgskriterium |
| --- | --- | --- |
| API nicht erreichbar | Beide Dienstzustände, Port, lokales Binding, Zertifikatskette und Ablauf prüfen. Konfiguration mit denselben TLS-Pfaden erneut prüfen. | Health-Abruf gelingt mit geprüfter CA. |
| Anmeldung oder Zugriff scheitert | Bei 401 Sitzung und Issuer prüfen, bei 403 Subject, Rolle und Repository vergleichen. Keine Berechtigung auf Verdacht erweitern. | Vorgesehener Zugriff funktioniert, fremdes Repository bleibt gesperrt. |
| Auftrag bleibt in der Warteschlange | Auftragsverlauf, Worker, Datenbank, Speicherbudget und vorhandene Sperren prüfen. Keine doppelte Einreichung bei unbekannter Wirkung. | Der konkrete Auftrag hat einen erklärten Zustand und bei Erfolg ein lesbares Resultat. |
| Upload unterbrochen | Original, Versuchs-ID und [Abgleich des Uploads](axiom-v2.1-streaming-measured.md#reconcile-a-dead-upload-explicitly) prüfen. | Zuordnung und Integrität sind bestätigt oder der Vorgang bleibt gesperrt. |
| Nach einem Wechsel startet nichts | Aktives Paket, Update-ID und `package-update-status` mit dem vorgesehenen Controller prüfen. | Sperre ist erklärt. Wiederanlauf erst nach verifiziertem Zustand. |

Für Wartung neue Einreichungen unterbinden, laufende Vorgänge und offene Wirkungen klären, API und Worker kontrolliert beenden und Stillstand prüfen. Bei unklarer Wirkung den Zustand unverändert sichern und an den zuständigen Betreiber übergeben.

## Sicherung und Wiederherstellung

1. Im Wartungsfenster Paketrevision, Deployment-ID, Snapshot-ID, Schlüsselkennung und Profil dokumentieren. Datenbank, Originale, verschlüsselten Backup-Speicher und separat geschützte Konfiguration unterscheiden.
2. Für abgeschlossene Aufträge und vollständige Originale [stream-v1](axiom-v2.1-streaming-measured.md#capture-and-restore-a-complete-quiesced-state) wählen. Bei erhaltener Warteschlange die Voraussetzungen von [queue-v1](axiom-v2.1-streaming-measured.md#preserve-queued-work-with-an-explicit-queue-checkpoint) prüfen. Ungeklärte Wirkungen bleiben gesperrt.
3. [backup-runtime und restore-runtime](axiom-v2-runtime-platforms.md#capture-and-restore-a-controlled-native-snapshot) mit demselben expliziten Profil, den erwarteten IDs, externem Schlüssel und Vertrauensliste verwenden. Nur in ein frisches, getrenntes Ziel wiederherstellen.
4. Vor Umschaltung Signatur, Inventar, Originalbezüge und einen bekannten Bericht vergleichen. Erneut anmelden, Rechte und ausstehende Aufträge prüfen. Bei Abweichung Ziel isoliert lassen und Ausgangszustand erhalten. Wiederherstellungsdauer und letzten wiederherstellbaren Stand festhalten.

## Paketwechsel

A bezeichnet die laufende Version, B die geprüfte Zielversion. B zuerst mit `axiom_v2_stage_only` bereitstellen. Vor exklusiven Schritten beide Dienste stoppen. [Ablauf und private Anfragefelder](axiom-v2.1-controlled-package-updates.md#local-operator-interface) beachten.

- Bei kompatiblem Schema mit `package-update-plan` beginnen. Bei erforderlicher [Schema4-Migration](native-assurance-proofs.md#schema4-and-explicit-offline-transition) den eigenen Vorschau- und Migrationsweg verwenden.
- Anschließend Sicherung und frische Probewiederherstellung mit `package-update-capture` und `package-update-verify-restore` nachweisen. Nur das bestätigte A/B-Paar über die [gesteuerte Aktivierung](axiom-v2-runtime-platforms.md#upgrade-and-recovery-boundaries) umschalten.
- Nach Aktivierung Dienste und Zustand prüfen. `package-update-admit` erfordert eine eigene aktuelle Operatorentscheidung. Offene Arbeit nach der gespeicherten Zuordnung behandeln.
- Bei Fehlern den gesperrten Stand und Belege erhalten. Eine alte Version über neue Daten zu starten oder die Datenbank zurückzudrehen kann die Historie verletzen. Den zulässigen Abbruch oder die Wiederaufnahme anhand des Update-Status prüfen.
