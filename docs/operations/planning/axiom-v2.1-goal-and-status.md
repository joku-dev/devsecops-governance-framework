# AXIOM V2.1 — verbindliches Goal und Entwicklungsstand

## Integration vom 31. Dezember 2026

**AXIOM V2.1 · 31. Dezember 2026** · [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450) ist als [`86cd3d95`](https://github.com/joku-dev/devsecops-governance-framework/commit/86cd3d95df3a0ff9e64d371032a77999be33f256) in `main` integriert. Die technische Integration lässt Betriebsabnahme, reale IdP-Anbindung und Freigabe für eine konkrete Umgebung offen. Das [Repository-Release v0.3.0](https://github.com/joku-dev/devsecops-governance-framework/releases/tag/v0.3.0-public-adoption) wurde am 21. Dezember veröffentlicht.

Der letzte PR-Stand `38b0311a` und der Merge haben denselben Git-Baum. Die Angaben zum Entwurf und zu offenen Läufen in früheren Einträgen gelten für deren damalige Revisionen. [Technische Prüfungen](../guides/axiom-v2-runtime-platforms.md#verification-status), fachliche Abnahmen und reale Nutzung bleiben getrennt. Der Merge schließt das Goal nicht automatisch ab.

## 16. Dezember 2026 — Lieferumfang des Kernprodukts

Für `AXIOM-V2.1-FUNCTIONAL-PARITY-001` gilt die am 16. Dezember beschlossene
Abgrenzung auf `feat/axiom-v2.1` mit [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
Sie präzisiert den Auftrag vom 4. Dezember und hat bei abweichenden älteren
Liefer- und Zielbeschreibungen Vorrang. V2.1 soll als eigenständig nutzbares
Governance-Produkt auf macOS und Linux laufen. Die Freigabe für eine konkrete
Unternehmensumgebung erfolgt gesondert.

Für die weitere Arbeit gilt die [80/20-Aufteilung für Kernprodukt und Control Center](#planung-80-20).

### 31. Dezember 2026 · Maßnahmen und Ausnahmen im Control Center

[GCR-360](../../governance/change-requests/GCR-2026-360-v2.1-lifecycle-view.md)
ergänzt auf Basis von `797b53bc` eine geschützte Leseansicht für O20.
Der [synthetische Bedienweg](../guides/control-center.md#synthetic-history)
unterscheidet Zustimmung, Zuständigkeit, Frist, Ausführung, Abschluss,
Wiederöffnung und befristete Ausnahmen. Bei fehlender Verbindung bleibt
der reale Scanbefund 010 ohne bestätigte Maßnahme. Die Paketprüfung und
die unabhängige Abnahme sind gesondert nachzuweisen. PR #450 bleibt auf
`300ddd46` im Entwurf. Die gehostete Qualifikation ist offen.

### 31. Dezember 2026 · Zeitprüfung für O12

[GCR-359](../../governance/change-requests/GCR-2026-359-v2.1-container-scan-times.md)
vereinheitlicht die Prüfung der fünf Imagezeiten bei direkter Übernahme
und in der Runtime. Auf dem lokalen Ausgangsstand `5709688f` konnte ein
aktueller Scan eine Zeitüberschreitung oder eine Angabe in der Zukunft
verdecken. Der Kandidat auf `feat/axiom-v2.1` behält die Grenze von
24 Stunden und die gesonderte Prüfung des Abhängigkeitsaudits für 010 bei.
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
steht beim Abgleich auf `300ddd46`. Die gehostete Prüfung und Abnahme
stehen aus. Im Control Center bleibt der positive Bedienweg vom Befund
bis zur belegten Maßnahme oder Ausnahme offen.

### 31. Dezember 2026 · Eindeutige Baseline für O16 und O17

[GCR-358](../../governance/change-requests/GCR-2026-358-v2.1-baseline-workflow.md)
präzisiert die Prüfung der gemeldeten L1-Workflow-Referenz im gemeinsamen
Container- und Runtimepfad. Auf dem lokalen Ausgangsstand `8cf51cf6` konnte
ein zweiter Lauf widersprüchliche Angaben im Messlauf verdecken. Der
Kandidat auf `feat/axiom-v2.1` unterscheidet fehlende und widersprüchliche
Belege. Der Stand von [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt beim lokalen Abgleich `300ddd46`. Die reale Produzentenabnahme,
gehostete Qualifikation und unabhängige Freigaben bleiben offen.

### 31. Dezember 2026 · Laufbezug im Control Center

[GCR-357](../../governance/change-requests/GCR-2026-357-v2.1-measured-run-context.md)
ergänzt auf `feat/axiom-v2.1` den Leseweg für O20 zu O16 und O17.
Der lokale Ausgangsstand `e2eb1859` bot die Laufdetails nur bei einer
Einzelprüfung an. Der Kandidat ordnet einer verknüpften Messbewertung
ihren gespeicherten Messlauf und den SCM-Beleg zu. Unabhängige Beobachtung,
autorisierte Produzentensignatur und gehostete Qualifikation bleiben offen.

### 31. Dezember 2026 · Projektwechsel im Control Center

[GCR-356](../../governance/change-requests/GCR-2026-356-v2.1-repository-workspace.md)
ergänzt O20 auf `feat/axiom-v2.1`. Der Auftragsverlauf bleibt nach dem
Öffnen lesbar. Ein Wechsel des Repositorys verwirft die lokale Auswahl,
Evidenzanzeige, den Verlauf und nicht abgesendete Eingaben. Die gespeicherten
Originale bleiben erhalten. Ausgangsstand ist lokal `e8258a59`.
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
steht bei der Vorbereitung als Entwurf auf `300ddd46`.

### 31. Dezember 2026 · Vom Architekturbefund zur Empfehlung

Auf `feat/axiom-v2.1` ergänzt [GCR-355](../../governance/change-requests/GCR-2026-355-v2.1-architecture-findings.md)
den Bedienweg für O20. Das Control Center zeigt pro Befund die gespeicherten
Empfehlungen und die benötigten Belegarten. Eine fehlende Zuordnung bleibt
sichtbar. Empfehlungen belegen keine Zustimmung oder Ausführung. Die
reale Abnahme für den Scanbefund 010 bei ha-CPsWMS bleibt offen.
Ausgangsstand ist lokal `58c6ae92`. Der [Entwurf PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
steht bei der Vorbereitung auf `300ddd46`.

### 30. Dezember 2026 · Prüfung der Archive vor der Signaturanfrage

Für O16 und O17 auf `feat/axiom-v2.1` prüft der lokale Änderungsvorschlag
[GCR-354](../../governance/change-requests/GCR-2026-354-v2.1-producer-catalog.md)
die bezeugten Archive bis zum letzten Katalogabruf. Ausgangspunkt ist
`300ddd46` im [Entwurf 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
Die reale Beobachtung, die autorisierte Signatur und die Prüfung auf
Wiederholungen im Consumer-Ablauf bleiben offen.

### 30. Dezember 2026 · Aktuelle und historische Zuordnungen

Auf `feat/axiom-v2.1` ersetzt `RTA-000020` den früheren Eintrag `RTA-000005`.
Damit bleiben 20 Einträge erhalten, von denen 19 aktuell wirksam sind.
[GCR-353](../../governance/change-requests/GCR-2026-353-v2.1-current-artifact-mappings.md)
korrigiert für O29 und G02 die Auswertung der Nachfolgekette in den Berichten
und Ansichten. Die historische Freigabe und ihre Prüfsumme bleiben erhalten.
Der Ausgangsstand ist `30df4e6a`. [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
steht beim Erstellen des Kandidaten auf `d1b3c4f3`. Gehostete Qualifikation
und menschliche Abnahme stehen aus.

### 29. Dezember 2026 · Vollständigkeit des aktuellen DevSecOps-Modells

Beim direkten Vergleich auf `4cb2f2ac` verschwand ein Befund zu
`DSCB-L1-REQ-001`, wenn die L1-Datei vor der Auftragsanlage fehlte.
[GCR-352](../../governance/change-requests/GCR-2026-352-v2.1-model-inventory.md)
ergänzt für O09-C2 und O10-C2 auf `feat/axiom-v2.1` die Prüfung der vier
Modellstufen und ihres vollständigen ID-Bestands vor der Bewertung.
Die [Betriebsanleitung](../guides/axiom-v2-runtime-platforms.md) beschreibt
die Wiederherstellung. Die Prüfung des neuen Stands, die Veröffentlichung
in PR #450 und die fachliche Abnahme bleiben getrennte Schritte.

### 29. Dezember 2026 · Vom Quellenreview zum gespeicherten Prüfergebnis

Auf `feat/axiom-v2.1` ergänzt [GCR-351](../../governance/change-requests/GCR-2026-351-v2.1-source-results.md)
den Bedienweg für O20. Nach der Auswahl einer Bewertung zeigt das Control
Center die Zuordnungen für genau die registrierte Kennung, Version und
SHA-256 des Originals. Fehlt der Auftrag bei einer Aktualisierung, muss er
erneut ausgewählt werden. Im lokalen Browserfall führte die registrierte
Quelle zu acht Controls, darunter DSCB-L1-REQ-003. Für die nicht registrierte
Änderung blieb die Auswahl gesperrt. Die Eingaben waren synthetisch.
Die Verbindung belegt keine Aktivierung durch den Review.

PR #450 steht zum Zeitpunkt dieser lokalen Arbeit auf `bf5c3851`.
Die vier lokalen Ubuntu-Installationsprofile auf `87c5cd2a` decken O24 für
dieses Paket ab. Beim ersten Versuch auf Ubuntu 26.04 ARM64 trat ein
Dateisystemfehler auf. Der separate Wiederholungslauf bestand.
Der verwaltete Paketwechsel O27 und die gehostete Prüfung des neuen
Entwicklungsstands bleiben offen.

### 28. Dezember 2026 · Wiederanlauf eines nativen Ersatzauftrags

Auf `feat/axiom-v2.1` zeigte der lokale Wechsel von `bf5c3851` auf
`e80e37e2` nach einem Prozessabbruch vor dem Verknüpfen der Quittung
eine Lücke in O27. Der Ersatzauftrag war vorhanden, seine Verarbeitung
scheiterte an der zurückgebliebenen temporären Datei.
[GCR-350](../../governance/change-requests/GCR-2026-350-v2.1-replacement-link-recovery.md)
begrenzt die Wiederaufnahme auf die authentifizierte Quittung des genau
zugeordneten Ersatzauftrags. Die Prüfung umfasst den gespeicherten
Auftragszustand und das erneut gelesene Ergebnis. Der frühere
[GitHub-Lauf](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/52281071789/job/161681349613)
belegt den damaligen verwalteten Dienstwechsel. Die gehostete Prüfung des
neuen Pakets und die Übernahme in den Entwurf von PR #450 bleiben offen.

### 28. Dezember 2026 · Gemeinsame Prüfung der Produzentennachweise

Der [Integrationsentwurf #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
enthält den veröffentlichten Stand `bf5c3851` auf `feat/axiom-v2.1`.
Darauf baut die [gemeinsame Prüfung der sechs Uploads](../../governance/change-requests/GCR-2026-349-v2.1-producer-upload-set.md)
für O16 und O17 auf. Der Produzentenadapter prüft die Zusammengehörigkeit
von Quell- und Image-Artefakten vor der ersten Signaturanfrage.
Der reale Ausführungsnachweis mit unabhängig bestätigtem Checkout,
bezeugten Ausgaben, zugelassenem Signierdienst und anschließender
Replay-Prüfung bleibt offen. Der Entwurf erteilt keine Betriebsfreigabe.

### Wiederaufnahme am 27. Dezember 2026

Die Entwicklung auf `feat/axiom-v2.1` ist wieder aktiv. Ausgangspunkt dieses
Schritts ist `f0f5eb6d`. GitHub bleibt auf Lesezugriffe beschränkt. Eine
Veröffentlichung erfordert eine eigene Zustimmung.

Der [optionale GitHub-Leser](../guides/provider-assurance-candidates.md#read-only-github-app-in-the-v21-control-center)
verbindet die doppelte Reviewprüfung mit der geschützten Repository-Ansicht
im Control Center (O30 und O20). Der externe Abruf erfolgt durch einen
separaten Operatorprozess. Der Browser erhält nur den geprüften lokalen
Stand. Die Abnahme des vollständigen O30-Ablaufs einschließlich Entwurf,
unabhängigem Review und Rücklesen bleibt offen. Der frühere Mac-Pilot
und die Produktintegration haben getrennte Nachweise.

O31 war im letzten formalen Messstand für das Kernprofil technisch
nachgewiesen. Die Anwendbarkeit bleibt revisionsbezogen zu prüfen.
Offen sind insbesondere die wirksame Quellenentscheidung (O08),
Produzentennachweise und Replay (O16/O17) und der reale Maßnahmenfall
(O19). Die [Messanleitung](../agents/axiom-v2.1-measurement.md) beschreibt
die Trennung von technischem Umfang, Freigaben und Messgrenzen.

### Abnahme von V2.1

- **Reale Referenzintegration.** O30 und O31 erfordern GitHub und GitHub Actions
  über die austauschbaren SCM- und CI-Adapter. In der Runtime sind Berechtigungen,
  Änderungsvorschlag, Review und Rücklesen sowie Lauf, Job, Versuch, Artefakt und
  Evidenz einschließlich Fehlerfällen zu prüfen. Der anbieterneutrale Kern und
  die Trennung von SCM, CI und formatunabhängigem Quellenimport bleiben verbindlich.
- **Durchgängige Governance.** Quellenimport, Delta, berechtigte Entscheidung
  und wirksame Bewertung (O08), DevSecOps und Architektur, Herkunft und Trust
  (O16), Replay und Attestierung (O17) sowie Maßnahmen, Ausnahmen, Abschluss
  und Wiederöffnung (O19) bleiben erforderlich. Für O19 bleibt der reale
  Fall `DSCB-L1-REQ-010` bei `joku-dev/ha-CPsWMS` im Report-only-Modus
  vorgesehen. Zustimmung, Aktion und Abschluss erfordern jeweils eigene Belege.
- **Bedienung und Betrieb.** Control Center, API, benötigte Bedienwege,
  Governance-Berichte, gemeinsame OIDC-Anmeldung, Rollen, Sitzungsgrenzen und
  HTTPS bleiben im Umfang. Für die isolierte Abnahme ist ein Test-IdP zulässig.
  Signierte, isolierte Installation auf Mac und Linux, Migration, Backup,
  Wiederherstellung, Update und Wiederanlauf bleiben Pflicht. Die private VM
  bleibt ausgeschlossen.
- **Lieferung.** Pflichtprüfungen, Befundbewertung, revisionsgebundene Reviews,
  zuständige menschliche Abnahmen für das Kernprodukt, signierte Commits und
  ein reviewbarer Integrations-PR nach `main` bleiben erforderlich. Der Beschluss
  erteilt keine Betriebs-, Maßnahmen-, Veröffentlichungs- oder Mergefreigabe.

### Abgrenzung der Einstiegspunkte

Das V1-Inventar bleibt mit 210 Einträgen vollständig erhalten. Für V2.1 sind
22 Funktionsbereiche, 127 Einstiegspunkte, 37 CI-Definitionen und 16 Betriebsabläufe
vorgesehen, zusammen **202 Einträge**. Acht eigenständige Ausgaben oder Pilotwege
sind zurückgestellt. Erforderliche Wirkungen bleiben im Kern nachzuweisen.

| Einstiegspunkte | Entscheidung für V2.1 |
| --- | --- |
| EP-005, EP-053, EP-054 | Den persönlichen GitHub-Bestätigungskanal des Piloten samt Vorlagen und Belegen zurückstellen. Berechtigung, Zustimmung und Widerruf weiter prüfen. |
| EP-048, EP-049 | Historische Pilotberichte zurückstellen. Governance-Ergebnisse, Maßnahmenstatus und Auditbezüge erhalten. |
| EP-103, EP-104, EP-105 | Executive-Präsentation, Executive-Whitepaper und Repository-Präsentation zurückstellen. Benötigte Fachberichte und Dokumentation bleiben in O29. |
| EP-082, EP-083, EP-120 | Aufnahme von Maßnahmen und Läufen sowie Aktualisierung in gemeinsamen Diensten konsolidieren. Alle drei Wirkungen mit Positiv- und Negativfällen nachweisen. |
| EP-092, EP-097, EP-114 | Evidenzvorprüfung, Maßnahmenvorbereitung und Consumer-Lifecycle ausdrücklich beibehalten. |

Die letzten beiden Zeilen enthalten die sechs noch zuzuordnenden Einstiegspunkte
am Ausgangsstand `ebbc660b`. Historische Pilotdaten bleiben im Checkout und
außerhalb des Standardpakets. Die Verarbeitung tatsächlich bereitgestellter
Evidenz und das sichere Verhalten bei fehlender Historie bleiben zu prüfen.
Bestehende Pilotdateien und historische Nachweise bleiben unverändert.

### Folgeversionen und Messung

**V2.2** ist für die reale Qualifikation von GitLab, weiteren CI-Anbietern und
Anbieterkombinationen, Unternehmens-IdP, Unternehmenszertifikaten und
Transportprofilen vorgesehen. Erweiterte Freigabewege und eine gegebenenfalls
erforderliche Post-Quanten-Transportqualifikation sind eigene Folgearbeiten.
**V2.3** ist das Planungsziel für die drei Dokumentengeneratoren, weitere
Unternehmenserweiterungen und den separat zu beauftragenden produktiven
OSCAL-Import. Ob die historischen Pilotwege später gebraucht werden, bleibt offen.

Die Messbaseline 1.0 und alle datierten Messstände behalten ihren ursprünglichen
Umfang. Für die nächste Messung des Kernprodukts gilt der Beschluss
`AXIOM-V2.1-CORE-20261216` unter
`measurements/axiom-v2.1/scope-changes/2026-12-16-core.json`.
Die [Messbaseline 1.1](../agents/axiom-v2.1-measurement.md) übernimmt alle
Referenz-IDs. Im Kernprofil sind 31 Outcomes und 63 technische Kriterien
erforderlich. Die Erfassung erfolgt getrennt und setzt eine erneute Prüfung
der Anwendbarkeit voraus. Eine Verschiebung
zählt weder als bestandene Prüfung noch als Fortschritt.

<a id="planung-80-20"></a>

## Prioritäten für Kernprodukt und Control Center

**Beschluss vom 22. Dezember 2026.** Nach Wiederaufnahme des Goals gilt für
die verbleibende Entwicklungszeit von V2.1 die **80/20-Aufteilung**.
Das Control Center wird die zentrale Arbeitsoberfläche. Der Evidence Viewer
bleibt als eigenständig nutzbare, statische Nachweisansicht erhalten.

| Anteil | Vorrangige Arbeit |
| --- | --- |
| **80 % Kernprodukt** | Quellenentscheidungen bis zur wirksamen Bewertung (O08), Herkunft und Trust (O16), Replay und Attestierung (O17), Maßnahmen bis zum Abschluss und zur Wiederöffnung (O19) sowie reale GitHub-Integration mit Review (O30) abschließen. Betrieb, CI und Abnahmen absichern. |
| **20 % Control Center** | Die zugehörigen Bedienwege parallel im Browser vervollständigen (O20). Vorhandene Ansichten weiterverwenden und an denselben gespeicherten Ergebnissen wie die API prüfen. |

### Themen aus dem Evidence Viewer

| Priorität | Thema | Ziel für die Bedienung |
| --- | --- | --- |
| Hoch · V2.1 | Durchgängige Navigation | Von der Quelle über die Anforderung und die wirksame Policy zum konkreten Prüfergebnis und dessen Nachweis gelangen (O08, O15). |
| Hoch · V2.1 | Fehlende Nachweise und Zuordnungen | An der betroffenen Stelle erkennen, welcher Beleg oder welche bestätigte Verbindung fehlt. Offene Schritte bleiben sichtbar (O15). |
| Hoch · V2.1 | Herkunft, Trust und Verifikation | Produzent, Revision und Lauf nachvollziehen. Technisches Ergebnis, Vertrauensstatus, Replay und Attestierung getrennt anzeigen, einschließlich ungeprüfter Zustände (O16, O17). |
| Hoch · V2.1 | Maßnahmen, Ausnahmen und Verantwortlichkeiten | Vom Befund zur zuständigen Rolle, Maßnahme oder Ausnahme navigieren und Frist, Zustimmung, Ausführung, Abschluss und Wiederöffnung anhand der Belege unterscheiden (O19). |
| Mittel · nach den Pflichtwegen | Historische Prüfergebnisse vergleichen | Unterschiede zwischen zwei Läufen samt Revision, Baseline und Grenzen der Vergleichbarkeit anzeigen (O14). |
| Mittel · nach den Pflichtwegen | Governance-Kennzahlen und Management-Dashboard | Kennzahlen mit Bezugsmenge und Datenstand zeigen und bis zum zugrunde liegenden Ergebnis aufschlüsseln (O13). |
| Später · ab V2.2 | Interaktiver Governance-Graph | Bestätigte Beziehungen interaktiv erkunden und offene Verbindungen kennzeichnen. |
| Später · ab V2.2 | Erweiterte Analysen und Visualisierungen | Zusätzliche Auswertungen und Ansichten anhand der Erfahrungen aus der fachlichen Erprobung auswählen. |

Für die vier hoch priorisierten Bedienwege auf dem Mac im Browser jeweils
einen belegten Fall und einen Gegenfall mit fehlendem oder ungültigem Nachweis
prüfen. Die Anzeige muss die Berechtigungen für das jeweilige Repository und
den Report-only-Modus wahren. Die Erprobung dient auch dazu, die Reihenfolge
der beiden mittleren Themen festzulegen.

Die vollständige Übernahme des Evidence Viewers ist keine Voraussetzung
für die V2.1-Abnahme. Die zusätzlichen Vergleichs- und Dashboard-Ansichten
sind optional. Bestehende Pflichten für Historie und Berichte gelten weiter.
Die Aufteilung steuert die Planung. Messbaseline 1.1, Kriterien, Gewichtung
und Freigabebedingungen bleiben unverändert.

## 28. Dezember — Herkunft im Control Center prüfen

Bei eigenständigen verknüpften Scanbewertungen zeigt das Control Center
auf Anforderung den gespeicherten CI-Lauf, den Versuch, die CI-Quellrevision
und den angegebenen Checkout (O16, O17, O20). Die Zuordnung benötigt die
passenden CI- und SCM-Aufträge. Die gespeicherten Trust- und Replay-Befunde
bleiben getrennt sichtbar. Produzentenidentität und Workflow bleiben in
dieser Ansicht offen. Eine reale Produzentenbestätigung steht weiterhin aus.

## 28. Dezember — Historische Scanbefunde vergleichen

Auf `feat/axiom-v2.1` ergänzt der [lokale Vergleich zweier Messläufe](axiom-v2.1-real-target-qualification.md#compare-two-archived-scan-results)
die Prüfung zu O19. Für DSCB-L1-REQ-010 können Operatoren auch einen Folgelauf
ohne gemeldete Einträge prüfen. Der Vergleich trennt die Zählungen der fünf
Image-Scans vom Abhängigkeitsaudit und zeigt Zeitfolge und Prüfumfang.
Damit bleibt er auch bei erneut gemeldeten Einträgen auf die Kontrolle begrenzt.

Die reale Nachprüfung auf dem Zielstand von ha-CPsWMS, die persönliche
Entscheidung und die dokumentierte Wirkung einer zulässigen Maßnahme bleiben
offen. Der Vergleich ändert keinen Maßnahmenstatus. PR #450 bleibt im Entwurf.

## 27. Dezember — Quellen und Scanbefunde im Control Center

Bei gespeicherten Bewertungen zeigt das Control Center für jedes Prüfergebnis
die belegten Verbindungen zur Policy, Anforderungsrevision und Quelle (O15).
Die Ansicht prüft den einzelnen Nachweis zum Auftrag. Sie kennzeichnet
fehlende Zuordnungen und ältere unsignierte Einträge getrennt.

Für den gemessenen Befund `DSCB-L1-REQ-010` in `joku-dev/ha-CPsWMS` können
Operatoren bei einem passenden `assess_measured`-Auftrag die Anzahl der
geprüften Scanverweise und das damalige Ergebnis der Frischeprüfung einsehen
(O19, O20).
Die API prüft dazu die gespeicherten Originale erneut. Die Anzeige lässt
Zuständigkeit, Frist und Maßnahmenstatus ohne verknüpfte Belege offen.
Aktuelle Frische, Produzentenherkunft, Zustimmung, Ausführung, Abschluss und
Wiederöffnung sind für die reale Abnahme weiterhin gesondert nachzuweisen.

## 22. Dezember — Einzelbelege im Control Center

Bei gespeicherten Messberichten und ihrer manuellen Historie zeigt das
Control Center für jede der 16 Kontrollen die Abdeckung, die vorhandenen
Pflichtbelege und die offenen Prüfumfänge. Ein vorhandener Beleg kann zu
einer Kontrolle mit Nachweislücke gehören. In den Details stehen je Beleg
der damalige Vertrauensstand und die Prüfungen von Integrität, Herkunft,
Replay, Verwahrung, Attestierung und Frische.

Beide Ansichten prüfen die Zuordnung zwischen technischer Bewertung und
Nachweisbewertung anhand der Control-ID. Ein Widerspruch verhindert die
Anzeige des betroffenen Berichts. Die Ansicht bleibt im Report-only-Modus.
Sie erneuert weder den Trust noch die Frische. Die unabhängigen Nachweise
für O16 und O17 bleiben erforderlich.

## 22. Dezember — Zeitgrenzen für die Maßnahmenvorschau

[GCR-348](../../governance/change-requests/GCR-2026-348-v2.1-scan-preview-clock.md)
vereinheitlicht die Zeitprüfung von Bewertung und Maßnahmenvorschau für
DSCB-L1-REQ-010. Die Vorschau prüft zusätzlich, ob alle sechs Zeiten
innerhalb des zugehörigen Laufs liegen. Auch Bruchteile einer Mikrosekunde
zählen. Ungültige Zeitangaben stoppen die lokale Vorbereitung vor dem
Provider-Zugriff. Die Vorschau erteilt keine Zustimmung. Der reale Fall
für O19 bleibt offen und im Report-only-Modus.

## 22. Dezember — Zeitangaben aller erforderlichen Scans prüfen

[GCR-347](../../governance/change-requests/GCR-2026-347-v2.1-scan-freshness.md)
prüft in beiden Messprofilen die fünf Image-Scans für DSCB-L1-REQ-009 und
zusätzlich die Abhängigkeitsprüfung für DSCB-L1-REQ-010. Ein einzelner
abgelaufener oder zukünftiger Scan führt zum Befund bei der Aktualität.
Fehlende Zeitangaben können keinen Erfolg begründen. Die technische
Bewertung und der Report-only-Modus bleiben erhalten. Die synthetischen
Grenzfälle ersetzen keine Abnahme am realen Consumer. O16, O17 und O19
bleiben offen.

## 22. Dezember — Offizielle Ergebnisse im Control Center

[GCR-346](../../governance/change-requests/GCR-2026-346-v2.1-mainline-result-context.md)
bindet die offizielle Anzeige für DevSecOps und Architektur an den vom Index
gewählten Push auf `main`. PR-, Branch- und manuelle Läufe bleiben als Verlauf
erhalten. Ohne belegten Push bleibt die jeweilige offizielle Anzeige leer.
Die API prüft zusätzlich die Quelldatei. Mehrdeutige Zuordnungen begründen
keinen offiziellen Stand. Die beiden Indexstatistiken zählen PRs auch auf
einem Branch namens `main` zur Branch-Kategorie. Historie, Baselines,
Report-only und menschliche Abnahmen bleiben unverändert.

## 22. Dezember — Architekturberichte vor der Aufnahme abgleichen

[GCR-2026-345](../../governance/change-requests/GCR-2026-345-v2.1-architecture-intake.md)
verbindet die Vorprüfung von CI-Artefakten (EP-125), die lokale Aufnahme
(EP-075) und die GitHub-Aufnahme (EP-074) mit derselben Prüfung der vier
Architekturgates. Die Aufnahme weist widersprüchliche Summen zurück. Befunde
bleiben auch bei erfolgreicher Pipeline sichtbar. Direkte GitHub-Läufe prüfen
die Zielrevision. Beim PR bleiben Quellstand und möglicher Test-Merge getrennt.
Historische Ergebnisse, Report-only und die offenen Vertrauensnachweise bleiben
unverändert.

## 22. Dezember — Eindeutige Anforderungskennungen in der Dokumentenprüfung

Bei EP-032 und EP-126 zählte DCR-001 im Stand `e7d14466` alle 46 expliziten
Anforderungen von `DSCB-STD-REQ-001` doppelt. Der Modellgenerator führt
Anforderungen gemäß [GCR-2026-151](../../governance/change-requests/GCR-2026-151-explicit-requirement-intake.md)
einmal je expliziter Deklaration. Die zusätzliche Zeilenangabe im ID-Verzeichnis
bleibt ein Verweis. Erwähnungen mit demselben Präfix und synthetische Zeilen-IDs
können fehlende Anforderungsziele nicht belegen. Mehrfachdeklarationen bleiben
prüfbar. Die Prüfung der Quellrevision durch DCR-009 gilt unverändert.
Historische Modelle, Quellenentscheidungen und Abnahmestände bleiben erhalten.

## 22. Dezember — Dokumentenprüfung im installierten Paket

Auf `feat/axiom-v2.1` fehlten im testsignierten Paket von `edfad58a`
Eingaben für die Vorbereitung des synthetischen Prüfkatalogs und die
Betriebsprüfung. [GCR-2026-344](../../governance/change-requests/GCR-2026-344-v2.1-document-review-package.md)
ordnet EP-094 und EP-127 die erforderlichen Testdaten und Paketprüfungen zu.
Die Prüfung bleibt lokal und Report-only. Eine semantische Prüfung durch
einen Anbieter, fachliche Entscheidungen und die Veröffentlichung über
[PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleiben getrennt.

## 22. Dezember — Abhängigkeitsaudit für den Scanbefund 010

[GCR-2026-343](../../governance/change-requests/GCR-2026-343-v2.1-dependency-audit.md)
ergänzt getrennte Produzentennachweise für Auditbericht und Ausführung.
Die verknüpfte Bewertung prüft beide gemeinsam. Die fünf Image-Scans bleiben
erforderlich. Die reale Abnahme von O16, O17 und O19 setzt weiterhin einen
konsistenten Consumer-Lauf, eine unabhängig bestätigte Herkunft und die
jeweils zuständige Entscheidung voraus. Der Modus bleibt Report-only.
Die Veröffentlichung über [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
ist getrennt vom lokalen Entwicklungsstand.

## 22. Dezember — Replay-Prüfung je Nachweistyp

[GCR-2026-342](../../governance/change-requests/GCR-2026-342-v2.1-typed-replay.md)
berücksichtigt bei EP-061 und EP-068 den Scan und die Softwarestückliste
eines Laufs getrennt. Bericht und Viewer weisen nur die ausgewählten
Nachweise aus einem Push auf `main` als aktuell aus. Die Auswertung des
gespeicherten Verlaufs bleibt im Report-only-Modus. Die Abnahme von O16
und O17 sowie die Freigabe zur Veröffentlichung bleiben offen.

## 22. Dezember — Wiederholte Paketprüfung nach der Wiederherstellung

[GCR-2026-341](../../governance/change-requests/GCR-2026-341-v2.1-recovery-manifest.md)
betrifft die Ausführung längerer Nachweisaufträge nach einem Paketwechsel.
Der Worker liest das Manifest bei jeder Prüfung. Nur bei identischen Bytes
verwendet er die bereits geprüfte Dateiliste erneut. Die Kontrollen der
installierten Dateien und des geladenen Codes bleiben aktiv. Die Freigabe
des Pakets und die tatsächliche Herkunft der Nachweise für O16 und O17
bleiben getrennt zu prüfen.

## 22. Dezember — Erfolgreichen Erzeugerjob vor der Signaturanfrage prüfen

[GCR-2026-340](../../governance/change-requests/GCR-2026-340-v2.1-producer-job-success.md)
ergänzt die Prüfung für O16 und O17. Vor dem Signieren muss GitHub für den
ausgewählten Job im angeforderten Versuch durchgängig Erfolg melden.
Fehlgeschlagene Jobs bleiben zur Diagnose lesbar. Die unabhängige Bestätigung
von Checkout und Upload sowie die Freigabe des Signaturdienstes bleiben offen.

## 22. Dezember — Produzentennachweise beim Paketwechsel

[GCR-2026-339](../../governance/change-requests/GCR-2026-339-v2.1-producer-proof-update.md)
betrifft die Statusansicht beim Wechsel zwischen installierten Paketen.
Bei gespeicherten Produzentennachweisen berücksichtigt sie das vom Server
bestimmte Anspruchsprofil in der Prüfsumme. Eine erneute Vorbereitung
bestimmt das Profil aus den aktuellen Eingaben. Die bisherigen Ergebnisse,
Freigaben und Grenzen für O16, O17 und O19 bleiben erhalten.

## 21. Dezember — Verknüpfte Messnachweise für O19

[GCR-2026-338](../../governance/change-requests/GCR-2026-338-v2.1-joined-measured-case.md)
verbindet die [Fallvorbereitung](axiom-v2.1-real-target-qualification.md#measured-scan-case)
für `DSCB-L1-REQ-010` mit der Nachweisprüfung aus O16/O17. Bei verknüpften
Messaufträgen prüft die Runtime den Eintrag in der lokalen Historie und
bindet den Entwurf an das vollständige Ergebnis. Für O19-C3-FULL bleiben
aktuelle Nachweise, persönliche Zustimmung und die reale Abnahme offen.
Der Betrieb bleibt auf Report-only beschränkt.

## 21. Dezember — GitHub-Reviews im installierten Operator-Werkzeug

Für O30 kann ein berechtigter Operator die Reviews eines GitHub-PR mit
`observe-scm-reviews` für einen vorgegebenen Quell- und Basiscommit zurücklesen.
Die [Prüfung](../guides/provider-assurance-candidates.md#native-review-observation)
erkennt abweichende Revisionen und Änderungen während der Erfassung. Sie erteilt
keine Freigabe. Die autorisierte Zustellung eines eigenen Runtime-Vorschlags
und die unabhängige Prüfung stehen für O30 weiterhin aus. Der Integrationsweg
bleibt `feat/axiom-v2.1` mit [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).

## 21. Dezember — Herkunftserklärungen für GitHub Actions

[GCR-2026-335](../../governance/change-requests/GCR-2026-335-v2.1-github-producer.md)
ergänzt auf `feat/axiom-v2.1` die Produzentenseite für O16 und O17.
Der Adapter gleicht hochgeladene Archive mit den beobachteten GitHub-Daten
und den Prüfsummen der erzeugten Dateien ab. Ein getrennter Signaturdienst
muss jeden Auftrag selbst autorisieren. [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt der Integrationsentwurf. Die echte Ausstellerentscheidung, der Einsatz
im Consumer und die unabhängige Abnahme sind offen. Report-only bleibt bestehen.

## 21. Dezember — Zeitlimit für große CI-Archive

[GCR-2026-334](../../governance/change-requests/GCR-2026-334-v2.1-ci-stream-deadline.md)
ergänzt für O31 ein optionales Zeitlimit pro CI-Profil für den gestreamten
Abruf. Der Standard bleibt bei 300 Sekunden. Die Prüfung eines großen
Originalarchivs über eine lokale TLS-Verbindung ersetzt keinen direkten
GitHub-Abruf. Herkunft, Trust und Freigabe bleiben getrennt.

## 21. Dezember — Quellenzuordnung im Control Center

[GCR-2026-333](../../governance/change-requests/GCR-2026-333-v2.1-assessment-lineage-view.md)
zeigt bei abgeschlossenen Bewertungen im geschützten Auftragsverlauf die
damals erfasste Quellenzuordnung. Die Anzahl zugeordneter Anforderungen
und die Vollständigkeit des Nachweises bleiben getrennt. Die Architektur-Gates
liefern keine Einzelbewertungen. Die Anzeige allein schließt weder O08
noch O16 ab. Report-only und die Freigabegrenzen bleiben bestehen.

## 21. Dezember — Zuordnung einzelner OPA-Befunde

[GCR-2026-332](../../governance/change-requests/GCR-2026-332-v2.1-control-finding-attribution.md)
trennt die Befunde von fünf gemeinsam genutzten Abfragen in der nativen
Auswertung von `repository-model`. Ein vorhandener Scan und ein kritischer
Scanbefund können damit unterschiedliche Kontrollstatus haben. Die
Originalmeldungen und die Entscheidung des Release-Gates bleiben erhalten.
Für O08 muss der bisherige Regelentwurf vor einer Übernahme erneut auf den
geänderten Auswerter bezogen werden. Die reale Abnahme von O19 bleibt offen.

## 21. Dezember — Paketprüfung für O08

[GCR-2026-331](../../governance/change-requests/GCR-2026-331-v2.1-assessment-package-binding.md)
bindet die Regel zur Artefaktsignatur und das Auswertungsmodul über ihre
Prüfsummen im Paket zusammen. Die Prüfung schützt vor dem versehentlichen
Austausch einer einzelnen Datei. Für DSCB-L2-REQ-007 ist die fachliche
Richtung für Level 2 und 3 im Report-only-Modus festgelegt. Die signierte
Owner-Entscheidung, Aktivierung und der fachliche Abnahmenachweis für O08
stehen aus. Die aktive Regel bleibt unverändert.

## 21. Dezember — Leerer Quellenvergleich bei geänderten Originalen

[GCR-2026-327](../../governance/change-requests/GCR-2026-327-v2.1-empty-source-comparison.md)
betrifft O08. Wenn die Originale unterschiedliche Prüfsummen haben und auf
beiden Seiten explizite Anforderungskennungen fehlen, zeigt das Control Center
eine Warnung. Der Dienst lehnt neue Freigabeempfehlungen für diesen Fall
auch bei früheren Vergleichen ab. Überarbeitung und Ablehnung bleiben möglich.
Die fachliche Quellenentscheidung und der Nachweis einer geänderten Bewertung
stehen weiterhin aus.

## 21. Dezember — PostgreSQL-Prüfung der Ergebnisaufnahme

[GCR-2026-326](../../governance/change-requests/GCR-2026-326-v2.1-measured-postgres.md)
ordnet bei regulären Pull Requests die 24 SQLite- und Diagnosefälle der
vollständigen Runtime-Suite zu. Der PostgreSQL-Job prüft die beiden
eigenständigen Fälle für konkurrierende Zustellung und signierte
Wiederherstellung. Bei der Vollqualifikation läuft weiterhin das gesamte
Modul in beiden Jobs. Die gehostete Prüfung des geänderten Ablaufs und
eine Messung der Laufzeit auf GitHub stehen aus.
Der neu erzeugte Migrationsbericht enthält die Prüfsumme des geänderten
Workflows. Ein Regressionstest vergleicht alle erfassten Workflow-Pfade
und Prüfsummen mit dem aktuellen Dateibestand.

## 21. Dezember — Beobachtungen und Attestierungen

[GCR-2026-325](../../governance/change-requests/GCR-2026-325-v2.1-receipt-attestation-evidence.md)
trennt die Wiederholung der historischen GRS-002-Beobachtungen von der
Ablehnung einer veralteten Erstaufnahme (EP-083). Für EP-135 sind der
Pilotbefehl und die Prüfung gegen getrennt erfasste Kontext- und
Subjektdaten einzeln zugeordnet. Die beiden Einträge bleiben teilweise
belegt. Die reale Bestätigung von Herkunft und Attestierung für O16 und O17
bleibt offen.

## 21. Dezember — Integrationsprüfung vor dem Onboarding

[GCR-2026-324](../../governance/change-requests/GCR-2026-324-v2.1-onboarding-scanner.md)
verknüpft die Integrationsprüfung (EP-007), die Onboarding-Einschätzung
(EP-008), den Modusabgleich (EP-026) und die isolierte Simulation (EP-122)
mit ihren jeweiligen Testfällen. Die ersten beiden Befehle erkennen
dieselben CI-Dateien. Eine fehlende zentrale Integration ist ein Hinweis.
Scheitert die Ausführung oder widersprechen sich die Ergebnisse, meldet
das Onboarding `not_ready` und empfiehlt eine erneute Prüfung. Die vier
Einträge bleiben teilweise belegt. Report-only und Freigabewege bleiben
unverändert.

## 20. Dezember — Nachweise für die Repository-Sicherheit

[GCR-2026-323](../../governance/change-requests/GCR-2026-323-v2.1-self-security-evidence.md)
ordnet EP-002 dem Berichtsaufruf, CI-003 der CodeQL-Konfiguration,
CI-021 der schreibgeschützten Prüfung und CI-029 der Vorbereitung eines
Review-PRs zu. Die Tests mit synthetischen Beobachtungen unterscheiden
fehlende Scan-Konfiguration und eine veränderliche Action-Referenz.
Befunde bleiben im Report-only-Modus sichtbar. Die Prüfung des Reviewwegs
verwendet ein lokales Git-Repository und eine simulierte GitHub-API.
Alle vier Einträge bleiben teilweise belegt. Die offenen Befunde GRS-002
und GRS-005, die Abnahme des integrierten Stands und die Freigabe durch
einen Menschen bleiben gesondert nachzuweisen. Frühere Paketprüfungen
gelten jeweils für den geprüften Quellstand.

## 20. Dezember — Sitzungsende in der lokalen Workbench

[GCR-2026-322](../../governance/change-requests/GCR-2026-322-v2.1-workbench-session-end.md)
verknüpft EP-121, EP-123 und CI-037 mit Server, Startskript und Client der
[Workbench](../guides/governance-review-workbench.md). Bei Abmeldung,
abgewiesener Sitzung oder erkanntem Sitzungswechsel verwirft der Client
temporäre Eingaben und verspätete Antworten. Gespeicherte Entwürfe bleiben
erhalten. Die lokalen Tests verwenden synthetische Eingaben. Die geschützte
Anmeldung im Control Center und die fachliche Freigabe von Quellen haben
eigene Nachweise.

## 20. Dezember — Prüfung der Lifecycle-Workflows

[GCR-2026-321](../../governance/change-requests/GCR-2026-321-v2.1-lifecycle-ci-evidence.md)
ordnet CI-004 dem Schutz der Consumer-Historie, CI-005 der Consumer-Aktualisierung
und CI-025 dem GRS-002-Piloten zu. Die lokalen Tests prüfen unter anderem den
Abbruch vor dem Push und die Übergabe an vier Checks des Consumer-Reviewzweigs.
Der [Consumer Lifecycle Guard](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/50667198180)
lief für PR #450 auf `0fc67a57` erfolgreich. Im testsignierten Mac-Paket dieses
Stands bestanden 18 Prüfungen mit historischen Eingaben und gezielten
Fehlerfällen. Die beiden manuellen Aktualisierungen wurden dabei nicht
ausgelöst. Die Freigabe für den konkreten Scanbefund bei `ha-CPsWMS` und die
Abnahme von O19 bleiben offen.

## 20. Dezember — Kapazitätsmessung und Zuordnung der CI-Nachweise

[GCR-2026-320](../../governance/change-requests/GCR-2026-320-v2.1-portable-capacity-audit.md)
verknüpft CI-026 mit dem synthetischen Neustarttest, CI-027 mit der
Portfolio-Projektion und ihrem Reviewweg sowie CI-033 mit dem Offline-Paket
der Governance-Runtime. Beim lokalen Lauf auf `0fc67a57` mit sechs simulierten
Repositories übernahm der zweite Prozess einen offenen Auftrag. Die bisherige
Auswertung akzeptierte elf von 14 fehlerhaften Kopien. Die überarbeitete
Auswertung akzeptiert den intakten Lauf und weist alle 14 Kopien zurück.
Bei sechs Repositories gibt es keine Wiederholung eines CI-Jobs. Die
[Messanleitung](../guides/portable-capacity-profile.md) beschreibt die
größeren Profile und die Grenzen der Prüfung. Die fachliche Abnahme der drei
CI-Wege und eine produktive Kapazitätsfreigabe bleiben offen.

## 20. Dezember — Aktualität des Quellenreviews

[GCR-2026-319](../../governance/change-requests/GCR-2026-319-v2.1-source-review-freshness.md)
verbindet den Quellenbericht EP-065 mit derselben Prüfung wie die
Konsistenzansicht. Die registrierten Anforderungsdateien stimmen mit dem
historischen Review überein. Das Register hat sich geändert. Damit ist das
Review veraltet und die Konsistenzphase blockiert. CI-034 prüft auch
abweichende Dateien und fehlende Nachweise. Die neun genehmigten Quellen,
sechs Kandidaten und bisherigen Entscheidungen bleiben erhalten. O08 erfordert
weiterhin eine berechtigte Entscheidung mit nachgewiesener Wirkung.

## 20. Dezember — Wiederholung der Ergebnisaufnahme

Die Consumer-Jobs für [Architektur](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475924/job/150871544765),
[DevSecOps](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048476374/job/150871791075)
und [typisierte Evidenz](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048738386/job/150872383930)
meldeten am 13. Dezember Erfolg. Die drei Benachrichtigungen an das zentrale
Repository scheiterten jedoch mit HTTP 401. Für O19 bleibt die tatsächliche
Übergabe offen. Der historische Messlauf liefert keine neue Zustimmung.

[GCR-2026-318](../../governance/change-requests/GCR-2026-318-v2.1-collection-resolution.md)
bindet die Auflösung eines fehlgeschlagenen Aufnahmeversuchs in EP-047
und EP-068 an einen späteren Erfolg derselben Evidenzart. Bei identischen
Daten bleibt der erste Nachweis erhalten. Die spätere erfolgreiche Aufnahme
benötigt ein passendes Ereignis. Die automatische Wiederholung bleibt aus.

## 20. Dezember — Paketwechsel und täglicher Sicherheitsbericht

Der [Linux-Paketwechsel für 0fc67a57](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/50667198339/job/156351360093)
bestand auf dem verwalteten Ubuntu-Runner mit Testsignaturen und synthetischen
Daten. Nach Migration und Wiederherstellung gelang die erneute Aktivierung.
Genau ein neuer Auftrag wurde ausgeführt. Die Rückkehr zum inkompatiblen
Paket wurde abgewiesen. Das Ergebnis gilt für O27 auf diesem Stand.
Die vollständige CI und die menschliche Abnahme bleiben gesondert zu prüfen.

[GCR-2026-316](../../governance/change-requests/GCR-2026-316-v2.1-self-security-schedule.md)
ordnet die tägliche Beobachtung des Sicherheitslaufs in EP-052 und CI-020
dem geplanten Refresh auf `main` zu. Die Befunde und die Entscheidung über
ihre Behandlung bleiben eigenständig. Der Report-only-Modus bleibt erhalten.

## 20. Dezember — Historischer Paketwechsel auf 7fe61619

Im [Paketwechsel für 7fe61619](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/50662416328/job/156328011554)
überschritt der neue Auftrag nach Freigabe von Paket B die Zeitgrenze.
Die letzte Prüfung bestätigte den Erhalt der bisherigen Aufträge, Ereignisse,
Dateien und des ungeklärten Ergebnisses. Dieser Lauf erreichte die Prüfung
von Rollback und Wiederanlauf nicht mehr.
[GCR-2026-315](../../governance/change-requests/GCR-2026-315-v2.1-package-update-observation.md)
bindet die Beobachtung an den ausdrücklich neu angelegten Auftrag und
prüft anschließend den gesamten Zustand. Die Ursache des Zeitüberschritts
bleibt offen. Den erneuten Linux-Nachweis lieferte der Lauf für `0fc67a57`.

## 20. Dezember — Nachweis des Branchschutzes für O19

Beim erneuten Prüfen des ha-CPsWMS-Laufs `49048475987` fehlt im archivierten
Regelsatz `23678106` die Liste der Ausnahmen. Der damalige Bericht wertete
sie als leer. [GCR-2026-314](../../governance/change-requests/GCR-2026-314-v2.1-measured-ruleset-proof.md)
korrigiert die Eingangsprüfung für DSCB-L1-REQ-003 auf `feat/axiom-v2.1`.
Die gespeicherte Bewertung bleibt historisch erhalten. Für die erneute
Abnahme des Scanbefunds DSCB-L1-REQ-010 braucht O19 einen neuen Lauf mit
einem Bericht, der die verfügbaren Rohdaten korrekt wiedergibt. Die Änderung
erteilt keine Aktionsfreigabe. [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf.

## 20. Dezember — Testzuordnung für Betrieb und Paketprüfung

Die [Funktionsmatrix](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/generated/reports/axiom-v2.1-functional-coverage.md)
verknüpft EP-052 und CI-020 mit dem Betriebsbericht, seinen Zeitgrenzen
und dem Umgang mit fehlgeschlagenen Aktualisierungen. CI-036 umfasst
auch die Ablehnung fehlender oder fremder ACL-Nachweise im Installationsbericht.
Die synthetischen Linux-Pakettests setzen die benötigten Dateimodi explizit.
So prüfen sie den unzulässigen Modus und die zusätzliche Web-Datei getrennt.
Die Betriebsregeln und die Zugriffsrechte der Installation bleiben unverändert.

## 20. Dezember — Abhängigkeitsprüfung für Python-Lockdateien

Im V2.1-Kern konnte CI-006 eine Änderung an einer einzelnen
`requirements*.lock` übersehen. [GCR-2026-317](../../governance/change-requests/GCR-2026-317-v2.1-dependency-review-lockfiles.md)
ergänzt die Pfadauswahl und übergibt der Dependency Review die beiden
aufgelösten Commit-IDs des Vergleichs. Lokale Git-Tests prüfen die Auswahl
und die Übergabe. Die Ausführung der GitHub-Action auf diesem Stand und
die fachliche Abnahme bleiben offen.

## 18. Dezember — Schutzprüfungen für die PostgreSQL-Testdatenbanken

Für G03 führt der PostgreSQL-Job auf `feat/axiom-v2.1` nach den zwölf
Schema-4-Fällen drei zusätzliche Prüfungen zum Schutz fremder Daten aus.
[GCR-2026-313](../../governance/change-requests/GCR-2026-313-v2.1-schema4-mapping-guards.md)
beschreibt die Bedingungen. Die Änderung in
[PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
braucht einen neuen erfolgreichen CI-Lauf auf dem betreffenden Stand.

## 18. Dezember — Dateigröße bei der Prüfung von Änderungsvorschlägen

Für O30 prüft das Control Center auf `feat/axiom-v2.1` auch bei Vorschlägen
der Version 1 jede Dateigröße anhand des UTF-8-Inhalts. Weicht die Bytezahl
ab, verwirft es die gesamte Ansicht vor der Freigabe. Die Grenzen und
synthetischen Tests beschreibt
[GCR-2026-312](../../governance/change-requests/GCR-2026-312-v2.1-proposal-review-size.md).
[PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
dient der Integration. Für die Abnahme von O30 bleiben der eigenständige
Runtime-Zugang, die unabhängige Prüfung und ein autorisierter Vorschlag mit
Rücklesen auf GitHub erforderlich.

## 18. Dezember — Vollständigkeit der Prüfung öffentlicher Dateien

Für EP-006 auf `feat/axiom-v2.1` in [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
unterscheidet die lokale Prüfung einen Treffer von einer unvollständigen
Prüfung. Fehlende Dateien, Verzeichnisse und unlesbare Office-Metadaten dürfen
keinen Erfolg auslösen. Der Scanner prüft auch UTF-16-kodierte XML-Metadaten.
[GCR-2026-311](../../governance/change-requests/GCR-2026-311-v2.1-public-artifact-scan.md)
beschreibt die Grenzen. Eine Veröffentlichung erfordert weiterhin eine eigene Freigabe.

## 18. Dezember — Stücklistenexport und Übergabe an GitHub Actions

Auf `feat/axiom-v2.1` in [PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
verweist EP-019 auf die Prüfung des Exports für den aktuellen Standardbranch.
CI-030 verknüpft den Workflow mit dem Aufruf des Exporters und den erwarteten
Artefakten. Die lokalen Tests in `tests/test_repository_sbom.py` verwenden
synthetische GitHub-Antworten. Sie prüfen die Zuordnung zum Commit, den Wechsel
des Commits während der Erstellung und die Ablehnung einer fremden Stückliste.
Beide Einträge bleiben bis zur fachlichen Abnahme offen. Ein tatsächlicher
Upload auf GitHub erfordert einen eigenen Nachweis.

## 18. Dezember — Vollständigkeit der Baselines im Installationspaket

[GCR-2026-310](../../governance/change-requests/GCR-2026-310-v2.1-required-baselines.md)
prüft für die Bewertungsdienste beide Pflichtbaselines und das
Kompatibilitätsregister beim Bau, beim Lesen des Archivs und in der
Installation. Vier mit Testschlüsseln signierte Gegenbeispiele auf
`ea69c590` zeigten, dass bisher eine ganze Baseline fehlen konnte.
Für den neuen Stand sind die Paketprüfung und die Abnahme von
[PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
erneut nachzuweisen. Die fachlichen Abnahmegrenzen bleiben erhalten.

## 18. Dezember — Fehler bei der Prüfung der Releasepakete

[GCR-2026-309](../../governance/change-requests/GCR-2026-309-v2.1-release-diagnostics.md)
trennt Fehler im Prüfsummenmanifest von abweichenden Dateiinhalten und
einer falschen Releasekennung. DevSecOps und Architektur brechen die
Bewertung in diesen Fällen weiterhin vor der Regelausführung ab. Die
veröffentlichten Pakete, Tags und die Report-only-Grenze bleiben unverändert.
Für die Auslieferung ist das neu gebaute Paket gesondert zu prüfen.

## 17. Dezember — GitHub-Branch und Commit für O30

[GCR-2026-308](../../governance/change-requests/GCR-2026-308-v2.1-github-proposal-refs.md)
verknüpft Branch-Namen, Eltern-Commit, Git-Baum und Vergleich mit dem
geprüften Vorschlag. Bei widersprüchlichen Antworten stoppt die Runtime
weitere Schreibzugriffe. Nach einem Schreibversuch bleibt der Ausgang bis
zur Klärung offen. Die reale Abnahme von O30 steht weiterhin aus.

## 17. Dezember — Erneute Prüfung der Evidenzhistorie für O16 und O17

[GCR-2026-307](../../governance/change-requests/GCR-2026-307-v2.1-assessment-history-refresh.md)
behebt einen Lesefehler nach einer gemeinsamen Bewertung. Beim Wiederlesen
einer gespeicherten SQL-Kopie erkannte die Runtime auf `92ececfb` nur 392
von 395 Verweisen. Sie prüft die Bewertung jetzt für jede Datenbankkopie
gesondert. Alle Verweise müssen weiterhin exakt übereinstimmen. Der
Versuch mit synthetischer Ausstellerberechtigung liefert keine betriebliche
Bestätigung der Herkunft. O16-C1 und O17-C1 bleiben offen.

## 17. Dezember — Vergleich von Scanbefunden für O19

[GCR-2026-306](../../governance/change-requests/GCR-2026-306-v2.1-scan-delivery.md)
ergänzt den [privaten Prüfauftrag](axiom-v2.1-real-target-qualification.md#private-scan-review-request)
um den Befundtyp und den Vergleich mit einer gespeicherten Bewertung.
Zwei Bewertungen desselben Laufs können denselben Befund belegen.
Widersprüchliche Belege zum selben Lauf stoppen den Vergleich. Für
Prüfaufträge der Version 1 ist eine neue Prüfung erforderlich. Die
Beobachtung eines anderen Laufs löst keine Maßnahme oder Wiederöffnung
aus. O19-C3-FULL bleibt offen.

## 17. Dezember — Vorbereitung der Maßnahmenprüfung für O19

[GCR-2026-305](../../governance/change-requests/GCR-2026-305-v2.1-measured-action.md)
ergänzt einen [privaten Prüfauftrag](axiom-v2.1-real-target-qualification.md#private-scan-review-request)
für `DSCB-L1-REQ-010` bei `joku-dev/ha-CPsWMS`. Der Operator kann die
ursprüngliche Bewertung mit aktuellen GitHub-Daten abgleichen und den
Prüfauftrag erneut erzeugen. Das Architekturprofil des Demo-Consumers
bleibt getrennt. O19-C3-FULL bleibt bis zum Nachweis der realen Herkunft,
Berechtigung, Zustimmung, Maßnahme und Folgeentscheidung offen.

## 17. Dezember — Wiederholte Aufnahme großer Berichte

Beim [Ubuntu-Lauf für 33332324](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49958985439/job/153989307898)
überschritt die zweite Aufnahme des Berichts mit 119 Rollen die Frist
von 90 Sekunden. Die API-Prüfung entfiel.
[GCR-2026-304](../../governance/change-requests/GCR-2026-304-v2.1-joined-validation.md)
vermeidet wiederholte Schemaprüfungen derselben verschachtelten Daten.
Die fachlichen Prüfungen, die Zeitgrenze und das unabhängige Rücklesen
nach dem Schreiben bleiben bestehen. Für O14 sind beide großen Fälle
und die vollständigen Ubuntu-Prüfungen erneut nachzuweisen.

## 17. Dezember — JSON-Typen in synthetischen Lifecycle-Indizes

[GCR-2026-303](../../governance/change-requests/GCR-2026-303-v2.1-lifecycle-index-types.md)
ergänzt die Repositoryprüfung für EP-131 und EP-132. Sie vergleicht die
drei synthetischen Indizes mit der jeweiligen Historie und unterscheidet
dabei Wahrheitswerte, Ganzzahlen und Fließkommazahlen. Die geschützte
Pilotprüfung bleibt unverändert. Aus diesen Tests folgt keine Abnahme von O19.

## 17. Dezember — GitHub-Dateien vor dem Entwurf prüfen

[GCR-2026-302](../../governance/change-requests/GCR-2026-302-v2.1-github-blob-readback.md)
bindet jede vorgeschlagene Datei an die Git-Objekt-ID der geprüften Bytes.
Der Adapter prüft die Antwort beim Hochladen und gleicht beim Rücklesen
Vergleich, Commit-Baum und Dateiinhalt ab. Ein Widerspruch verhindert
den Liefernachweis. Die reale Abnahme von O30 bleibt offen.

## 17. Dezember — Vergleichsbereich bei Rebase-Merges

[GCR-2026-301](../../governance/change-requests/GCR-2026-301-v2.1-documentation-range.md)
korrigiert CI-017 für mehrteilige Rebases. Auf `59effe7a` konnte ein letzter
Dokumentationscommit frühere Implementierungspfade verdecken. Bei linearer
Historie prüft der Workflow die Ereignisbasis und die Anzahl der Commits
und Dateien. Der [Leitfaden](../guides/documentation-after-merge.md#vergleichsbereich-kontrollieren)
beschreibt den manuellen Wiederanlauf. Die Tests verwenden synthetische
Ereignisse. Eine reale Veröffentlichung bleibt gesondert nachzuweisen.

## 17. Dezember — Dokumentationsentwurf und GRS-013

[GCR-2026-300](../../governance/change-requests/GCR-2026-300-v2.1-documentation-draft.md)
bindet CI-017 an einen neuen Automationsbranch und überprüft vor jedem
Prüfauftrag den Entwurf. EP-002 bewertet die Kombination aus Workflow und
Publisher. Änderungen an einem der beiden Bestandteile erfordern eine
erneute Prüfung. Der [Betriebsleitfaden](../guides/documentation-after-merge.md)
beschreibt Wiederholungen und Abbrüche. Reale Veröffentlichung, administrative
Einstellungen und menschliche Abnahme bleiben gesondert nachzuweisen.

## 17. Dezember — Testzuordnung für die manuelle Ergebnisaufnahme

Bei `3d714e4a` waren 988 Testdefinitionen erfasst. Davon waren 945 mit
mindestens einem Inventareintrag verknüpft. [GCR-2026-299](../../governance/change-requests/GCR-2026-299-v2.1-intake-coverage.md)
ergänzt die fehlenden Verweise für das manuelle Profil mit 16 Kontrollen.
Der [Abdeckungsbericht](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/generated/reports/axiom-v2.1-functional-coverage.md)
zählt jede verknüpfte Testmethode einmal. Testausführung, fachliche Abnahme
und die Auswahl offizieller Ergebnisse bleiben gesondert nachzuweisen.

## 17. Dezember — Kapazitätsprüfung mit eigenständigem Start

Bei `be2d107e` konnte GitHub die Testdaten für sechs Repositories vor dem
ersten Lauf nicht laden. [GCR-2026-298](../../governance/change-requests/GCR-2026-298-v2.1-capacity-fixtures.md)
trennt das Laden der Testdaten von der Auswahl paralleler Tests.
Zur Prüfung gehören der isolierte Start, der Prozessneustart und die
Auswertung beider Durchläufe. Die Abnahme des Kernprodukts bleibt offen.

## 17. Dezember — Vollständige Prüfung auf dem Ubuntu-Runner

[GCR-2026-297](../../governance/change-requests/GCR-2026-297-v2.1-disposable-test-workers.md)
behandelt zwei Zeitüberschreitungen auf GitHub. Bei `62aaa888` endete die
Prüfung während der zehnten von zwölf Aktionen. Neun Testmodule können ihre
unabhängigen Fälle auf bis zu vier Prozesse verteilen. Jede Installation,
jedes Update und jeder Rückfall erfordern weiterhin die vollständige
Validierung des jeweiligen Kandidaten. Der [CI-Leitfaden](../guides/axiom-ci-test-tiers.md#independent-test-cases-on-the-disposable-runner)
beschreibt die Gegenproben. Der gehostete Gesamtlauf und die Abnahme bleiben
offen. Die private VM bleibt ausgeschlossen.

## 16. Dezember — Getrennte Nachweise für zwei Stücklisten

[GCR-2026-296](../../governance/change-requests/GCR-2026-296-v2.1-dependency-sbom-replay.md)
unterscheidet die Stücklisten für Anwendung und CI im selben Archiv.
Auf `134b2663` kollidierten beide bei der Herkunftsprüfung. Ein isolierter
Entwurf konnte 17 synthetisch signierte Nachweise mit 105 Originalen
gemeinsam auswerten. Alle 16 Kontrollwerte blieben unverändert. Die
früheren Konflikte bleiben nachvollziehbar. Der Versuch erteilt keine
Freigabe. Für O16 und O17 fehlen weiterhin die reale Bestätigung durch
den Produzenten und die vollständigen Nachweise für die Replay-Prüfung.

## 16. Dezember — Herkunftsnachweise für gestreamte Images

[GCR-2026-295](../../governance/change-requests/GCR-2026-295-v2.1-streamed-image-proofs.md)
gleicht die Größenprüfung für gestreamte Service-Images an die bestehende
Containerbewertung an. Im isolierten Test des Vorgängers `0a27b27a`
scheiterte der Nachweis für das Neo4j-Image bereits vor der Signaturprüfung.
Die Stücklisten der Anwendung und der CI aus demselben Quellarchiv erhalten
bislang denselben Replay-Schlüssel. Die dafür nötige Korrektur muss bestehende
Erstnachweise erhalten. Die Testsignaturen begründen keine reale
Erzeugerberechtigung. O16 und O17 bleiben offen.

## 16. Dezember — GitHub-Entwürfe und Rücklesen

[GCR-2026-294](../../governance/change-requests/GCR-2026-294-v2.1-github-draft-readback.md)
bindet den GitHub-Entwurf bei Erstellung und erneutem Abruf an die geprüfte
Basisrevision, das Repository und die PR-Nummer. Widersprüchliche Antworten
dürfen keinen erfolgreichen Lieferbeleg erzeugen. Die reale Abnahme von O30
bleibt bis zum berechtigten Ablauf mit unabhängiger Prüfung offen.

## 16. Dezember — GitHub Actions und Prüfung der Archivdaten

Für `93da57ed` weist die Messbaseline 1.1 im Kernprofil **26 von 31 Outcomes**
und **56 von 63 technischen Kriterien** nach. Lokal sind es 29 von 29 Outcomes
und 58 von 58 Kriterien. Beide Meilensteine haben offene Freigabebedingungen.
Der [Nachweis für O31](axiom-v2.1-real-target-qualification.md#github-actions-in-the-core-profile)
gilt für die benannte GitHub-Kombination. Die technische Prüfung von O08,
O16, O17, O19 und O30 bleibt offen. Der Messstand gilt nur für die angegebene
Revision. Die Abnahme nachfolgender Änderungen erfolgt getrennt.

[GCR-2026-293](../../governance/change-requests/GCR-2026-293-v2.1-archive-facts.md)
ergänzt den Abgleich von Prüfsumme und Größe eines GitHub-Archivs mit separat
erfassten Laufdaten. Für O16 und O17 fehlen weiterhin die reale Zuordnung
zum berechtigten Erzeuger und der vollständige Wiederholungsnachweis.
Der Fall `DSCB-L1-REQ-010` bleibt im Report-only-Modus.

## 16. Dezember — Prüfung bereitgestellter Lifecycle-Belege

Auf `feat/axiom-v2.1` ergänzt [GCR-2026-292](../../governance/change-requests/GCR-2026-292-v2.1-lifecycle-review.md)
den [gemeinsamen Prüfweg](../evidence/governance-lifecycle-contract.md#review-supplied-lifecycle-evidence)
für EP-082, EP-083, EP-092, EP-097, EP-114 und EP-120. Lauf- und
Maßnahmenbelege lassen sich außerhalb der Installation prüfen, ergänzen
und erneut auswerten. Ein Entwurf erteilt keine Zustimmung.

Damit haben alle 202 Einträge des Kernumfangs eine Teilzuordnung. Die acht
zurückgestellten Einträge bleiben im historischen Inventar als offen sichtbar.
Die Zuordnung enthält Testdefinitionen. Für die fachliche Abnahme bleiben
Ausführungsnachweise, unabhängige Herkunftsprüfung und die jeweiligen
Betriebsentscheidungen erforderlich. Die Demo für `operation_readiness`
ersetzt den realen O19-Fall `DSCB-L1-REQ-010` nicht.

## 16. Dezember — Synthetische Übersicht und Viewer im Paket

[GCR-2026-291](../../governance/change-requests/GCR-2026-291-v2.1-synthetic-overview.md)
verbindet EP-041 und EP-043 mit dem [Export im Paket](../evidence/governance-lifecycle-contract.md#export-the-synthetic-overview-and-viewer).
Für 121 von 135 Einstiegspunkten gibt es jetzt eine teilweise Zuordnung.
Insgesamt sind 196 von 210 Einträgen teilweise zugeordnet. 14 Einstiegspunkte
bleiben offen. Die Zuordnung allein belegt keine fachliche Abnahme.

Der Messstand für `0a4bd8a1` vom 16. Dezember um 19:21 Uhr MEZ umfasst
lokal 29 von 29 technische Outcomes und 10 von 13 Pflichtkriterien.
Im Gesamtziel waren es 25 von 32 und 10 von 15. Die private VM bleibt
ausgeschlossen.

## 16. Dezember — Dokumentenvorschau und Pages

[GCR-2026-290](../../governance/change-requests/GCR-2026-290-v2.1-publication-handoff.md)
verbindet CI-016 und CI-028 mit der [gemeinsamen Prüfung](../../publishing/doc-as-code-pilot/index.md#prufung-in-der-ci).
Für alle 37 CI-Definitionen gibt es damit Zuordnungen zu Diensten und zu
positiven und negativen Tests. Von 210 Einträgen sind 194 teilweise zugeordnet.
Für 16 Einstiegspunkte fehlt die Zuordnung noch. Die Veröffentlichung auf
GitHub Pages und die fachliche Abnahme bleiben getrennte Schritte.

Der Messstand für `a7358521` vom 16. Dezember um 18:56 Uhr MEZ umfasst
lokal 29 von 29 technische Outcomes und 10 von 13 Pflichtkriterien.
Im Gesamtziel waren es 25 von 32 und 10 von 15. Die private VM bleibt
ausgeschlossen.

## 16. Dezember — Synthetische Lifecycle-Abläufe im Paket

Auf `9cb06172` fehlten der Vertragsprüfung und vier Demos ihre Testdaten.
[GCR-2026-289](../../governance/change-requests/GCR-2026-289-v2.1-synthetic-lifecycle-package.md)
ergänzt acht benannte JSON-Dateien. Die [Anleitung](../evidence/governance-lifecycle-contract.md#installed-synthetic-lifecycle-checks)
trennt die Tests im Paket von der Prüfung der Pilot-Historie im Git-Checkout.
Von 210 Einträgen sind 192 teilweise zugeordnet. Für 16 Einstiegspunkte und
zwei CI-Definitionen steht die Zuordnung noch aus. Die Tests erteilen keine
Freigabe für O19.

Der letzte Messstand für `9cb06172` um 18:27 Uhr MEZ umfasst 29 von 29
technischen Outcomes lokal und 25 von 32 im Gesamtziel. Bei den Pflichtkriterien
sind es 10 von 13 und 10 von 15. Die private VM bleibt ausgeschlossen.

## 16. Dezember — Diagnoseausgaben und unveränderte Eingaben

Bei der Prüfung von EP-095 und EP-096 auf `fe7154ac` überschrieben beide
Befehle in vier synthetischen Fällen eine Eingabedatei über einen Hardlink.
[GCR-2026-288](../../governance/change-requests/GCR-2026-288-v2.1-diagnostic-output.md)
schützt Bericht, Kontext und signierte Installation. Die Zuordnung beider
Einstiege umfasst jetzt die Tests für die jeweiligen Adapter und die Ausgabe.
Die Kandidaten bleiben ungeprüft und lösen keine Aktion aus.

Der Messstand für `fe7154ac` umfasst 29 von 29 technische Outcomes lokal
und 25 von 32 im Gesamtziel. Bei den Pflichtkriterien sind es 10 von 13
und 10 von 15. Diese Zahlen gelten für den Ausgangsstand. O19 und die
Abnahme des Gesamtziels bleiben offen. Die private VM bleibt ausgeschlossen.

## 16. Dezember — Entscheidungsvorbereitung aus dem installierten Paket

Auf `f2c93802` erzeugte bereits ein lesender Abruf der DSCB-Warteschlange
eine zusätzliche Sperrdatei. Dadurch schlug die erneute Paketprüfung fehl.
[GCR-2026-287](../../governance/change-requests/GCR-2026-287-v2.1-publication-read.md)
trennt die Lesezugriffe von der Veröffentlichung. O08 bleibt bis zum
Nachweis einer echten autorisierten Entscheidung und ihrer Wirkung offen.

Für denselben Ausgangsstand bestand der [native Paketwechsel auf GitHub](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49838177186/job/153588187232)
unter Linux mit 151 Prozessprüfungen und zwei Git-Vergleichen. Die Signaturen
stammen aus dem Testaufbau. Die private VM bleibt ausgeschlossen.
Der Messstand für `f2c93802` umfasst lokal 29 von 29 technische Outcomes
und 10 von 13 Pflichtkriterien, im Gesamtziel 25 von 32 und 10 von 15.
Der Paketwechsel allein ändert diese Zählung nicht.

## 16. Dezember — Linux-Prüfung und GitHub-Artefakte auf feat/axiom-v2.1

Der Maintainer hat die private VM aus dem weiteren Testbetrieb genommen.
Die früheren Abbrüche bleiben dokumentiert. Die vier Ubuntu-Installationen
auf GitHub und der separate Linux-Container haben unterschiedliche Aufgaben.
Für [cf06b35f](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49827497341)
bestanden die Dienstprüfungen auf Ubuntu 24.04 und 26.04 jeweils auf x86_64
und ARM64. Im isolierten Debian-12-Container auf ARM64 bestand dasselbe
testsignierte Paket wie auf dem Mac 17 Tests und fünf zusätzliche ACL-Fälle.
Diese Prüfung umfasst weder systemd noch eine reale IdP-Abnahme.

Beim Vergleich mit dem [Messlauf vom 13. Dezember](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475987)
stimmten 105 Originale auf beiden Plattformen überein. Die beiden
Replay-Gruppen umfassen zusammen 45 verschiedene Beiträge. Die historischen
Staging-Belege vom September gehören zu anderen Läufen. O16-C1 und O17-C1
bleiben offen. Die Jobprotokolle ersetzen keine unabhängige Attestierung.

[GCR-2026-286](../../governance/change-requests/GCR-2026-286-v2.1-github-ci-custody.md)
ergänzt die GitHub-Prüfung um einen Vergleich nach dem erneuten Öffnen
beider Speicher. Der vorherige Messstand für `cf06b35f` umfasst lokal
29 von 29 technische Outcomes und 10 von 13 Pflichtkriterien, im Gesamtziel
25 von 32 und 10 von 15. [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt ein Entwurf. Die neue Prüfung benötigt einen eigenen GitHub-Lauf.

## 16. Dezember — PostgreSQL-Historie bei der Wiederherstellung

Der Messstand für `0b407b5d` um 15:07 Uhr MEZ umfasst lokal 29 von 29
technischen Outcomes und 10 von 13 Pflichtkriterien. Für das Gesamtziel
sind es 25 von 32 und 10 von 15. O19 bleibt nach dem privaten Entwurf
offen. Die persönliche Betriebsannahme und der aktuelle Scan stehen aus.

Auf `feat/axiom-v2.1` gruppiert die globale Wiederherstellungsprüfung die
Ereignisse pro Auftrag in einer gemeinsamen Abfrage.
[GCR-2026-285](../../governance/change-requests/GCR-2026-285-v2.1-group-recovery-events.md)
beschreibt den lokalen Vergleich und die Grenzen der Messung. Die 19
PostgreSQL-Wiederherstellungstests und 15 Prüfungen zu Datenbankzuordnung,
Historie und Producer-Kompatibilität bestanden auf dem Mac mit Testdaten.
Der [Integrations-PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt ein Entwurf. Die vollständige CI und die private VM sind separat
nachzuweisen.

## 16. Dezember — Messbefund für O19 auf `feat/axiom-v2.1`

Der Maintainer hat für `joku-dev/ha-CPsWMS` die Vorbereitung des Scanbefunds
`DSCB-L1-REQ-010` aus dem [Messlauf](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475987)
gewählt. Der [Leseweg](axiom-v2.1-real-target-qualification.md#measured-scan-case)
prüft den gespeicherten Auftrag, die Herkunftsangaben und die ursprünglichen
Belege. Er gibt einen privaten Entwurf aus. Die Architekturdiagnose bleibt
davon getrennt. [GCR-2026-284](../../governance/change-requests/GCR-2026-284-v2.1-measured-case.md)
beschreibt die Grenzen. O19 braucht weiterhin eine aktuelle authentifizierte
Beobachtung, gebundene Rollen und persönliche Aktionsnachweise einschließlich
Abschluss oder Wiederöffnung. [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf. Die Messung für `169a7378` gilt für den Vorgänger.

## 16. Dezember — Reales Ziel für O19 auf `feat/axiom-v2.1`

Der Maintainer hat `joku-dev/ha-CPsWMS` für AX21-O19-C3-FULL ausgewählt.
[Der Architektur-Job](https://github.com/joku-dev/ha-CPsWMS/actions/runs/49048475924/job/150871544765)
checkt die Anwendung und die Governance-Baseline direkt aus. Der Abgleich
auf `a1439140` ergab vier bestandene Gates. Die separate OPA-Prüfung
bestätigte `operation_readiness`. Der bestehende Demo-Operator lehnte die
abweichende Repository-ID ab.

[GCR-2026-283](../../governance/change-requests/GCR-2026-283-v2.1-ha-architecture-diagnostic.md)
ergänzt die wiederholbare [Diagnose](axiom-v2.1-real-target-qualification.md#ha-cpswms-architecture-diagnostic).
O19 bleibt bis zur eigenen Betriebsannahme mit Rollen, persönlicher Zustimmung
und echtem Aktionsnachweis offen. Die Auswahl erteilt keine Schreibfreigabe.
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf. GitLab und IdP bleiben zurückgestellt.

## 16. Dezember — Quellenprüfung und Messstand auf `feat/axiom-v2.1`

Für `e0480b09` bestanden alle 15 GitHub-Workflows. Im
[PostgreSQL-Test](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49753005683/job/153268854447)
liefen zwölf Tests in 531,312 Sekunden durch. Die Zeitgrenze blieb bei 600
Sekunden. Ein erfolgreicher Lauf lässt die Ursache früherer Abbrüche offen.
Der Test auf der privaten VM bleibt getrennt von den GitHub-Installationen.

Der Messstand vom 16. Dezember um 11:59 Uhr MEZ weist lokal 29 von 29
technischen Outcomes und 11 von 13 Pflichtkriterien aus. Für das Gesamtziel
sind es 25 von 32 und 11 von 15. Im installierten Mac-Paket stimmten die 16
technischen Entscheidungen für den archivierten Consumer-Lauf `49048475987`
mit V1 überein. Für 25 historische Ergebnisse fehlt der vollständige Kontext
zur Vertrauensprüfung und Wiederholung. O16-C1 und O17-C1 bleiben offen.

[GCR-2026-282](../../governance/change-requests/GCR-2026-282-v2.1-source-decision-queue.md)
kennzeichnet 783 offene historische Fundstellen zur Prüfung am Original.
O08 erfordert weiterhin Entscheidungen der zuständigen Personen.
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt ein Entwurf. Die Messwerte gelten für den genannten Commit.

## 16. Dezember — Erneute Zeitüberschreitung im Producer-Test

Auf dem signierten Stand `c161e294` bestanden 14 von 15 GitHub-Workflows.
Die [Ubuntu-Referenz](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49722944442/job/153170658736)
meldete 1.117 Runtime-Tests mit 87 Auslassungen und 169 bestandene API-Tests.
Die vier verwalteten Linux-Installationen und die separate GitHub-VM-Installation
bestanden. Die private VM war über SSH nicht mehr erreichbar.

Der [PostgreSQL-Producer](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49722944442/job/153170658323)
überschritt erneut die 600-Sekunden-Grenze. Die letzte Meldung war
`race_setup`. [GCR-2026-281](../../governance/change-requests/GCR-2026-281-v2.1-producer-timing.md)
ergänzt Zeitmessungen, um den Fehler einzugrenzen. Die Ursache bleibt offen.

Die Messung für `c161e294` vom 16. Dezember um 08:04 Uhr MEZ weist lokal
29 von 29 technische Ergebnisse und 10 von 13 Pflichtkriterien aus. Für
das Gesamtziel sind 25 von 32 Ergebnissen und 10 von 15 Pflichtkriterien
belegt. G03-C1 und G03-C2 sind fehlgeschlagen. [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf. Die Ergebnisse des nächsten CI-Laufs stehen aus.

## 16. Dezember — PostgreSQL und private VM

Auf dem signierten Stand `5df39ca7` bestanden mit demselben testsignierten
Paket 39 Prüfungen auf dem Mac und 46 auf der privaten Ubuntu-VM. Auch die
vier verwalteten Linux-Installationen bestanden. Die VM konnte das Mac-Archiv
lesen und anschließend eine eigene signierte Sicherung erstellen. Nach der
Wiederherstellung stimmten die 39 Aufträge, ihre Ereignisse und die manuelle
Historie überein. Der getrennte Legacy-Gesamttest erreichte vier von fünf
Prüfpunkten und endete nach 40 Minuten während der Sicherung.

Im [PostgreSQL-Job](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49704806691/job/153110792687)
überschritt der Producer-Test die 600-Sekunden-Grenze. Auch die Bereinigung
schlug fehl. G03 bleibt offen. Der lokale Gegenversuch auf PostgreSQL 17.12
bestand alle 15 Tests. [GCR-2026-280](../../governance/change-requests/GCR-2026-280-v2.1-postgresql-event-summary.md)
verringert die Zahl der Abfragen bei der Ereignisprüfung. Die Wirkung auf
GitHub und die Paketqualifikation des Folgestands stehen noch aus.

Die Messung für `5df39ca7` vom 16. Dezember um 05:05 Uhr MEZ weist lokal
29 von 29 technischen Ergebnissen und 10 von 13 Pflichtkriterien aus.
Für das Gesamtziel sind 25 von 32 Ergebnissen und 10 von 15 Pflichtkriterien
belegt. [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf. GitLab, die echte IdP-Entscheidung und die fachlichen
Freigaben bleiben offen. Der Betrieb bleibt report-only.

## 16. Dezember — Historie in der privaten Wiederherstellung

Der signierte Zwischenstand `6ed3a37b` bestand die vollständige
Repository-Prüfung mit 1.644 Tests, 168 gezielte lokale Tests und den
Legacy-Quelltest auf dem Mac bis zur signierten Wiederherstellung. Auf der
privaten Ubuntu-VM benötigte ein Diagnoselauf mit demselben Laufzeitcode
130,8 Sekunden für die erste und 291,8 Sekunden für die gemischte Bewertung.
Der Lauf belegt diese Abschnitte. Die komplette VM-Abnahme bleibt offen.

[GCR-2026-279](../../governance/change-requests/GCR-2026-279-v2.1-staged-assurance-history.md)
verwendet die vollständig geprüfte Historie innerhalb eines privaten
Schema-4-Prüflaufs erneut. Der abschließende unabhängige Durchlauf bleibt
erhalten. Bei der Wiederherstellung desselben synthetischen Testarchivs mit
39 Aufträgen und 408 Dateien auf dem Mac sank die Zahl der Aufrufe der
Historienprüfung einschließlich verschachtelter Prüfungen von 20 auf vier.

Für den integrierten Stand stehen die Paketqualifikation, die vier
verwalteten Linux-Installationen, die CI und die Neubewertung beider
Messprofile aus. [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf. GitLab und die echte IdP-Entscheidung bleiben offen.

## 16. Dezember — Prüfung der Auftragsdaten

Auf dem signierten Stand `92ddb7ae` bestanden mit demselben testsignierten
Paket 33 Tests auf dem Mac und 40 auf der privaten Ubuntu-VM. Die
Linux-Rechte wurden unter der Eigentümeridentität geprüft. Die drei
Unterbrechungen beim Paketwechsel bestanden auf dem Mac jeweils mit SQLite
und PostgreSQL. Der vollständige Legacy-Quelltest bestand auf dem Mac.
Auf der VM bestätigte ein Diagnoselauf mit identischem Laufzeitcode die
Annahme, Duplikaterkennung und Historie von 119 Einträgen. Nach 40 Minuten
endete er während der Prüfung des Rechteentzugs vor Veröffentlichung.
Der Nachweis für Sicherung und Wiederherstellung blieb dort offen.

[GCR-2026-278](../../governance/change-requests/GCR-2026-278-v2.1-sqlite-heartbeat-payload.md)
begrenzt wiederholte Prüfungen identischer Auftragsdaten auf die laufende
SQLite-Transaktion. Jede neue Transaktion prüft den vollständigen Auftrag.
Neue Paketnachweise und die Neubewertung beider Meilensteine stehen aus.
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt im Entwurf. GitLab und die echte IdP-Entscheidung bleiben offen.

## 16. Dezember — Laufzeit der SQLite-Aufträge

Auf dem signierten Stand `8eef0eae` bestanden mit demselben testsignierten
Paket 29 Tests auf dem Mac und 36 auf der privaten Ubuntu-VM. Die Prüfung
der Linux-Zugriffsrechte erfolgte unter der Eigentümeridentität. Die vier
verwalteten Installationen mit eigenem Dienstkonto gehören zu `bf3dcd99`.
Auf dem Mac bestanden die unterbrochenen Paketwechsel mit SQLite und
PostgreSQL sowie der vollständige Legacy-Quelltest. Auf der privaten VM
erreichte der Quelltest nach erfolgreicher Duplikat- und Historienprüfung
für 119 Einträge die Grenze von 40 Minuten.

[GCR-2026-277](../../governance/change-requests/GCR-2026-277-v2.1-sqlite-worker-wal.md)
hält das SQLite-Schreibprotokoll während eines Auftrags geöffnet.
Die Zeitgrenzen bleiben erhalten. Für die geänderten Paketbestandteile
stehen eigene Installationsnachweise und die Neubewertung beider
Meilensteine aus.

## 16. Dezember — Linux-Dienstkonto und Prüfung von Originalbelegen

Für den signierten Stand [`bf3dcd99`](https://github.com/joku-dev/devsecops-governance-framework/commit/bf3dcd995c3867a3aa5c5ae0a31c31098805037f)
belegen die [vier Linux-Installationen](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49671367475)
beide Kriterien von O24. Die Messung um 00:26 Uhr MEZ ergab lokal 29 von
29 technischen Outcomes und 10 von 13 Pflichtkriterien, im Gesamtziel
25 von 32 und 10 von 15. Beide Meilensteine blieben offen. Die vollständige
CI, der Legacy-Fall auf der privaten VM und der Abschluss von
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
standen aus. GitLab bleibt offen. Die echte IdP-Entscheidung folgt später.

[GCR-2026-276](../../governance/change-requests/GCR-2026-276-v2.1-sqlite-receipt-scan.md)
begrenzt wiederholte SQLite-Schreibvorgänge beim Lesen vorhandener Belege.
Jeder Beleg behält seine eigene Prüfung. Für den geänderten Paketinhalt
müssen die Installationsnachweise erneuert werden.


## 15. Dezember — Dateizugriff im installierten Linux-Paket

Für den signierten lokalen Stand `feb4b724` sind 28 von 29 lokalen
Outcomes und 24 von 32 im Gesamtgoal technisch nachgewiesen. O24 bleibt
lokal offen. Die vier Installationsläufe auf `a61add5e` gelten für den
Vorgänger. [GCR-2026-275](../../governance/change-requests/GCR-2026-275-v2.1-installed-linux-acl.md)
ergänzt die Prüfung effektiver Dateirechte unter dem Dienstkonto. Der
Nachweis am neuen Paket auf Ubuntu 24.04 und 26.04 für x86_64 und ARM64
steht aus. GitLab bleibt offen. Die IdP-Entscheidung folgt später.

## 15. Dezember — Große signierte Ergebnisberichte

Der [Integrations-PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
erreichte den signierten Stand `a61add5e`. Alle vier nativen
[Linux-Installationen](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49627858623)
bestanden. Die gesonderte Prüfung effektiver Zugriffslisten blieb bei
der Messung um 20:36 Uhr MEZ offen. Lokal waren 27 von 29 technischen
Outcomes und 10 von 13 Pflichtgates belegt, im Gesamtgoal 23 von 32 und
10 von 15. Beide Meilensteine blieben offen.

Der vorherige Ubuntu-Lauf scheiterte bei der Aufnahme des großen
Gruppenberichts und beim Legacy-Fall. [GCR-2026-274](../../governance/change-requests/GCR-2026-274-v2.1-joined-publication-validation.md)
bindet die geprüfte Veröffentlichung an den tatsächlich gelesenen Auftrag
und vermeidet die doppelte Prüfung seiner Historie. Für O14 sind Aufnahme,
Wiederholung, Historie und Wiederherstellung erneut nachzuweisen. Das
Zeitlimit von 90 Sekunden und die Prüfungen der Originale bleiben bestehen.

## 15. Dezember — PostgreSQL-Verbindungen im Worker

Auf dem signierten Stand c3239407 benötigte die lokale Demo 20 statt 40
direkte OPA-Abfragen bei neun bytegleichen Berichten. Alle 1.640
Repository-Tests bestanden. Die installierte Auswertung auf dem Mac
verwendete eine Testsignatur und zwei externe synthetische Beispiele.

Im [GitHub-Lauf auf 89667dd5](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49579610502/job/152667162854)
erreichte der Producer-Test sein Zeitlimit. Die
[lokale Untersuchung](../../governance/change-requests/GCR-2026-273-v2.1-worker-heartbeats.md)
zeigte häufige Verbindungsaufbauten beim Prüfen des Worker-Auftrags.
Die Wiederverwendung ist auf dieselbe Ausführung und denselben Thread
beschränkt. Jede Prüfung liest den Zustand in einer eigenen Transaktion.
Der Nachweis auf GitHub bleibt offen und für die Abnahme erforderlich.

## 15. Dezember — Gemeinsame Auswertung der lokalen Demo

Der signierte Stand `e44d5908` bestand alle 1.635 Repository-Tests und den
strengen Dokumentationsbau. Auf dem Mac erfasste der installierte Dienst
mit Testsignatur 224 Implementierungspfade unter 621 Änderungen. Der
[Integrations-PR](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
stand bei dieser Prüfung noch auf `89667dd5`.

[GCR-2026-272](../../governance/change-requests/GCR-2026-272-v2.1-demo-scenarios.md)
verbindet EP-115 mit der gemeinsamen Kontrollauswertung. Die lokale Demo
übernimmt die zehn Richtlinienergebnisse jedes Beispiels direkt aus dessen
Kontrollbericht. Befunde bleiben sichtbar. Fehlerhafte Auswertungen stoppen
die Berichtserstellung. Die Beispiele belegen keine Verbraucherabnahme.

## 15. Dezember — Dokumentationsabgleich nach Implementierungsänderungen

Für den signierten Stand `fb4efd0d` bestätigte die Messung um 18:15 Uhr MEZ
lokal 28 von 29 technischen Outcomes und 10 von 13 Pflichtgates. Im Vollprofil
waren es 24 von 32 und 10 von 15. Die Prüfung von O03 und O04 berücksichtigte
widersprüchliche GitHub-Laufversuche. Der direkte Paketwechsel auf dem Mac
bestand mit SQLite auch nach drei Prozessabbrüchen. Für O24 fehlt der
Linux-Nachweis dieses Pakets. Alle fünf [GitHub-VM-Jobs](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49579610442)
bestanden auf dem früheren PR-Stand `89667dd5`.

[GCR-2026-271](../../governance/change-requests/GCR-2026-271-v2.1-documentation-reconciliation.md)
verbindet den Abgleich für FP-22, EP-106 und CI-017 mit Änderungen an Diensten,
Deployment, Konfiguration und Abhängigkeiten. Die [Funktionszuordnung](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/generated/reports/axiom-v2.1-functional-coverage.md)
trennt die lokalen Prüffälle von der offenen redaktionellen Abnahme,
Vorschau und Veröffentlichung. Eine Paketaussage zum neuen Stand setzt
die erneute Prüfung des betroffenen Pakets voraus.

## 15. Dezember — GitHub-Jobs und Laufversuche

Der lokal signierte Stand `847ecd56` bestand die Pflichtvalidierung mit
1.629 Repository-Tests und 43 gezielte Prüfungen am Kandidatenbaum.
Beim direkten Paketwechsel von `cff76466` auf dem Mac blieben frühere
Ergebnisse und Ereignisse auf SQLite und PostgreSQL 17.12 erhalten.
Beide Testläufe verwendeten synthetische Identitäten und drei gezielte
Prozessabbrüche. Der neue Worker schloss den Ersatzauftrag ab.

Die [Messung](../agents/axiom-v2.1-measurement.md) um 17:45 Uhr MEZ
ergab für `847ecd56` lokal 28 von 29 technische Outcomes und 10 von 13
Pflichtgates. Im Vollprofil waren es 24 von 32 und 10 von 15. Für O24
fehlte die Linux-Prüfung dieses Pakets. Die vier Ubuntu-Installationen
im [PR-Lauf](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49579610502)
gehören zu `89667dd5`. Der [Reviewbericht](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49579610582)
kennzeichnete den veröffentlichten Nachweis als veraltet.

Anschließend zeigten synthetische Gegenproben auf `847ecd56`, dass der
GitHub-Adapter abweichende Laufversuche einzelner Jobs akzeptierte.
Die bisherigen positiven Nachweise decken diesen Fall für O03 und O04
nicht ab. [GCR-2026-270](../../governance/change-requests/GCR-2026-270-v2.1-github-job-attempt.md)
ergänzt die Prüfung. Eine erneute fachliche Bewertung sowie Paket- und
CI-Nachweise für den Nachfolger stehen aus.

## 15. Dezember — PostgreSQL und Wiederherstellung

Der signierte lokale Stand `2ca2d2c5` enthält die Änderungen an den Testhilfen.
Die 109 gezielten Fälle einschließlich der separaten HTTPS- und PostgreSQL-Läufe
sowie die 1.629 Repository-Tests bestanden. Das Mac-Paket mit Testsignatur
enthielt 1.819 Dateien. [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
stand bei dieser Prüfung auf `89667dd5`. Der [macOS-Lauf](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49579610502/job/152667163723)
erhielt keinen Runner. Der erneute CodeQL-Scan und die CI-Abnahme bleiben offen.

[GCR-2026-269](../../governance/change-requests/GCR-2026-269-v2.1-recovery-stream.md)
ändert den Datenabruf bei der Prüfung der Wiederherstellungsanker. Der frühere
PostgreSQL-Timeout bleibt ein offener CI-Befund. Die lokale Profilierung
auf `cff76466` erklärt die Ursache auf dem GitHub-Runner bisher nicht.

## 15. Dezember — Installierte Dokumentenprüfung und Testdaten

Auf `feat/axiom-v2.1` enthält der signierte Commit `31f9c7b0` die
[Dokumentenprüfung ohne Git](../../governance/change-requests/GCR-2026-267-v2.1-installed-document-review.md).
Das lokal installierte Mac-Paket mit Testsignatur prüfte 1.818 Dateien vor
und nach zwei Positivfällen und neun erwarteten Ablehnungen. Die gespeicherte
Projektion blieb veraltet. Die Neuberechnung verwendete synthetische Daten.

[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
stand bei dieser Prüfung auf `89667dd5`. Der zugehörige
[CodeQL-Check](https://github.com/joku-dev/devsecops-governance-framework/runs/152669004311)
meldete neun Fundstellen in Tests und Testhilfen.
[GCR-2026-268](../../governance/change-requests/GCR-2026-268-v2.1-test-data-boundaries.md)
beschreibt die Änderungen und Gegenproben. Ein erneuter Scan und die vollständige
CI-Abnahme stehen aus. Die Messung von `cff76466` bleibt historisch.
GitLab bleibt offen. Der echte IdP folgt später.

## 15. Dezember — Konsistenz des Laufkontexts

Auf `feat/axiom-v2.1` liegt der signierte Stand `6910b8ed` lokal vor
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
Der [VM-Lauf für den Vorgänger](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49536709162)
bestand mit zwölf Aktionen einschließlich fünf vorgesehener Ablehnungen.
Die [Consumer-Prüfung](axiom-v2.1-real-target-qualification.md) bestätigte die
fachlichen Ausgaben für die zugeordneten Eingaben. Acht synthetische
Gegenproben zeigten jedoch, dass beide DevSecOps-Profile widersprüchliche
Angaben im Laufkontext akzeptierten.
[GCR-2026-264](../../governance/change-requests/GCR-2026-264-v2.1-domain-run-context.md)
ergänzt die Prüfung für neue Aufträge. Der frühere positive Nachweis
für O10-C2 deckt diese Fälle nicht ab. Die Messung für `cff76466` bleibt
historisch. Paket-, CI- und Abnahmenachweise sind revisionsgebunden.

## 15. Dezember — Bindung des Artefakts an das Laufergebnis

Der signierte Stand `cff76466` ist in [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
enthalten. Der [GitHub-Abruf](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49536709883/job/152514925995)
und die vier Linux-Installationen bestanden. Die [Messung](../agents/axiom-v2.1-measurement.md)
um 13:28 Uhr MEZ verzeichnet lokal 29 von 29 technische Outcomes und im
Vollprofil 25 von 32. Die Abnahme bleibt offen. Der [CodeQL-Check](https://github.com/joku-dev/devsecops-governance-framework/runs/152516260794)
meldete neun Befunde. Die vollständige Runtime-Suite, PostgreSQL und das
VM-Deployment liefen am Stichtag noch.

[Die Gegenprüfung mit Consumer-Daten](axiom-v2.1-real-target-qualification.md)
ergänzt die lesenden Nachweise. Drei separate synthetische Gegenproben zeigten,
dass der gepufferte Abruf auf `cff76466` Änderungen der Laufbeobachtung während
des Downloads übersah. [GCR-2026-263](../../governance/change-requests/GCR-2026-263-v2.1-ci-observation-binding.md)
bindet die Übernahme an beide Beobachtungen. Die Messung gilt für den Vorgänger.
Ein neuer Paket- und CI-Nachweis bleibt erforderlich.

## 15. Dezember — Diagnose des VM-Abbruchs

Der signierte Stand `367f8f0c` bestand lokal 1.617 Tests. Die folgenden GitHub-Befunde
beziehen sich auf den früheren Stand `419bb9df`.
[GCR-2026-262](../../governance/change-requests/GCR-2026-262-v2.1-vm-phase-evidence.md)
macht im nächsten VM-Lauf Beginn und Dauer der einzelnen Ansible-Aufgaben
sichtbar. Alle fünf erwarteten Ablehnungen müssen an der vorgesehenen Stelle
eintreten. Der lokale synthetische Gegenversuch mit demselben Fehlercode an
der falschen Stelle wurde abgewiesen. Die reale Abnahme bleibt offen.

## 15. Dezember — PostgreSQL und VM-Abnahme

Auf `feat/axiom-v2.1` bleibt [PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
im Entwurf. Auf `419bb9df` scheiterte die
[Schema-4-Prüfung](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49498601651/job/152383132801)
nach einer abgewiesenen Bereinigung. Der separate
[GitHub-VM-Test](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49498601653/job/152383061801)
erreichte nach elf bestätigten Aktionen die Zeitgrenze. Beide Befunde blockieren G03-C1.

[GCR-2026-261](../../governance/change-requests/GCR-2026-261-v2.1-schema4-service-isolation.md)
trennt die zwölf Schema-4-Fälle vom allgemeinen PostgreSQL-Dienst.
Die zehn bestandenen PostgreSQL-Pakettests und die zwölf separaten
Quellbaumtests auf dem Mac gelten für `4ae67808` mit regulärer Wartung.
Die neue Dienstkonfiguration erfordert einen eigenen GitHub-Nachweis.

## 15. Dezember — Zeitgrenzen für Evidenz

[Die Korrektur der Zeitprüfung](../../governance/change-requests/GCR-2026-260-v2.1-evidence-freshness-boundaries.md)
betrifft neue Bewertungen im gemeinsamen Evidenzdienst. Ein Nachweis darf
genau so alt sein wie die Richtlinie erlaubt. Bereits ein Sekundenbruchteil
darüber führt zum Befund. Dasselbe gilt für einen Zeitpunkt in der Zukunft.
Die ganzzahlige Altersanzeige bleibt erhalten. Maßgeblich ist das Prüfergebnis.
Historische Entscheidungen, Freigaben und der Report-only-Modus bleiben erhalten.

Der signierte Vorgänger `ce868fd9` bestand den lokalen Pflichtlauf mit
1.614 Tests und die drei Betriebstests im frisch installierten, testsignierten
Mac-Paket. Die Prüfung lehnte eine manipulierte Kopie ab. Diese Ergebnisse
gelten für den Vorgänger. Die direkte GitHub-Qualifikation des Quellabrufs
und die unabhängige Bestätigung des Producers bleiben gesondert nachzuweisen.

## 15. Dezember — GitHub-Quellabruf und Messstand für `419bb9df`

Der signierte Stand `419bb9df` und der Testmerge `3edb8871` von
[PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
haben denselben Git-Baum. Die Messung vom 15. Dezember um 09:03 UTC ergibt
lokal 58 von 58 Kriterien, 29 von 29 Outcomes und 10 von 13 Pflichtgates.
Im Vollprofil sind 54 von 65 Kriterien, 25 von 32 Outcomes und 10 von 15
Pflichtgates belegt. Beide Profile bleiben ohne Abnahme. Die Messung trennt
übertragbare frühere Nachweise von den aktuellen Ausführungen. Sie enthält
keine Gesamtprozent- oder Terminprognose.

Das frische testsignierte Mac-Paket bestand drei Betriebstests. Die Prüfung
lehnte eine manipulierte Kopie ab. Vier native Linux-Profile, der Wechsel von
Schema 2 auf 4 mit neuer Workerarbeit und die Control-Center-Jobs bestanden.
Zum Messzeitpunkt liefen PostgreSQL, Ubuntu 3.13 und die separate Ubuntu-VM.
Die acht CodeQL-Befunde, die Veröffentlichung des aktuellen PR-Reviewnachweises
und die realen Ziel- und Freigabeentscheidungen blieben offen.

Der [GitHub-Nachweis](axiom-v2.1-real-target-qualification.md) unterscheidet
den tatsächlichen CI-Artefaktabruf vom lokalen Test mit aufgezeichneten
GitHub-Antworten. [GCR-2026-259](../../governance/change-requests/GCR-2026-259-v2.1-github-scm-source-qualification.md)
ergänzt im bestehenden Job den lesenden SCM-Test für den ausgecheckten Commit.
Seine direkte Ausführung auf GitHub ist gesondert nachzuweisen. Der Test
erteilt keine Schreib- oder Freigaberechte. GitLab bleibt offen, die echte
IdP-Entscheidung folgt später.

## 15. Dezember — Terminale Qualifikation und begrenzte PG-Testdiagnose

Der bewertete, signierte und gepushte Stand `c727a656` besitzt denselben Baum
wie der tatsächliche PR-Testmerge `ea4c7d1c`. Sämtliche aktuellen Runtime-,
VM- und Control-Center-Jobs sind abgeschlossen. Ubuntu besteht mit1029
Runtimefällen/82sichtbaren Skips sowie169API-Fällen; direkter119-Pfad und
separate Legacy-119-Variante erreichen tatsächlichen Bericht, Manualhistorie,
signierten frischen SQLite-Restore und vollständige Ergebnis-Closure.
Das VM-Aggregat einschließlich nativen Paketwechsels und alle vier nativen
Linux-Profile sowie das Control Center bestehen innerhalb ihrer jeweiligen
SYN-/Artefakt-/Umgebungsgrenzen.

PostgreSQL besteht alle14Capture-/Restore-/Fencing-Module sowie die getrennten
14Proof-/Migrationsfälle. Sein späterer12-Fälle-Fixture-/Historienlauf enthält
drei Errors: eine Bereinigung und zwei folgende Setups verweigern dieselbe
andere Backend-PID142136. Typ, Start und Eigentümer bleiben unbekannt.
Das Runtime-Aggregat verweigert korrekt `required_test_incomplete:postgres`.
Eine lokale einmalige Vierfallfolge besteht, reproduziert den Fehler aber
nicht. [GCR-2026-258](../../governance/change-requests/GCR-2026-258-v2.1-schema4-ci-observation.md)
beschreibt die begrenzte zusätzliche CI-Beobachtung bei unverändertem Guard,
OWNERportal, Prüfsoll, Vorlauf und Fehlerstatus; eine Ursachenbehebung oder
erneute erfolgreiche Hosted-Qualifikation wird daraus nicht abgeleitet.

Der tatsächliche Messsnapshot am15.Dezember07:25:06UTC bewertet für
`c727a656` lokal58/58technische Kriterien und29/29Outcomes, im Vollprofil
54pass/0fail/11unknown und25/32Outcomes. Die begrenzte O26-Backup-/Restore-
Vereinigung umfasst zwölf Zustandsfamilien und neun Negativgruppen;
aktuelle Restore-Originale ergänzen quellengebundene übertragbare Verträge.
Der spätere Fixturefehler bleibt ein fehlgeschlagenes Pflichtgate.
Lokal sind10/13Gates, im Vollprofil10/15Gates erfüllt; **beide Profile sind
weiterhin nicht bereit**. Alle2034vorherigen Ledgerzeilen und alten Snapshots
bleiben erhalten; acht Nachweise, zwei Wiederverifikationen und zwei neue
Snapshots ergänzen den Stand auf2046Zeilen. Keine neuen Produkttests für diese
Messung, Original-Skill-Validierung, neue Implementierungsdurchsatz- oder
Gesamtprozent-/Prognosebehauptung.

G03-C1/C2 bleiben wegen der PG-Errors und acht CodeQL/GAS-Befunden
(sieben high, einer medium) offen. Der aktuelle private PR-Entwurf ersetzt
keine öffentliche Body-/Receipt-Publikation; deren Hold bleibt bestehen.
Reale Owner-/Producer-/Consent-/Zielnachweise und menschliche Gesamtabnahme
bleiben erforderlich. GitLab bleibt auf Nutzerentscheidung offen, die echte
IdP-Entscheidung folgt später und die persönliche VM ist nicht verfügbar.
Die folgenden Abschnitte behalten ihre datierten ursprünglichen Quellen und
Ergebnisse; sie werden nicht zu aktuellen Erfolgen umbenannt.

## 15. Dezember — Aktuellen measured Parent je vollständiger Graphprüfung einmal laden

[GCR-2026-257](../../governance/change-requests/GCR-2026-257-v2.1-measured-current-parent-load.md)
führt innerhalb derselben vollständigen measured/consolidated-Graphprüfung den
bisher vorgeschalteten Metadaten-Parent und den anschließend vollständig
geprüften Parent zusammen. Der vollständige Validator lädt den Parent selbst;
kein früheres geprüftes Objekt oder Cache wird eingespeist. Vorbereitung,
Worker und finale echte Graphprüfung bleiben getrennt. Sämtliche Original-,
Artefakt-, Receipt-, Source-, Lease-, Cancel-, Admission- und Publishguards
sowie die90s-Grenze bleiben erhalten. Aktuelle Qualifikation und Review dieses
Inkrements sind gesondert nachzuweisen.

Die aktuelle07-PostgreSQL-Qualifikation scheitert mit21Tests/4234.936s/1Fehler
beim konsolidierten measured-v1 Intake, vor Snapshot/Restore. Die lokale
unveränderte Fixture-Präfixprobe besteht mit27.738s profiliertem Intake;
sie reproduziert den Linux-Fehler nicht und führt keinen Restore aus.
Ihr größerer gemessener Anteil liegt bei Parent-/Guardprüfungen, nicht beim
kleinen Pure-Core-Digest. Verschachtelte Profilzeiten werden nicht addiert;
Thread-/Server-CPU-Vollständigkeit und erreichte Gesamteinsparungen bleiben
unbelegt. Native Paketwechsel-/VM- und Security-Abnahme sowie die vollständige
Runtime bleiben offen. GitLab bleibt offen, IdP später und persönliche VM
vorerst nicht verfügbar.

## 15. Dezember — Fehlenden Zustand nach dem nativen Paketwechsel erhalten

[GCR-2026-256](../../governance/change-requests/GCR-2026-256-v2.1-package-update-state-diagnostics.md)
ergänzt die vorhandene Wegwerf-Qualifikation um einen begrenzten
Assertion-/Auftragszustand. Der aktuelle `07f60978`-Job `152110507053`
scheitert nach 90 erfolgreichen Inspektionsaufrufen. Die genaue anschließende
Assertion und der Workergrund fehlen im Originalartefakt; eine nicht
abgeschlossene neue B-Arbeit ist eine Hypothese. Der erwartete Health-Fehler
wurde bereits überwunden. Rollback und anschließende Recovery wurden nicht
erreicht. Der frühere `0373e611`-Erfolg ersetzt diese aktuelle Abnahme nicht.

Die Diagnose übernimmt ausschließlich bereits geladene Daten und feste
zulässige Codes. Keine Produktänderung, zusätzliche Runtime-/DB-Abfrage,
Timeoutverlängerung oder abgeschwächte Assertion. Aktuelle Pflichtvalidierung
und Review dieser Ergänzung bleiben gesondert nachzuweisen. Die vier aktuellen
nativen Linux-Installationsprofile bestehen; vollständige Runtime-/PG-/VM-
und Security-Abnahme bleibt offen. GitLab bleibt offen, IdP später und die
persönliche VM vorerst nicht verfügbar.

## 14. Dezember — Geprüften Parent innerhalb eines Joined-Records wiederverwenden

[GCR-2026-255](../../governance/change-requests/GCR-2026-255-v2.1-joined-parent-validation-reuse.md)
vermeidet eine erneute reine Parentvalidierung innerhalb desselben
`build_record`-Aufrufs. Die öffentliche Eingangsprüfung, sämtliche Ausgangs- und
Bindungsprüfungen sowie frische Runtime-/Authority-/Fence-Prüfungen bleiben.
Die bestehende119-Rollen-SYN-Probe erhält identische Ergebnisdigests und
unveränderte Eingaben. Ein gemessener Komponentenvergleich ersetzt keine
aktuelle Linux-, PG- oder Restorequalifikation.

Die ursprüngliche0373-Ubuntu-Vollsuite ist mit1011Tests/12389.980s/
1Failure/1Error/82Skips fehlgeschlagen; API wurde übersprungen und der finale
Aggregatcheck schlägt fehl. Direkter119-Rollen-Intake und separater
Legacy-Fresh-Restore-Timeout bleiben unterschiedliche offene Befunde.
GitLab bleibt offen, IdP später und persönliche VM vorerst nicht verfügbar.

## 14. Dezember — Fehlenden Kontext des nativen Intake-Timeouts erfassen

[GCR-2026-254](../../governance/change-requests/GCR-2026-254-v2.1-native-intake-test-diagnostics.md)
ergänzt ausschließlich die bestehende Testfixture und private Logdiagnose.
Bei unerwarteten Ergebnissen werden tatsächliche Auftragsart, Kennungen,
äußere Laufzeiten sowie verfügbare Ereignis-/Receiptmetadaten begrenzt erfasst.
Assertions,90s-Produktgrenze und alle Source-/Lease-/Integritätsprüfungen bleiben
unverändert. Fehlende innere Checkpoints oder nicht lesbare Metadaten bleiben
unbekannt. Die64KiB-Tracebackgrenze bleibt; ein kleiner strukturierter Kontext
kann im ohnehin vollständig gehashten Stream auch vor spätem Cleanup liegen.

Der ursprüngliche0373-PG-Lauf bleibt mit15Tests/4151.893s/1Fehler fehlgeschlagen.
Die einzelne unveränderte Methode besteht lokal aufMac/PG17 in375.233s; damit
ist der Linux-Timeout nicht reproduziert oder behoben. Weder diese Diagnostik
noch lokale Gegenproben qualifizieren neue Linux-Artefakte oder das Gesamtgoal.
GitLab bleibt ausdrücklich offen, IdP später und persönlicheVMunverfügbar.

## 14. Dezember — Späte PostgreSQL-CLI-Fehler begrenzen

[GCR-2026-253](../../governance/change-requests/GCR-2026-253-v2.1-postgresql-cli-failure-boundary.md)
schließt einen im Gesamt-Review von `0373e611` tatsächlich reproduzierten
Fehlerpfad: Nach erfolgreicher synthetischer Lease-Zulassung konnten spätere
PostgreSQL-Verbindungs-/SQL-Fehler ungefilterte Tracebacks ausgeben. Die erste
Verbindung war bereits korrekt begrenzt. Die CLI behandelt nun auch die
Fehlerhierarchie des bereits geladenen optionalen Treibers; die erste
Bootstrap-SQL-Abfrage schließt ihre Verbindung auch im Fehlerfall. SQLite
importiert dafür keinen PostgreSQL-Treiber. Alle Admission-/Schema-/Authority-
Guards bleiben wirksam. Drei gezielte Tests bestehen mit sechs PG-Fehlerfällen,
SQLite-ohne-Treiber und weiterhin sichtbarem unerwartetem Programmierfehler.

Der frühere Messstand bleibt datiert erhalten; `AX21-O28-C2` benötigt in beiden
Profilen erneute aktuelle Abnahme. Pflichtvalidierung, unabhängiger Review und
Installations-/Quellbindung dieses Inkrements bleiben erforderlich. Der echte
Demo-Runner und der signierte Paketwechsel am vorherigen0373-Stand sind separat
belegt; dessen noch laufende CI-Aufträge werden dadurch nicht neu gestartet.
GitLab bleibt auf Nutzerentscheidung offen, die IdP-Entscheidung folgt später.

## 14. Dezember — Zwei Schema4-Paketwechsel-Gegenproben korrigiert

[GCR-2026-252](../../governance/change-requests/GCR-2026-252-v2.1-schema4-update-test-target.md)
setzt ausschließlich in zwei bestehenden Testaufrufen das explizite Schema4-Ziel.
Der echte6a-Referenzlauf bleibt mit1.003Tests, zwei Fehlern und82Skips fehlgeschlagen;
seine folgende API-Stufe wurde nicht ausgeführt. Beide Gegenproben bestehen jetzt
mit einem gemeinsamen tatsächlich installierten signierten A2/B4-Fixture
(2Tests/13.880s/0Skip). Controller-, Authority-, Fence- und Integritätsguards,
API-Default3 und sämtliche Assertions bleiben unverändert. Die aktuelle
Pflichtvalidierung und der passende Quellen-/Nachweisverbund bleiben erforderlich.

Die endliche Zuordnungsprüfung an `aaf1a080` verbindet inzwischen alle210
Gegenstände (22/135/37/16),0partiell, weiterhin210`accepted=false`; der private
aktuelle Goal-Checkpoint führt den additiven Original-/Reviewnachweis. Das ist
technische Nachweiszuordnung, keine Gesamtfertigstellungsquote. Die drei echten
6a-Control-Center-Jobs und die Hosted-Wegwerf-VM sind erfolgreich. Aktuelle
Runtime-/PG-/Security-/Gesamtliefer- und reale Authority-/Ziel-/Humanbedingungen
bleiben getrennt; GitLab-Zielwahl offen, echte IdP-Wahl später, persönlicheVM
vorerst nicht verfügbar. Frühere Abschnitte behalten ihren datierten Scope.

Stand: 15. Dezember 2026. Kennung: `AXIOM-V2.1-FUNCTIONAL-PARITY-001`.
Status: **aktiv; Gesamtziel und Betriebsabnahme offen**. Die Präzisierung vom 4. Dezember verlangt fachliche Gleichwertigkeit und gemeinsame anbieterneutrale Dienste mit tatsächlich angeschlossenen Adaptern. Vorhandene kontrollierte Operator- und Authoringwege sind zulässig; aus historischen CLI-Namen folgt keine neue Runtimekopie.

## Qualifikationsdiagnostik und einzelne CodeQL-Befunde

[GCR-2026-251](../../governance/change-requests/GCR-2026-251-v2.1-qualification-diagnostics-and-test-transport.md)
ergänzt den unverändert strikten PostgreSQL-Fixtureguard um einen begrenzten
Backendnachweis. Ein Client-Close erlaubt weiterhin keine Arbeit, solange ein
anderer Backenddatensatz sichtbar ist.16 Reader-/Diagnostik-/Guardfälle,
fünf gezielte Historienfälle und eine tatsächliche auslaufende eigene Abfrage
wurden auf einem neuen lokalen PostgreSQL17.12-Cluster geprüft. Die ursprüngliche
Hosted-Ursache bleibt unbekannt; erfolgreiche lokale Fälle schließen die
fehlgeschlagene ganze PG-Familie nicht rückwirkend.

Der echte PR450-CodeQL-Check meldet14 neue Annotationen trotz erfolgreicher
Analyse. Die [Einzeltriage](../security/axiom-v2.1-codeql-triage-2026-12-14.md)
führt sieben explizite TLS-Testgrenzen, einen korrigierten synthetischen
Redirect und sechs begründete technische Dispositionen für synthetische
Datei-/Logwerte.36 gezielte TLS-/API-Fälle bestehen. Die Annotationen werden
nicht pauschal als Produktlücken oder erledigt eingestuft; neuer Scan,
aktuelle Pflichtvalidierung und tatsächliche Rollenreviews bleiben getrennt.
Normative Quellen, reale Freigaben, Trust und report-only bleiben erhalten.

## G02-Gegenprobe: gültiger Bericht ohne offene Gaps

[GCR-2026-250](../../governance/change-requests/GCR-2026-250-v2.1-empty-gap-report.md)
behebt einen tatsächlichen EP-051-Fehler: Bei null erkannten Gaps griff der
Generator auf die nicht vorhandene erste Zeile zu. Die vorhandenen sieben
CSV-Spalten sind jetzt unabhängig von der Anzahl der Ergebnisse definiert.
Der leere Bericht enthält den Header und Nullzähler; vorherige Findings bleiben
nicht als aktuelles Markdown stehen. Zwei eng begrenzte synthetische
Regressionen beschreiben den leeren Übergang und die vorhandene Draft-Warnung.
Reale Dokumentstatus und Quellenfreigaben ändern sich dadurch nicht.

Der getrennte G02-Abgleich bindet die210 ursprünglichen Gegenstände an
tatsächliche, jeweils quellen- und umfangsgebundene Ausführungen. Die
versionierte Definitionsmatrix bleibt ausdrücklich candidate/unaccepted;
Definitionen und erfolgreiche Teilprüfungen schließen weder G02 noch das
gesamte V2.1-Goal automatisch. Messbaseline, IDs, Gewichte und bisherige
Messstichtage bleiben erhalten. Aktuelle Pflichtvalidierung und Reviews gehören
zum jeweiligen Quellstand und sind gesondert nachzuweisen.

[GCR-2026-265](../../governance/change-requests/GCR-2026-265-v2.1-functional-routing.md)
ordnet `EP-099` der Prüfung von Dokumententscheidungen und der redigierten
Viewer-Projektion zu. `CI-031` verweist auf den Anforderungsprozess und die
Quellenaufnahme. Beide Zuordnungen bleiben partiell. Die übrigen 208,
die historischen Ausführungsnachweise und die Abnahme bleiben unverändert.

[GCR-2026-267](../../governance/change-requests/GCR-2026-267-v2.1-installed-document-review.md)
ergänzt für `EP-099` die [Dokumentprojektion im signierten Paket](../guides/axiom-v2-runtime-platforms.md#installed-document-review).
Der Befehl prüft die Release-ID, alle Paketdateien und den Quellenbestand.
Die Ausgabe erfolgt ohne Git-Index. Die ursprüngliche Veröffentlichung im
Checkout bleibt getrennt. Die neue Dateibindung bleibt bis zur fachlichen
Abnahme offen.

## Quellenfall über API und frische Wiederherstellung

[GCR-2026-249](../../governance/change-requests/GCR-2026-249-v2.1-source-bridge-operating-qualification.md)
ergänzt den tatsächlich signierten synthetischen Quellen-/Owner-/Policyweg um
reguläre authentifizierte ASGI-Lesepfade und getrennte CLI-Worker. Derselbe Input
liefert nach der kontrollierten Policyänderung ein sichtbares report-only Finding;
Original, Version, Fall, Manifestkinder und historische Ergebnisse bleiben nach
einem signierten frischen SQLite-Restore lesbar. Die getrennte PostgreSQL-
Komposition benötigt ihren eigenen tatsächlichen Hosted-Nachweis ohne Skips.

Gezielte lokale Betreiberprofilprüfungen verbinden echte HTTPS-/Capabilities-
und Workerwirkungen mit einer ausdrücklich64-Byte-Objektgrenze und gestörten
Abhängigkeiten. Dabei wurde ein echter CLI-Fehler behoben: Eine beschädigte
SQLite-Datei führt jetzt zum begrenzten vorhandenen Fehlercode und Exit2;
private Pfade und rohe Datenbanktracebacks werden nicht ausgegeben. Liveness,
Konfigurationsprüfung und tatsächliche Abhängigkeitsgesundheit bleiben getrennt.
Installierte aktuelle Pakete sowie weitere erforderliche Grenzen brauchen ihre
jeweiligen Ausführungsbelege. Messstichtag und Zähler bleiben erhalten; diese
gezielten Wirkungen schließen nicht automatisch O15/O20/O26/O28 vollständig.

GitLab bleibt laut Nutzer ausdrücklich als Zielentscheidung offen; die echte
IdP-Entscheidung erfolgt später. Die persönliche VM bleibt vorerst nicht
verfügbar. Unabhängige lokale und Hosted-Arbeit wird fortgesetzt.

## Reale CI-Gegenproben und konkrete Zielbindung

[GCR-2026-248](../../governance/change-requests/GCR-2026-248-v2.1-real-ci-refusal-qualification.md)
ergänzt den bestehenden echten GitHub-Artefaktweg um gezielte read-only
Gegenproben. Ihre tatsächliche Ausführung braucht einen eigenen erfolgreichen
Hosted-Job; lokale Harnessprüfungen ersetzen ihn nicht. Die
[reale Zielvorlage](axiom-v2.1-real-target-qualification.md) verbindet bekannte
GitHub-/Consumeridentitäten und EV-CI-012 mit O30/O31/O32/G06-C2. Benötigte
GitLab- und sonstige Zielprofile werden nicht still entfernt oder automatisch
hinzugenommen. Die vollständige reale Zielmatrix bleibt offen; die IdP-Wahl
bleibt wie vereinbart später. Messbaseline und bisherige Zähler bleiben erhalten.

## Begrenzte PR-Prüfungen und gebundene Releasequalifikation

[GCR-2026-247](../../governance/change-requests/GCR-2026-247-v2.1-bounded-ci-qualification.md)
und der [CI-Leitfaden](../guides/axiom-ci-test-tiers.md) setzen einen vollständigen
PR-Referenzlauf, drei echte Smokes und weiterhin vier native Installationen um.
Kumulative kritische Änderungen behalten die erforderlichen PostgreSQL-,
Migrations-, Recovery- und Paketwechselprüfungen. Der vollständige manuelle/
nächtliche Lauf behält alle vier vollständigen Runtime/API-Kombinationen.
Die RC-Verbindung prüft Signatur und unveränderte Paketbytes bis zu Installation
und Update; technische Qualifikation erteilt keine Releasefreigabe. Lokal geprüfte
synthetische Komponenten ersetzen keine tatsächliche Vierhost-/VM-Ausführung.
Defaultbranch-Aktivierung, reale öffentliche Roots/RCs und Branchschutzprüfung
bleiben offen. Zeit- oder Tokeneinsparungen sind noch nicht belastbar gemessen.

## Strukturierter Quellenimport im formalen Ownerweg

[GCR-2026-246](../../governance/change-requests/GCR-2026-246-v2.1-formal-structural-source-import.md)
schließt den vorhandenen nativen Strukturparser ausdrücklich an den formalen
Importoperator an. `--source-adapter documents-v2` erhält angehängte Klauseln und
bindet die native Parserprojektion samt sichtbaren Warnungen an Fall und
Ownerfreigabe. Alte Fälle und der V1-Standard bleiben unverändert. Gezielte
synthetische CLI-/Signatur-/OPA-/Workerprüfungen verbinden Originalaufnahme,
gesonderten genehmigten Testregistereintrag, effektive Revision, Policyänderung
und lesbares natives Ergebnis. Das schließt weder reale Quellenfreigaben noch
die vollständige Bedien-, Betriebs- oder V2.1-Abnahme ab; Messzähler behalten
ihren ursprünglichen Stichtag.

## Native4: gemeinsame Assurance- und Historienwirkung

[GCR-2026-241](../../governance/change-requests/GCR-2026-241-v2.1-native-joined-assurance-history.md)
und der [Betriebsleitfaden](../guides/native-assurance-proofs.md) beschreiben den
versionierten Anschluss der Standalone-, Measured- und Consolidated-Familien.
Gemeinsame Runtime-Dienste verbinden tatsächlich aufgenommene Originale,
Legacy-/Producer-Proofs und authentifizierte Historien-Cutoffs mit Jobs,
API-/CLI-Adaptern, Reportvorbereitung, kontrollierter Publikation und separater
nativer Ergebnisaufnahme. Der Control Center erhält begrenzte typisierte
Selektoren und vollständige Historienzeilen; technische Ergebnisse, Trust,
unveränderte Raw-V1-Replayentscheidungen, berechtigte Erstreservierung und eigene
Publikationshistorie bleiben getrennt. Das Lesen erneuert keine historische
Policyberechtigung oder menschliche Freigabe.

Neue Zustände verwenden ausdrücklich Schema4. Bestehende Schema2-/Schema3-
Zustände und signierte Snapshots behalten ihre ursprüngliche Interpretation;
der kontrollierte Übergang nach4 verlangt Preview, gebundene Migration,
signierten Checkpoint, frischen Restore, Admission und neue Vorbereitung.
Startup migriert oder repariert nicht automatisch. Der echte alte3-Controller
behält seinen ursprünglichen2-nach3-Nachweis; ein neuer4-Controller verweigert
ein Ziel3 vor Zustandsänderungen. Die zusätzlichen endlichen Coverage-
Definitionen sind keine Ausführungs- oder Abnahmebelege.

Quellengebundene lokale SQLite-/PostgreSQL- und Browserprüfungen liefern
begrenzte Nachweise dieser Verbindung. Ein vollständiger105-/119-Inputbestand
mit unterstützten attestierten Beiträgen ist keine gesamte CI-, Producer- oder
Stagingabnahme. Opaque Legacykontexte, aktive Legacywriter ohne echten
Bridge-/Cutoverpfad sowie fehlende tatsächliche Provider-/Ziel-/Issuerautorität
bleiben ausdrücklich relevant. Aktuelle installierte Mac-/Linux-Pakete müssen
am selben finalen signierten Archiv und der Managed4-Paketwechsel gesondert
qualifiziert werden. Synthetische Provider-, Root-, TLS- und IdP-Fixtures,
Report-only-Ergebnisse und erfolgreiche Teilprüfungen ersetzen weder reale
Ziel- und Humanfreigaben noch das vollständige O16/O17-/V2.1-Goal. Die älteren
Mess- und Ausführungsstände behalten jeweils ihren ursprünglichen Quellstand.

## Readinessprojektionen und lokales Betreiberprofil

[GCR-2026-244](../../governance/change-requests/GCR-2026-244-v2.1-readiness-projection-integrity.md)
erhält bei der strukturellen Verbraucherprüfung jede ursprüngliche Indexzeile und
verweigert mehrdeutige Pfade sowie durch doppelte IDs verdeckte Fremdquellen.
Dies umfasst Latest-, historische und typbezogene Ergebniscontainer sowie
die kanonische Telemetriepfadprüfung; optionale Domänen bleiben optional.
Baselinepins benötigen einen tatsächlich lokal verifizierten Tag und dessen
bytegleiche passende L1-Metadata; ein Namenspräfix oder ein vorhandener
Paketordner begründet diese Aussage nicht. Die vorhandene Signaturprüfung und
ihre tatsächliche Assuranceart bleiben maßgeblich. Portfolioanzeigen behandeln
zukünftige/ungültige Zeitwerte und unbekannte Modi ausdrücklich.

Das [lokale Betreiberprofil](../guides/axiom-v2.1-local-operating-profile.md)
ordnet bestehende Grenzen sowie Konfigurationsprüfung, Liveness, deklarierte
Capabilities und tatsächliche gespeicherte Arbeit zu. Die strukturelle
Multi-Consumer-Prüfung, der heuristische Onboardingscanner und separate reale
Ziel-/Freigabeprüfungen behalten ihren Umfang. Diese Korrekturen und die
Bestandsdokumentation ersetzen weder die gesamte O28-Qualifikation noch das
vollständige V2.1-Goal. Frühere Messstichtage bleiben erhalten; neu entdeckte
Readinessbefunde benötigen eine eigene aktuelle Kriterienbewertung.

## Kontextbindung der Readiness-Entscheidung

[GCR-2026-243](../../governance/change-requests/GCR-2026-243-v2.1-readiness-revision-context.md)
korrigiert EP-027: Fehlende oder leere Commit-IDs können keine Übereinstimmung
zwischen DevSecOps und typed evidence begründen. Ein vorhandenes Architektur-PASS
muss denselben expliziten Commit bezeichnen. Die reine Indexprüfung bestätigt
keine unabhängige Provenienz. Historische kurze Commit-IDs und die bestehende
optionale Architekturregel bleiben zulässig; report-only und die gesonderte
menschliche Entscheidung bleiben erhalten. Die vollständige Betriebsgrenzenmatrix
und das Gesamtgoal bleiben offen.

## Aktuelle Qualifikationsgrenzen am 13. Dezember

Der Stand `a6620352` hat inzwischen 14 erfolgreiche gehostete Workflows;
Runtime-Lauf [49157003391](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49157003391)
ist bei dieser Beobachtung noch offen. Der
[VM-Lauf 49157003347](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49157003347)
hat alle drei Jobs bestanden. Das ist kein vollständiger Runtime- oder Goalnachweis.

Der vorherige Mac-/Python-3.13-Job `151181866120` scheiterte bei `cc76ea8f`
an einem zu engen Testassert: Eine echte konkurrierende STARTED-Publikation
kann auch den FINISHED-Preflight ungültig machen. Die Testkorrektur erhält die
Produktionssperren und Fristen. Eine neue deterministische Gegenprobe verlangt
den exakten Fehler, einen erhaltenen STARTED-Beleg, keinen FINISHED-Beleg und
keinen akzeptierten Historieneintrag des verweigerten Jobs. Erst danach darf
der zweite echte Worker fortfahren; insgesamt bleiben genau ein fachlicher
Datensatz und ein Historieneintrag einschließlich Duplicate-Redelivery erhalten.
Die drei gezielten Parallelitätsfälle bestanden lokal in 105,874 Sekunden und
auf der Linux-VM in 968,367 Sekunden, jeweils ohne Skips. Providerdaten sind
synthetisch. Der unveränderte alte Assert scheiterte zuvor in der gezielten
Gegenprobe. Neue gehostete Qualifikation des korrigierten Tests bleibt offen;
diese Einzelprüfungen ersetzen keinen vollständigen Runtime-Lauf.

Die folgenden Abschnitte behalten die Nachweisstände ihrer jeweiligen Inkremente.

Integrationsbranch bleibt `feat/axiom-v2.1`; der Integrations-PR
[#450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
ist noch keine Freigabe. Für `4702b34e` bestanden der
[Paketwechsel und beide weiteren VM-Jobs](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49134754483),
die [Katalogpublikation](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49134754502)
und der [gesonderte Doc-as-Code-Pilot](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49134754551).
Die Word-/PDF-Artefakte beider Publikationen wurden getrennt ausgelesen und
gerendert. Ihre Quellenmetadaten erteilen keine neue normative oder menschliche Freigabe.

Der Runtime-Gesamtnachweis bleibt offen: Ein PostgreSQL-Abbruchtest erreichte
seine beobachtete Aufrufgrenze nicht; ein weiterer Ubuntu-Lauf scheiterte in elf
Fällen an einem fehlenden `opa` im Suchpfad formaler Unterprozesse. Dieses
Inkrement verwendet einen lokalen Beobachter am unveränderten Originalaufruf
und stellt ausschließlich das bereits prüfsummenverifizierte OPA im Suchpfad
bereit. Runtime-Python, echte Worker-/Leaseprüfungen und Produktfristen bleiben
erhalten. Die PostgreSQL-Wiederholung und neue vollständige Hosted-Läufe bleiben
bis zu ihren tatsächlichen Ergebnissen offen.

Eine tatsächliche Git-Gegenprobe hat außerdem die Modusprüfung der Quellbindung
korrigiert: Maßgeblich ist das Ausführungsbit des Dateieigentümers. Andere
Ausführungsbits dürfen einen Git-Moduswechsel unter restriktiver Umask nicht
verdecken. Die Regression prüft beide Klassifikationen direkt gegen Git.

Die Authoring-Prüfung umfasst die historischen zwölf und sechzehn Folien,
das achtseitige Whitepaper sowie aktuelle Governance- und Doc-as-Code-Ausgaben.
Eine unbekannte späte Folienreferenz konnte das vorherige Whitepaper vor dem
Fehlerausgang ersetzen. Die Korrektur löst alle Referenzen vor dem Schreiben auf;
gezielte Prüfungen erhalten alle drei vorhandenen Ausgaben. Die vollständige
O29-Ausgabematrix enthält weitere Workbook-, CSV-, Portfolio-, Report- und
Demoableitungen; diese Teilnachweise schließen O29 oder das Gesamtgoal nicht.

Eine weitere tatsächliche Fehlerprüfung beider Doc-as-Code-Manifeste hat vier
Publikationsgrenzen verletzt: Dateisymlinks konnten das Buildverzeichnis
verlassen, ungültige oder unverändert alte PDFs konnten als neue Ausgabe gelten,
und späte Quellenänderungen konnten falsche Herkunftshashes erhalten. Der
Builder erstellt jetzt frische Zwischenprodukte, prüft PDF-Seiten und Text mit
dem bereits für Source Intake gepinnten Parser und veröffentlicht über gehaltene
Verzeichnisdeskriptoren. Herkunftshashes binden die konsumierten Bytes; beobachtete
Eingabeänderungen und ausgetauschte Ausgabeverzeichnisse verweigern die Ausgabe.
21 gezielte Prüfungen bestanden ohne Skips, darunter tatsächliche CLI-Prozesse
für beide Manifeste mit ausdrücklich synthetischen Renderer- und Fehlerfixtures.
Das ist kein aktueller echter Pandoc-/Layoutnachweis; die neue vollständige
HTML-/Word-/PDF-Erstellung und deren Readback bleiben gesondert zu qualifizieren.
Historische echte Publikationen behalten ihren ursprünglichen Quellstand.
Die 21 Publikationsprüfungen bestanden zusätzlich auf der Linux-VM ohne Skips.
Alle 24 geschützten Pilot-Fingerprints bleiben erhalten; die neue Parserabhängigkeit
und ihre Prozessprüfungen liegen ausschließlich in der Doc-as-Code-Komponente.

Der tatsächlich ausgeführte Automation-Report scheiterte zuvor am nicht mehr
vorhandenen Verzeichnis `controls/`. Er verwendet jetzt das kanonische
`model/controls/` und weist alle 46 Controls aus: fünf mit aufgezeichneter
Automationklassifikation und 41 ausdrücklich unbekannt. Die 43 Policy-/Directive-
Anforderungen bleiben eine getrennte Population. Fehlende Klassifikation wird
nicht aus OPA-Regeln oder Gatekandidaten hergeleitet und autorisiert kein Blocking.
Sieben gezielte CLI-Prüfungen belegen diese Ableitung und die Verweigerung leerer,
unvollständiger oder ungültiger Eingaben unter Erhalt des vorherigen Berichts. EP-025 erhält eine
versionierte Quellbindung mit unverändert offener fachlicher Gesamtqualifikation.

Der kriteriumsbezogene Messstand vom 14. Dezember, 01:06:39 Europe/Berlin,
bewertet `1a228fa1`: lokal 23/29, vollständig 21/32 Ergebnisverträge;
Gesamtquote und Prognosen sind nicht bestimmt. Nach diesem Stichtag wurde der
Readiness-Kontextfehler von GCR-243 tatsächlich reproduziert. Der gespeicherte
Messstand wird dadurch nicht rückwirkend umgeschrieben; der Befund und die
Nachfolgekorrektur benötigen ihren eigenen aktuellen Anwendbarkeitsnachweis.
Neuere Quellen und private Integrationskandidaten erhalten keinen automatischen
Credit. Der ursprünglich fehlende Measurement-Skill ist in dieser
Entwicklungsumgebung inzwischen verfügbar; seine nachträgliche strukturelle
Snapshotprüfung authentifiziert keine fachliche Evidenz. Vorgehen und Grenzen
stehen in der [Messanleitung](../agents/axiom-v2.1-measurement.md).

## Versionierter struktureller Quellenimport

[GCR-2026-240](../../governance/change-requests/GCR-2026-240-v2.1-versioned-source-block-import.md)
verbindet den neuen strukturellen Markdown-/Text-/DOCX-Parser mit den bestehenden
Import-, Original-, Vergleichs- und Reviewdiensten. Neue Aufträge erhalten ihren
Parser bei der Vorbereitung; historische und bereits wartende v1-Aufträge behalten
ihre Interpretation. Die unabhängigen Gegenproben zu Codeblöcken und tatsächlichen
OPC-Beziehungen sind gezielt geschlossen. Alle Originale bleiben Kandidaten;
fehlende ursprüngliche GRQ43/46-Inhalte werden nicht erfunden.

63 gezielte Anschluss-/API-/CLI-Prüfungen bestehen ohne Skips, einschließlich
signierter terminaler Wiederherstellung und gesperrtem Queue-Restore mit expliziter
Fortsetzung. Ein unveränderter alter Reader verweigert das neue signierte
Leseprofil vor Anlage eines Zielverzeichnisses. Die
[Importanleitung](../guides/versioned-source-import.md) nennt die Format-,
Altversions- und Ableitungsgrenzen. Vollständige aktuelle Pflichtvalidierung,
revisiongebundene Reviews und die übrige V2.1-Abnahme bleiben gesonderte Schritte.

## Eingabeprüfung des kombinierten Legacyberichts

[GCR-2026-242](../../governance/change-requests/GCR-2026-242-v2.1-combined-report-input-admission.md)
korrigiert den kombinierten Bericht `EP-034`: Leere oder widersprüchliche
Domänenberichte und unterschiedliche Repository-/Commit-/Releasekontexte dürfen
keinen gemeinsamen Pass erzeugen. Ungültige Eingaben werden vor dem Schreiben
zurückgewiesen; gültige Findings bleiben report-only. Die Zusammenfassung beschreibt
die gelieferten Policyresultate und erteilt keine Evidenz-, Quellen- oder
Produktionsfreigabe. Der native konsolidierte Bewertungsweg ist separat.

## Native Lineage und Assurance-Proofs

[GCR-2026-239](../../governance/change-requests/GCR-2026-239-v2.1-recorded-lineage-and-assurance-proofs.md)
verbindet effektive Quellen-/Anforderungsgenerationen mit gespeicherten nativen
Bewertungen, Berichten und Ergebnishistorie. Identische Policybytes nach einer
Korrektur behalten einen getrennten Generationsnachweis. Native Proof-Jobs
verwahren serverseitig gebundene Subjekte, Signaturprüfung und erste physische
Replay-Slots über dieselben gefenceten SQL-/Jobdienste. Schema3 und der explizite
kontrollierte Alt2-Nachfolger erhalten historische Zustände und Betriebsgates.
Signierte Snapshot-Kontexte verlangen zusätzlich die neue Lineage-Closure.

Die verbleibende vollständige Accepted-History-/Producer-Qualifikation und die
Proof-Referenzanschlüsse in allen Bewertungsfamilien bleiben offen. Komponenten-
und Integrationsprüfungen sind keine reale Quellenentscheidung, Produktions-
oder menschliche Abnahme. CI-036 wird mit unverändertem Pending-Status und dem
expliziten Schemawechsel im Paketwechsel-Harness versioniert; das vollständige
120-Minuten-Zeitfenster und alle bestehenden Betriebsprüfungen bleiben erhalten.

## Ergebnis-Historie und aktuelle Nachweisgrenzen

[GCR-2026-238](../../governance/change-requests/GCR-2026-238-v2.1-ci-qualification-boundaries.md)
erhält zwei tatsächliche CI-Grenzen des Stands `96927fb0`: Der
Ubuntu/Python-3.12-Lauf hat einen zu engen Parallelitätsassert; die sichere
Bestandsänderungs-Verweigerung kann beim Start- oder Record-Schritt auftreten.
Die neue Gegenprobe steuert zwei echte Worker bis zum Record-Preflight und
prüft unverändert genau einen Datensatz, fehlende FINISHED-/History-Zulassung
des verweigerten Jobs und explizite Duplicate-Redelivery. Die bestehende
Produktionslogik bleibt erhalten. Der separate Disposable-VM-Lauf wird nach
60 Minuten während fortschreitender Prüfung abgebrochen. Sein Zeitfenster
wird auf 120 Minuten gesetzt; alle Installations-, Rückfall-, Restore- und
Consumerprüfungen bleiben erhalten. Fehlgeschlagene Läufe bleiben historische
Fehler; gezielte Gegenproben und die Budgetanpassung ergeben keinen bestandenen
aktuellen Gesamtlauf. Neue gehostete Qualifikation bleibt erforderlich.

[GCR-2026-237](../../governance/change-requests/GCR-2026-237-v2.1-native-assessment-publication.md)
verbindet die native Working-Model-Bewertung mit der bestehenden Publication-
Sperre und Journalprüfung. Vorbereitung und tatsächliche Ausführung verweigern
aktive oder unterbrochene Veröffentlichungen und Zustandswechsel; reine Leser
erzeugen keinen Authoringzustand. Releaseprofile behalten ihre Manifestprüfung.
22 gezielte Prüfungen ohne Skips belegen diese Verbindung und die bestehenden
Bewertungen. Konkrete normative Owner-/Ableitungsfreigaben, weitere fachliche
Ableitungen, vollständiges O08 und das Gesamtgoal bleiben offen.

[GCR-2026-236](../../governance/change-requests/GCR-2026-236-v2.1-api-test-token-lifetime.md)
erhält den fehlgeschlagenen tatsächlichen VM-Lauf: zehn von elf Fällen
bestehen, ein API-Fall verwendet nach langen Report-/Workerabläufen ein
abgelaufenes 600-Sekunden-Testtoken. Der Test authentifiziert künftig jede
HTTP-Anfrage frisch und prüft abgelaufene Tokens separat auf 401. Aktuelle
Rollen-, Repository- und Lesergrenzen bleiben echte Gegenproben; Produktions-
authentifizierung und Tokenlaufzeiten bleiben unverändert. Ein gezielter neuer
Nachweis ersetzt weder den alten Fehler noch eine vollständige VM-Suite.

[GCR-2026-235](../../governance/change-requests/GCR-2026-235-v2.1-measured-history-control-center.md)
schließt die Auswahl und typisierte Anzeige gemessener und konsolidierter
Kandidaten im vorhandenen Control Center an. Alle aufgezeichneten 16 technischen
und 16 Assurancezeilen je Ergebnis bleiben sichtbar; aktuelle Leserrechte,
Sitzungsgrenzen, alte Profilgrenzen und historische Semantik bleiben erhalten.
59 Frontendfälle, Typprüfung, Build und tatsächliche Backend-/Client-
Interoperabilität mit beiden synthetischen Testfamilien bestehen. Das ersetzt
keine visuelle, Producer-, Quellen- oder menschliche Gesamtfreigabe.

[GCR-2026-234](../../governance/change-requests/GCR-2026-234-v2.1-measured-result-history.md)
verbindet vorhandene gemessene und konsolidierte L1-Exporte mit denselben
dauerhaften Intake-, Attempt-, Konflikt-, Historien- und Leserouten. Das neue
ausdrückliche Kandidatenprofil erhält alle 16 technischen und 16 Assurancezeilen
mit ihrer aufgezeichneten Semantik. Aktuelle Leser brauchen weiterhin aktuelle
Repositoryberechtigung; historische Bewertung wird nicht unter heutigen Modellen
oder den späteren Grants des ursprünglichen Actors neu interpretiert. SQLite,
PostgreSQL, API und signierte Wiederherstellung benötigen eigene quellgebundene
Ausführungsnachweise. Das ist der Anschluss für AX21-O14, keine pauschale
Kriteriumsabnahme. Unabhängige Producer-, Replay- und Attestationsnachweise sowie
das Gesamtgoal bleiben offen.

Der damalige gelieferte Quellstand `9e1123c8` bestand alle 15
gehosteten Workflows. Runtime-Lauf `49070505736` hat zehn erfolgreiche Jobs,
VM-Lauf `49070505723` drei. Diese Beobachtung ergänzt den vorher nur auf vier
Linuxprofile begrenzten Nachweis; sie qualifiziert keine danach geänderten
Fachquellen. Inventarzuordnung und Testzahlen sind weiterhin kein gemessener
Fertigstellungsgrad. Aktuelle Messstände müssen die stabilen Outcome-/Kriteriums-
IDs der Messbaseline, ihre Pflichtgates und die konkrete Quellanwendbarkeit
auswerten. Zum damaligen Erfassungszeitpunkt war der ursprüngliche
Measurement-Skill noch nicht verfügbar; den aktuellen Methodenstand beschreibt
der Abschnitt zu den heutigen Qualifikationsgrenzen oben.

## Report-only-Entscheidung vom 13. Dezember

[GCR-2026-233](../../governance/change-requests/GCR-2026-233-v2.1-oci-container-identities.md)
ergänzt die zentrale und native Evidenzprüfung für aktuelle Docker-OCI-IDs und
gzip-Layer. Der echte Main-Replay prüft alle fünf Images und 47 Layer;
SBOM und Scan bleiben bei `integrity_verified`, ohne erfundene Replay- oder
Attestationsfreigabe. Die Anbindung an den nativen 105-Original-Pfad ist ebenfalls
gezielt geprüft. Live-Intake, weitere Qualifikation und Gesamtgoal bleiben offen.
Alle 47 gezielten Tests bestehen auch auf der Linux-VM ohne Skips. Der breite
native Lauf endet mit sieben Importfehlern des privaten Teststarters und 50
expliziten Umgebungsskips; die sieben Module bestehen anschließend alle 123
Tests mit korrigiertem Suchpfad. Das ist keine vollständige native Abnahme.
Der PostgreSQL-Vorgängerlauf `49049648561` hat einen gesicherten Fehler am
Abbruch-Beobachtungspunkt; der VM-Lauf `49049649039` endet als `cancelled`.
Diese offenen Nachweise werden durch den OCI-Replay nicht ersetzt.

Der Maintainer hat für `ha-CPsWMS` den Wechsel zu report-only beauftragt.
[GCR-2026-232](../../governance/change-requests/GCR-2026-232-ha-cpswms-report-only.md)
bindet Consumer-PR #31 und den zentralen Registerabgleich. Der abgelaufene
Blocking-Risikoeintrag bleibt unverändert archiviert; alte fehlgeschlagene Läufe
bleiben Nachweise. Quellenfreigaben, Blocking-Abnahme und Gesamtgoal bleiben offen.

## Aktueller Quellkandidat und offene Abnahme

[GCR-2026-231](../../governance/change-requests/GCR-2026-231-v2.1-truthful-unit-execution.md)
behebt das als `pass` ausgewiesene Überspringen von Unittests im erweiterten
Ergebnisgenerator. Ergebnisschema `2.0.0` führt Ausführung, Exitcode und beobachtete Zahlen;
übersprungene, leere oder unvollständige Suiten ermöglichen keinen Gesamterfolg.
Die verschachtelte Artefaktprüfung erwartet deshalb ausdrücklich einen nicht
bestandenen Bericht, statt den äußeren Testlauf erneut zu starten. Historische
Artefakte und veröffentlichte Schemakopien bleiben erhalten. Neue Pflichtfelder
und die geänderte Skip-Semantik begründen eine Major-Version des Ergebnisformats;
das Produkt bleibt AXIOM V2.1. Die Report-only-Entscheidung ist in GCR-2026-232
bereits dokumentiert; das Gesamtgoal bleibt offen.

Der isolierte Quellstand besteht 1.382 Pflichtprüfungen ohne Skips. Auch der echte
Default-Generator führt diese 1.382 Tests aus. Der Gesamtbericht bleibt mit den
unveränderten Standardeingaben korrekt nicht bestanden: Sechs Controls brauchen
explizite Nachweise. Der tatsächliche Skip-Lauf meldet ebenfalls keinen Erfolg.
Alle zehn gezielten Prüfungen bestehen zusätzlich auf der Linux-VM.

[GCR-2026-230](../../governance/change-requests/GCR-2026-230-v2.1-private-validation-diagnostics.md)
ergänzt begrenzte Diagnosedaten für die private Validierung vorbereiteter
VM-Kandidaten. Ein Fehler erhält seinen Exitcode; nur feste beobachtete
Kategorien und gegebenenfalls Unittest-Zahlen verlassen das private Protokoll.
Unsichere Protokolldateien verweigern vor Ausführung. Der alte VM-Rollbackfehler
bleibt ohne dessen private Originalausgabe ungeklärt; der zeitliche Zusammenhang
mit dem Fristablauf ist keine bewiesene Ursache. Der bisherige Runtime-Lauf
`49034122894` auf `3e0853d9` ist inzwischen mit allen zehn Jobs erfolgreich
abgeschlossen. Dieser Nachweis gilt seinem damaligen Quellstand und Profil.

[GCR-2026-229](../../governance/change-requests/GCR-2026-229-v2.1-native-https.md)
schließt optionales natives TLS 1.3 an denselben API-Dienst an. Geprüfte private
Credential-Bundles, verifizierte HTTPS-Healthchecks, explizite Rückkehr zu HTTP
und unveränderter aktiver Betrieb beim Staging neuer Zertifikate gehören zum
Deploymentvertrag. Echte lokale TLS-Verbindungen sowie API-/Worker-/Neustart
werden mit kurzlebigen Testidentitäten geprüft; die neue systemd-Ausführung
braucht einen eigenen quellgebundenen Nachweis. Die vier Profile 24.04/26.04
amd64/arm64 bestehen bereits alle 22 vorigen nativen Prüfungen auf `3e0853d9`
einschließlich der vier Härtungs-Gegenproben je Profil. Ihr API-Transport war
HTTP auf Loopback. Dieser Nachweis gilt nicht automatisch für den HTTPS-Umbau.
Reale IdP-Abnahme, PQ-Transport, vollständige Betriebsabnahme und Goal bleiben offen.
Der kombinierte HTTPS-/Diagnostikkandidat besteht aktuell die gepinnte vollständige
Validierung mit 1.403 Tests ohne Skips. Zusätzlich bestehen alle 26 gezielten
Prüfungen auf der Linux-VM ohne Skips, einschließlich echtem HTTPS-API-/Worker-/
Neustartablauf. Kurzlebige Zertifikate, Identitäten und Validatorausgaben sind
synthetisch. Drei tatsächlich ausgeführte spezialisierte Read-only-Reviews
prüfen Transport, Evidenz und Governance; zwei Befunde sind behoben. Die neuen
privilegierten systemd-HTTPS-Profile und frische signierte Installationen bleiben
eigene ausstehende Nachweise; alte HTTP-Läufe werden dafür nicht umgedeutet.
Das anschließend aus dem signierten Commit `4b11c148` gebaute vollständige
Testpaket enthält 1.747 Nutzlastdateien und besteht unverändert denselben echten
installierten HTTPS-/Worker-/Neustarttest auf Mac und Linux. Testsignatur und
Identitäten sind synthetisch; reale IdP- und privilegierte Betriebsabnahme
folgen daraus nicht. Die vier neuen verwalteten Profile in `49063079163`
scheitern an mehrzeiligem Ansible-JSON im Gegenproben-Prüfhelfer vor der
Installation. Dieser Fehler ist am echten gepinnten Callback reproduziert; die
begrenzte Parserkorrektur erhält alle Ablehnungsbedingungen. Ein neuer tatsächlicher
verwalteter Lauf muss die spätere Installation und HTTPS-Ausführung noch beweisen.
Im Nachfolger `49064173928` bestehen inzwischen alle vier Profile die Installation,
die private Konfigurationsgrenze und aktive API-/Worker-Dienste. Sie scheitern
danach an der Credential-Textdarstellung des Prüfhelfers. Die neue Gegenprobe
vergleicht stattdessen die tatsächlich geladenen D-Bus-Zuordnungen exakt und
verweigert zusätzliche verschlüsselte, gesetzte oder importierte Credentials.
Der echte rein lesende VM-Nachweis prüft eine nichtleere bestehende Zuordnung
und die Ablehnung eines falschen Quellpfads; zwölf gezielte Tests bestehen dort
ohne Skips. Die Testantworten sind synthetisch, die bestehenden Dienste bleiben
unverändert. Neue vollständige verwaltete HTTPS-Läufe stehen weiterhin aus.
Der strikte Credential-Prüfkandidat besteht die vollständige gepinnte Prüfung
mit 1.410 Tests ohne Skips sowie Demo und strikten Dokumentationsbau. Alle
bisherigen 537 Definitionen bleiben erhalten; die sieben Ergänzungen ergeben
544 beschreibende Referenzen ohne neue Ausführungs- oder Abnahmeclaims.
Die neuen Profile auf `7675ce04` bestätigen auch effektive Credentials, die
private Schlüsselgrenze, echte TLS-1.3-Verbindungen und Ablehnungen,
authentifizierte Worker-Verarbeitung sowie idempotente Wiederanwendung. Drei
zuerst ausgewertete Profile scheitern danach an der Schleifen-Ausgabeform der
Gegenprobe gegen implizites Abschalten von HTTPS. Der echte gepinnte Ansible-
Callback ist lokal mit synthetischer Assertion reproduziert; die begrenzte
Prüfhelferkorrektur erhält Task-, Metadaten- und strukturierte Fehlerbedingungen.
Vollständige neue Profile und die Gesamtgoal-Abnahme bleiben offen.
Der korrigierte Schleifenbeobachter besteht erneut 1.410 Tests ohne Skips und
alle zwölf gezielten VM-Fälle. Demo und strikte Dokumentation bestehen ebenfalls.
Alle vier alten Jobs sind an derselben Beobachterstelle fehlgeschlagen; ihr
Checkout-Baum entspricht exakt `7675ce04`. Die historischen Fehler bleiben
Fehler; neue vollständige verwaltete Profile benötigen eigene bestandene Läufe.
Diese neuen Läufe liegen jetzt vor: Auf dem signierten Quellstand `2c01102b`
bestehen alle vier nativen HTTPS-Profile in Lauf `49067673306` jeweils sämtliche
31 protokollierten Prüf-/Betriebsschritte. Der tatsächliche Checkout hat exakt
denselben Quellbaum. Der versionierte Nachweis unter
`measurements/axiom-v2.1/evidence/native-https-2c01102b-20261213.json`
belegt den benannten Linux-Installationsumfang. Testsignatur, Identitäten und
Evidenz sind synthetisch; reale Dienste, TLS, Datenbankarbeit und Restart sind
geprüft. Gesamt-CI, weitere Fach-/Betriebsverträge und menschliche Abnahme
bleiben offen; historische Fehler werden nicht umgewertet.

Der Maintainer hat am 13. Dezember den Wechsel zu report-only beauftragt.
`ha-CPsWMS/main` ist über Consumer-PR #31 umgestellt; alle fünf neuen Main-Läufe
bestehen. Der zentrale Abgleich liegt zusätzlich in PR #451 und benötigt
das reguläre Codeowner-Review. Die frühere Frist und fehlgeschlagene Läufe
bleiben historische Nachweise; Quellen-, Blocking- und Releasefreigaben
folgen daraus nicht. Die TLS- und Ergebnisprofil-Arbeiten bleiben separat offen.

[GCR-2026-228](../../governance/change-requests/GCR-2026-228-v2.1-preserve-running-vm-qualification.md)
erhält laufende VM-Qualifikationen und stellt den jüngsten Folgestand in die
Warteschlange. Die bestehende PR-/Ref-Gruppe bleibt serialisiert; Aufgaben,
Zeitlimits und Assertions sind unverändert. Nach dem Push sind der frühere
konkrete Lauf und der Folgelauf tatsächlich zu prüfen. Ausstehende oder ersetzte
Läufe gelten nicht als ausgeführt oder bestanden. Die separate native Runtime-
Matrix kann den neuen Stand unabhängig prüfen. Das Gesamtgoal bleibt offen.

[GCR-2026-227](../../governance/change-requests/GCR-2026-227-v2.1-explicit-linux-target-matrix.md)
ergänzt die bereits vom Deployment zugelassenen Ubuntu-26.04-Profile in der
nativen Installationsmatrix. Der bestehende Harness prüft damit 24.04/26.04
jeweils auf amd64/arm64 und verlangt erwartete Version sowie Architektur als
explizite Eingaben. Tatsächlicher Gast und Profil müssen vor dem Anlegen des
Testnamensraums übereinstimmen. Diese Konfiguration ist kein bestandener Lauf;
jedes neue Profil und die Härtungs-Gegenproben benötigen ihre tatsächlichen,
quellgebundenen Ergebnisse. Ganze Zielmatrix, O24 und Gesamtgoal bleiben offen.

[GCR-2026-226](../../governance/change-requests/GCR-2026-226-v2.1-systemd-hardening-counterprobes.md)
ergänzt vier gezielte Härtungs-Gegenproben im vorhandenen nativen Linux-Harness.
Ein Drop-in schwächt jeweils nur den eigenen kurzlebigen Preflight-Dienst;
die tatsächliche Produktionsprüfung muss vor Installation verweigern. Der
Nachweis verlangt die richtige fehlgeschlagene Aufgabe und deren tatsächliche
Fehlerausgabe. Synthetische Diagnosetests ersetzen keine systemd-Ausführung;
die vier neuen Gegenproben bleiben bis zum passenden VM-Lauf unbewiesen.
Beide bisherigen nativen Ubuntu-24.04-Jobs für `9716e07d` bestehen bereits ihre
vorhandenen Installationsprüfungen. Der separate aktuelle Mac-/Nutzer-VM-Lauf
umfasst je 15 Paketprüfungen sowie je zehn Rendererregressionen gegen installierte
Paketbytes; er ist keine verwaltete Serviceinstallation. Das Gesamtgoal bleibt offen.

[GCR-2026-225](../../governance/change-requests/GCR-2026-225-v2.1-document-output-permissions.md)
erhält vorhandene Dateimodi beim Ersetzen vorbereiteter Dokumentausgaben.
Die unabhängige Quellstandsprüfung hatte nach einer bestandenen Testsuite vier
unbeabsichtigte Modusänderungen unter restriktiver `umask` erkannt; ein neuer
Regressionstest belegt den Fehler und die Korrektur. Bytes der Originalquellen
und generierten Dokumente bleiben unverändert. Der separate Paketnachweis
`measurements/axiom-v2.1/evidence/native-current-7eb2b297.json` belegt je 15
tatsächliche Prüfungen desselben test-signierten Archivs auf Mac und Nutzer-VM.
Er gilt dem dort benannten Stand `7eb2b297`, nicht automatisch dieser späteren
Rendererkorrektur. Die Linux-Servicehärtung und die vollständige Zielmatrix
bleiben durch diesen manuellen CLI-/API-/Workerlauf nicht abgeschlossen.

[GCR-2026-224](../../governance/change-requests/GCR-2026-224-v2.1-authoring-output-failures.md)
behebt falsche Erfolgsmeldungen im Governance-Dokumentexport. Unbekannte IDs,
Pandocfehler, Timeout und fehlerhafte DOCX-Dateien verweigern; die ausgewählte
Ausgabegruppe wird vor dem Ersetzen vorhandener Dateien vorbereitet und gelesen.
`--require-docx` verlangt die Word-Ausgabe ausdrücklich. Fehlende Absatzgrenzen
zwischen Metadaten, Originalquelle und Schlusskapiteln sind korrigiert, sodass
Pandoc Quell- und Schlussüberschriften als solche erhält. Originalquellen bleiben
unverändert. Beide bestehenden Präsentationsbuilder wurden mit der echten
optionalen Artefaktumgebung ausgeführt: 12 beziehungsweise 16 Folien mit Texten,
editierbaren Tabellen, Notizen und Quellen sind erhalten und visuell geprüft.
Das Whitepaper umfasst acht geprüfte Seiten. Diese redaktionellen Eingaben
behalten ihren historischen Septemberstand; sie werden nicht zu aktuellen
V2.1-Betriebsnachweisen umetikettiert. Die gesamte O29-Ausgabematrix und das
vollständige Goal bleiben offen.

[GCR-2026-223](../../governance/change-requests/GCR-2026-223-v2.1-measurement-fixture-boundaries.md)
trennt synthetische Messproben von tatsächlich ausgeführten technischen Tests
mit simulierten Eingaben. Kriterienreceipts führen Fixture-Dimensionen getrennt;
Messstände zeigen die ausgewählte Evidenz samt Source, Versuch und Grenzen.
Test-IdP, Providerfixtures oder synthetischer Consent erfüllen dadurch keine
reale Identitäts-, Ziel- oder menschliche Freigabe. Frühere falsch klassifizierte
Paketreceipts werden durch neue referenzierte Beobachtungen korrigiert, ohne
Historie, Ausführung oder Implementierungsdurchsatz neu zu zählen. Ihre Bindung
an den geprüften Stand `18e855de` bleibt erhalten. Der vollständige MC-Probelauf
ist eine synthetische Infrastrukturprüfung; das Gesamtgoal bleibt offen.

[GCR-2026-222](../../governance/change-requests/GCR-2026-222-v2.1-populated-word-navigation.md)
schließt das leere Inhaltsverzeichnis im generierten Word-Export: Der gemeinsame
Publisher erzeugt verlinkte Einträge aus den tatsächlichen Überschriften und
hält kurze Metadatentabellen zusammen. Die beim Build erzeugte Navigation
benötigt kein Desktop-Feldupdate und enthält keine angenommenen Seitenzahlen.
Katalog und Pilot wurden mit Pandoc 3.12 erzeugt; alle 16 beziehungsweise vier
Seiten wurden über die gebündelte Render-Laufzeit geprüft. Im Katalog sind
55 Inhaltslinks und 54 vollständige Metadatentabellen vorhanden; sämtliche
ursprünglichen Anforderungstexte bleiben erhalten. Die früheren Word-Befunde
bleiben als historische Nachweise erhalten. Die unvollständigen Quellklauseln
GRQ-000043/046, die gesamte Ausgabematrix und das Gesamtgoal bleiben offen.

[GCR-2026-221](../../governance/change-requests/GCR-2026-221-v2.1-complete-api-test-qualification.md)
schließt das gepinnte OPA an die vollständige bestehende API-Testsuite des
Control-Center-Workflows an. Leere, fehlgeschlagene oder übersprungene Suiten
verweigern den Job; der Zeitrahmen umfasst nun die tatsächlichen OPA-Fälle.
Der bisherige erfolgreiche Lauf mit 168 Tests und 20 OPA-Skips gilt weiter als
Teilnachweis. Ein separater PostgreSQL-CI-Fall erreichte seine geplante
Lease-Verlust-Einspeisung nicht; er besteht lokal unverändert, bleibt aber als
CI-Befund offen. Präzisere technische Fehlerdaten ergänzen die vorhandene
Assertion, ohne Runtimeverhalten oder Prüfbedingungen zu verändern.
**Vollständige aktuelle Zielqualifikation und Gesamtgoal bleiben offen.**

[GCR-2026-220](../../governance/change-requests/GCR-2026-220-v2.1-pdf-inline-path-wrapping.md)
behebt den bei der Sichtprüfung des wirklichen Katalog-PDF belegten Pfadüberlauf
auf Seite 3 im gemeinsamen Generator. Ein ausschließlich für PDF eingesetzter
Filter erlaubt unsichtbare Umbrüche und erhält die sichtbaren Pfadzeichen.
Vier Prüfungen mit echtem gepinntem Pandoc prüfen auch TeX-Sonderzeichen,
Windows-Pfade und unveränderte andere Writer. Die gemeinsame CI-Aktion führt
diese Prüfungen vor dem Export aus; die Provenienz enthält den Filterhash.
Der Ausgabenachweis in
`measurements/axiom-v2.1/evidence/catalog-output-qualification-20261212.json`
bindet den wirklichen CI-Export an Quellstand `4bf58c28`: 73 Lifecycle- und vier
Filterprüfungen bestehen ohne Skips. Alle 16 PDF-Seiten wurden geprüft; der
Überlauf ist behoben, alle 54 Anforderungstexte bleiben erhalten. Produkt-,
Manifest-, 55 Quellen- und Filterhashes passen zur Provenienz. Der getestete
Mergebaum stimmt mit dem Branchbaum dieses Quellstands überein.
Auch der Word-Export wurde über die gebündelte Laufzeit auf 14 Seiten gesichtet.
Sein Inhalt und seine Formatdefinitionen entsprechen dem aktuellen Export;
nur Erstellungs-/Änderungszeitstempel unterscheiden sich. Im LibreOffice-Render
bleiben ein leeres Inhaltsverzeichnis und geteilte Metadatentabellen sichtbar.
Das Word-Feldupdate ist damit nicht nachgewiesen. Vollständige Ausgabematrix und
die bestehenden unvollständigen Klauseln GRQ-000043/046 bleiben offen bzw. für
Ownerreview erhalten; **O29 und das Gesamtgoal sind offen**.

[GCR-2026-219](../../governance/change-requests/GCR-2026-219-v2.1-signed-policy-derivation.md)
schließt die konkrete signierte Policyableitung an den formalen Operator an.
Jede betroffene alte/neue Owner-Gruppe bestätigt denselben vollständigen
Änderungssatz mit eigener zweckgebundener Signatur. Policy-Dateien, neue
Nachfolgerzuordnungen, Review und alle Receipts werden gemeinsam über das
bestehende Wiederherstellungsjournal veröffentlicht. Der wirkliche Validator
prüft den vorbereiteten Export; bei Anwendung sind sämtliche Signaturen nötig.
Der gemeinsame Policy-Bewerter verweigert aktive oder unvollständige
Authoring-Veröffentlichungen. Der synthetische Quellen-/CLI-/OPA-Probelauf
weist pass → fail → pass über neue freigegebene Revisionen sowie zwei echte
Abbrüche und anschließende Recovery nach. Mehrere Owner-Schlüssel und mehrere
Policies pro Anforderung sind angeschlossen. Der beschreibende Nachweis führt
478 Definitionen und weiterhin 210 Gegenstände/0 accepted.
Die echte unsignierte Vorschau verändert keinen normativen Zustand. Reale
konkrete Ownerfreigaben, weitere Modellableitungsarten und die vollständige
aktuelle Ziel-/Paket-/IdP-/Ausgabequalifikation bleiben offen. **O08 und das
Gesamtgoal sind nicht allein durch diese Fixture-Nachweise abgeschlossen**.

[GCR-2026-218](../../governance/change-requests/GCR-2026-218-v2.1-artifact-mapping-history.md)
ergänzt explizite Ablösung von Artefaktzuordnungen. Neue wirksame gleichwertige
Ableitungen können frühere Zuordnungen desselben Artefakts über `supersedes`
ablösen; die alten Entscheidungen und Digests bleiben erhalten. Nur aktuelle
Endpunkte des widerspruchsfreien Graphen decken aktuelle normative Artefakte ab.
Aufgezeichnete Policyreviews bleiben als historische Aussagen erhalten;
aktuelle Freigaben und offene Reviews benötigen weiterhin aktuelle Revisionen
und Digests. Zyklen, Verzweigungen und nicht wirksame Ablösung verweigern.
Bestehende Registereinträge dürfen gegenüber der Basisrevision nicht verändert
oder gelöscht werden. Der synthetische CLI-/OPA-Probelauf erhält nun auch die
vorherige Zuordnung beim Wechsel von pass zu fail. Der beschreibende Nachweis
führte 468 Definitionen und unverändert 210 Gegenstände/0 accepted.
Die authentifizierte konkrete Ableitungsaktion und vollständige Qualifikation
bleiben offen; **O08 und das Gesamtgoal sind nicht abgeschlossen**.

[GCR-2026-217](../../governance/change-requests/GCR-2026-217-v2.1-source-owner-authorization.md)
schließt die ausdrückliche Zuordnung aller vier Owner-Gruppen zu `joku-dev`
(GitHub-ID `81616324`, geprüfter öffentlicher Signierschlüssel `984596`) an den
vorhandenen Operator an. Entscheidungen, Aktivierungen und Migrationsabschluss
benötigen je einen exakt gebundenen Owner-Signaturnachweis in eigener Namespace.
Caller-Strings und normale Git-Signaturen reichen nicht. Historische Entscheidungen
bleiben unverändert; aktuelle Bestätigung und historische Receipts bleiben getrennt.
Tests verwenden ausschließlich synthetische Schlüssel. Sechs unsignierte Vorschauen
an den tatsächlichen bestehenden Quellfällen bestehen ohne normative Änderungen.
Der Nachweis zu GCR-217 führt 462 Definitionen und weiterhin 210 Gegenstände
(180 partial, 30 pending, 0 accepted); dies ist keine Abschlussquote.
Konkrete reale Ownerfreigaben, der vollständige Anschluss bis zur wirksamen
Ableitung/Bewertung und Ziel-/Paketqualifikation bleiben offen; **O08 ist nicht abgeschlossen**.

[GCR-2026-216](../../governance/change-requests/GCR-2026-216-v2.1-immutable-decision-analysis.md)
behebt den Widerspruch zwischen Reanalyse und unveränderlicher Entscheidungshistorie:
`reanalyze-all` aktualisiert nur offene Proposals. Entschiedene Analysen bleiben
erhalten; vollständig entschiedene Falldateien werden nicht neu geschrieben.
Offene Fälle benötigen weiterhin eine aktuell passende Quellenbindung. Die
Regressionsfälle laufen in ausdrücklich synthetischen Quellworkspaces.
Zum Stand von GCR-216 blieben Owner-Anschluss und vollständiger wirksamer Weg offen.
Der Nachweis zu GCR-216 führte 451 Testdefinitionen und unverändert
210 Gegenstände: 180 partial, 30 pending, 0 accepted. Das ist keine Abschlussquote.

[GCR-2026-215](../../governance/change-requests/GCR-2026-215-v2.1-recoverable-requirement-publication.md)
ergänzt den bestehenden Operator um gesperrte, journalgestützte Veröffentlichung
und explizite Wiederherstellung. Fall, Katalog, Ledger und Publikationsdateien
werden vor dem Schreiben vorbereitet. Nach einem Abbruch verweigern Operator und
Validator den unvollständigen Stand; `recover-publication` stellt vorbereitete
Änderungen zurück oder prüft eine bereits committed Generation. Fremde Änderungen
führen vor Recovery-Schreibzugriffen zur Verweigerung. Synthetische echte
SIGKILL-Prozesse prüfen auch abgebrochene Recovery und anschließende erneute
Aktivierung. Das ist keine gleichzeitige Mehrdateisicht für nicht kooperierende
Leser und keine unabhängig authentifizierte Ownerentscheidung. **O08 bleibt offen.**
Der Nachweis zu GCR-215 führte 448 Definitionen; die weiterhin
210 Gegenstände behalten 180 partial, 30 pending und 0 accepted.

[GCR-2026-214](../../governance/change-requests/GCR-2026-214-v2.1-bound-requirement-activation.md)
ergänzt den vorhandenen formalen Operator: Quellenhash, aktuelle Freigabe,
Owner-/Pfad-/Versionsbindung und Authority Ledger werden vor den geprüften
Schreibschritten erneut geprüft. Neue kanonische Zielentscheidungen binden die
aktive Revision; veraltete Bindungen werden bei Aktivierung verweigert. Eine
abgelehnte Charge verändert die beiden Eingabeobjekte nicht mehr teilweise.
33 gezielte Fälle, 15 bestehende Runtime-Source-Case-Fälle und drei bestehende
authentifizierte Source-Case-API-Fälle bestehen ohne Skip. Der beschreibende
Nachweis zu GCR-214 führte 438 ausgewählte Definitionen und weiterhin 210
Gegenstände: 180 partial, 30 pending, 0 accepted. Die Quellbindungen von EP-088
und EP-133 sind ausdrücklich versionierte Änderungen mit offener fachlicher
Qualifikation; diese Zähler sind keine Fortschrittsquote.

Der isolierte synthetische Probelauf verbindet echten CLI-Lifecycle, bestätigte
Fixture-Policyzuordnung, tatsächliches OPA und den gemeinsamen Kontrollbewerter;
derselbe Input wechselt bei der ausdrücklich geänderten Testpolicy von pass zu
fail. Actor-/Rollenstrings bleiben deklarierte Operator-Metadaten. Eine unabhängig
authentifizierte Ownerentscheidung oder eine atomare Mehrdateipublikation wird
damit nicht behauptet. **AX21-O08 bleibt offen.** Reale Quellen, Entscheidungen,
Kataloge und Policies werden durch diese Entwicklung nicht geändert; der
installierte native Nachweis im nächsten Abschnitt bleibt an `21ee4056` gebunden.

Der anschließende [Requirement-Lifecycle-Lauf 48984327834](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48984327834/job/150664186930)
scheiterte am veralteten generierten Migrationsinventar. Der vorhandene Generator
erfasst jetzt 541 statt 508 Artefaktrecords, darunter 153 Schemas und 39 Workflows.
Die 867 Quellanforderungen, Kandidatenzuordnungen und 19 bestätigten Registereinträge
bleiben unverändert. Der Bericht ist weiterhin beratend und `review_required`;
seine Aktualisierung aktiviert weder Anforderungen noch neue Ableitungen.

## Nachgewiesener nativer Paketwechsel auf Linux

Der signierte Quellstand `21ee4056` besteht die vollständige native A→B-Kette in
[Run 48978438377, Job 150645333724](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48978438377/job/150645333724).
Der Test-Merge `c611118e` hat denselben Tree `406e23c0`. Das heruntergeladene
Originalartefakt und die Paketidentitäten sind im
[versionierten Nachweis](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/measurements/axiom-v2.1/evidence/native-package-update-21ee4056.json)
gebunden. Capture, frische PostgreSQL-Wiederherstellung, Health-Verweigerung,
B-Aktivierung, Erhaltungsvergleich, ausdrückliche Zulassung, frische Neuvorbereitung,
tatsächlicher B-Workerabschluss, verweigerter A-Rollback und B-Recovery bestehen.
Unbekannte alte Arbeit bleibt unbekannt. Alle acht Inspect-Prozesse bleiben unter
30 Sekunden; B vor Zulassung benötigt 3,073 Sekunden, das Maximum ist 13,451.
Fünf getrennte aktuelle Prozessabbruch-/Wiederaufnahmefälle bestehen in 25,584
Sekunden ohne Skip auf SQLite; sie ersetzen keinen nativen Betriebslauf.

Die Qualifikation gilt dem identifizierten testsignierten Linux-Paar mit
synthetischem Provider und simulierter Anmeldung. A59-Quellcode und Release-ID
bleiben gleich, das frisch testsignierte CI-Archiv hat andere Bytes als frühere
Archive. Das kanonische lokale Original-A wurde separat unverändert verifiziert,
war aber kein Eingang dieses CI-Laufs. Die echte IdP-Entscheidung erfolgt später.
Aktuelle Mac-Paketqualifikation, vollständige reale Zielmatrix, weitere fachliche
Wirkungsnachweise und menschliche Annahme bleiben offen. Nachfolgende reine
Dokumentationsänderungen sind nicht Bestandteil des installierten B-Pakets.

## Historische Korrektur- und Diagnosefolge bis `21ee4056`

[GCR-2026-213](../../governance/change-requests/GCR-2026-213-v2.1-native-history-transactions.md)
korrigiert verschachtelte Anchor-Transaktionen in History und Ownership-Suche.
Zwei SQLite-Regressionen bestehen nach vorherigem Fehlschlag. Zwei echte
PostgreSQL-Fälle belegen vier Profile über signierten Queuecheckpoint/Fresh-Restore
sowie explizite Recovery-Zulassung, echte Duplicate-Ausführung, Heartbeat,
parallele Leser, Originalprüfung und Cancellation. Historische Arbeit bleibt
gesperrt. Die Native-Familie besteht 87 Fälle ohne Skip; der anschließend
erweiterte PG-Fall besteht zusätzlich Erneuerungsverlust und injizierte Deadline
mit echtem Callback. Unsichere Arbeit bleibt `outcome_unknown/held`. Elf HTTP-
Readerfälle und die 42 Deploymentfälle sind getrennte lokale Nachweise.

Dieser damalige Komponentenstand war noch kein erfolgreicher installierter Paketwechsel. Diagnosehärtung,
weitere Regressionen, Pflichtvalidierung und der native A59→B-Gegenlauf erhalten
eigene Nachweise; alte Fehlläufe werden nicht nachträglich geschlossen.

Die erste native Gegenprobe von `3222ed8f` endet vor dem B-Inspect: Die neue
Fehlerausgabe hatte den Rückgabecode der erwarteten A-Gateverweigerung von 1
auf 2 geändert. Der Nachfolger erhält den ursprünglichen Code 1 mit redigierter
öffentlicher Ausgabe; das Gate wird nicht gelockert. Die ursprüngliche Summary
bleibt als fehlgeschlagener Nachweis erhalten. Native PostgreSQL-Version dort:
16.16, getrennt von der lokalen 17.12-Fixture.

Der folgende native Lauf `48977138205` von `11a5195b` bleibt ebenfalls vor B
fehlgeschlagen: A liefert Exit 1, aber die generische Redigierung verdeckt den
bisher geprüften öffentlichen Code `recovery_anchor_integrity_failed`. Der neue
Kandidat erhält genau diesen Code für die echte geladene RuntimeFault-Klasse;
private Exceptionargumente und fremde Codes bleiben verborgen. Der neue echte
CLI-Prozesstest ist vorher rot und danach grün; alle 43 Deploymentfälle bestehen.
Die A-Verweigerung wird weiter unverändert geprüft. Kein B-Paketpass wird daraus
abgeleitet; das ursprüngliche Summary-Artefakt bleibt erhalten.

## Messinfrastruktur MC-01 bis MC-07

Seit dem Auftrag vom 12. Dezember wird die unverändert importierte Messbaseline
unter `measurements/axiom-v2.1/baseline/` über einen privaten lokalen Recorder,
Kriterien-/Work-/Usage-IDs, getrennte lokale/vollständige Snapshots und explizite
Prognosevoraussetzungen operationalisiert. Die 32 Outcome-IDs und 65 technischen
Kriteriums-IDs ändern weder die 210 Inventargegenstände noch deren Abnahme.
Der lokale Meilenstein erlaubt simulierte Anmeldung; die echte IdP-Entscheidung
bleibt später beim vollständigen Goal. GCR-2026-212 und die
[Alltagsanleitung](../agents/axiom-v2.1-measurement.md) beschreiben Einstiegspunkte,
synthetische Prüfungen und Erfassungslücken.

Der ursprüngliche Skill `measure-development-progress` und seine Originalskripte
sind hier nicht verfügbar. Es wird keine ausgeführte Skill-Validierung behauptet.
Die Projektimplementierung verwendet eigene versionierte Verträge und bewahrt
fehlende externe Verweise. Historische CI-/Paketnachweise bleiben quell- und
umgebungsgebunden; sie werden nicht zu aktuellen Pässen umgedeutet. Der bereits
begonnene AXIOM-Rest erhält keine numerische v0.2-Tokenrestprognose. Diese
Messinstallation ist keine Produkt-, Quellen- oder menschliche Gesamtannahme.

## Früherer Integrations- und Nachweisstand

Einziger Integrationsbranch ist `feat/axiom-v2.1`, einziger Integrations-PR [Draft PR 450](https://github.com/joku-dev/devsecops-governance-framework/pull/450). Basis dieses fachlichen Folgeschritts ist der signierte und gepushte Stand `767aa241`. Der PR und der private Goal-Checkpoint führen jeweils den neueren Commit und seine getrennten Nachweise. Separate Nutzerarbeit wird nicht übernommen.

Das portable Runtime-Testpaket aus `70f3be6d` (Release `649ebef9`, Archiv-SHA256 `5451c459d987f9bb4b2ca7bcec20eaa83a99a3b957d1d0dd69e643931df657e4`) besteht je **95 Mac- und Linux-Fälle ohne Fehler oder Skips**. Auf der Nutzer-VM wurden dasselbe Mac-gebaute Archiv und das ursprüngliche kanonische A59 verwendet. Die Qualifikation gilt genau diesem Paket; spätere Installer- und CI-Dateien sind außerhalb seines 1704-Dateien-Payloads. Vertrauen bleibt `test-only`, ML-DSA-65 verified, `provenance not_established`. Geänderte Produkt- oder Dokumentationsbytes erhalten ihre eigene spätere Paketqualifikation.

Der getrennte native 6db-Lauf verwendet einen eigenen CI-gebauten B (Release `0b0ee8f3`, Quell-Merge `fe003860`), getrennt vom portablen B70-Paket. Er belegt Installation A, Testdaten, erwarteten Teilabbruch 23, erhaltene A-Arbeit, B-Staging, Updateplanung und die erwartete Verweigerung des neuen Gates durch A. Er bleibt bei Capture mit Exit 2 fehlgeschlagen; der genaue Runtimegrund wurde nicht exportiert. Die statisch belegte Unverträglichkeit des frischen Root-owned Signierschlüssels mit dem unveränderten privaten CryptoReader ist im 767-Testaufbau korrigiert. Daraus wird rückwirkend keine tatsächliche Capture-Ursache abgeleitet. Der native 767-Gegenlauf belegt jetzt Capture, eine frische PostgreSQL-Wiederherstellung, die erwartete erzwungene Health-Verweigerung und die erneute B-Aktivierung. Danach endet er mit `TimeoutExpired`; Zulassung und Neuvorbereitung sind nicht erreicht. Die genaue folgende Aufrufstelle wird untersucht; eine Hang- oder Deadlockursache wird nicht behauptet. Der Lauf bleibt insgesamt fehlgeschlagen.

Die 767-Quellprüfung besteht alle elf Pflichtschritte und **1255 Tests mit sechs bestehenden Skips**; 38 reine Installer- und Diagnosefälle bestehen ohne Skip. Der frühere tatsächliche 8b-Runtimelauf besteht alle acht Jobs: viermal 711 Runtimefälle mit 48 macOS- beziehungsweise 47 Linux-Skips, jeweils 168 API-Fälle ohne Skip und 15 PostgreSQL-Aufrufe ohne Skip. Ein Gitblob- und Modusvergleich bindet unveränderte Runtime-, API- und PG-Quellen; die seitdem geänderte Ansible-Role und neue CI-Controller behalten ihre eigenen Scopes. Keine 8b-Ausführung wird als neuer 767-Lauf ausgegeben.

Bestehende Lifecycle-Operatoren sind mit installiertem Code an 16 echten CLI-Prozessen geprüft (13 erfolgreich, drei erwartete Verweigerungen). Separat bestehen acht Servicefälle aus dem byte- und modusgebundenen Quellstand. Zusammen belegen diese getrennten Scopes synthetisches Finding, Zustimmung, Aktionsbelege, Schließen, Wiederöffnen und Replay. Ein neuer Lifecyclekern ist daraus nicht als fehlend belegt. Der unveränderte installierte Dokumentexport erzeugt DOCX plus beide Markdownseiten und besteht strukturellen Readback; ungültige Tabellen und fehlende Eingaben verweigern. Er verwendet eine eigene optionale hashgebundene Authoringtoolchain. Das ist keine neue Runtimeabhängigkeit oder visuelle beziehungsweise menschliche Freigabe. Der vorhandene Demo- und Rendererlauf belegt 46 Kontrollzeilen: Green 30 pass/0 fail/16 NA, Red 2 pass/28 fail/16 NA sowie MD- und HTML-Ausgaben. DOCX- beziehungsweise Pandocverhalten ist daraus nicht separat belegt. Diese Autorentests verleihen keine Quellen-, Producer- oder Ergebnisautorität.

## Fachlicher Folgeschritt: XLSX-Abschluss und engere Zuordnung

Der XLSX-Konverter schrieb drei explizite externe Ausgabedateien, scheiterte danach aber an seiner relativen Erfolgsausgabe. Die Korrektur erhält interne relative Labels und zeigt externe Ausgaben absolut an. **Elf gezielte Fälle bestehen ohne Skip**, einschließlich echter Workbook-, Digest- und Kandidatenprüfung sowie unbekannter Aliase ohne Ausgaben. Formaler Quellenstatus, normative Ableitung und Freigaben bleiben getrennt.

Der Funktionsnachweis führt nach diesem Folgeschritt **425 ausgewählte Definitionen und 210 Gegenstände: 180 partial, 30 pending, 0 accepted**. Neun echte bestehende Lifecycledefinitionen schließen acht eng belegte Zuordnungslücken; zwei neue XLSX-Definitionen ergänzen EP-072 und dessen aktualisierte Quellbindung. Definitionen sind keine Ausführungs- oder Fertigstellungsquote. Weitere Demo- und Authoringbelege werden mit ihren tatsächlichen Scopes beschrieben und nicht pauschal in Statuspromotion umgedeutet.

Offen bleiben insbesondere die vollständige erforderliche Betriebs- und Zielmatrix, benötigte reale SCM-, CI- und IdP-Profile, weitere wirkungsbezogene Nachweise und menschliche Entscheidungen. Ein verbundener GitLab-Lesezugriff bestätigt das vorhandene öffentliche Projekt, aber keine sichtbare Pipeline; er ersetzt keine Runtimekonfiguration oder GitLab-CI-Qualifikation. Schutz der 24 Pilotfingerprints, veröffentlichter Baselines und Tags, Quellenentscheidungen sowie Trust- und Report-only-Grenzen bleibt verbindlich. Produktions-OSCAL ist ein gesonderter Folgeauftrag.

## Historische Zwischenstände und getrennte Anschlüsse

Die folgenden Abschnitte behalten ihre damaligen Zahlen und Nachweisscopes. Ihr Präsens ist als Beschreibung des jeweiligen Zwischenstands zu lesen; für den aktuellen Branch-/Paket-/Abnahmestand gilt der vorstehende Überblick.

## GCR211 — damaliger Anschluss: kontrollierter Paketwechsel mit erhaltener Arbeit

Auf `feat/axiom-v2.1` beginnt [GCR-2026-211](../../governance/change-requests/GCR-2026-211-v2.1-controlled-package-updates.md)
den nächsten fachlichen Anschluss. Das spezialisierte Team implementiert eine
versionsgebundene Updatezulassung, einen ausdrücklich neuen Checkpoint und
kontrollierte Neuvorbereitung mit den vorhandenen Runtime-, Speicher-, Evidenz-
und Installationsdiensten. Die 19 Auftragsarten und acht gespeicherten Zustände
bleiben nachvollziehbar. Historien, Originale, lokale Versuche und Konflikte
werden bewahrt; alte Freigaben werden nicht auf neue Paketbytes übertragen.
Ein nicht vollständig authentifizierter Stage bleibt als solcher erhalten.

Dieser Anschluss ist als Kandidat implementiert; **Gesamtziel und Betriebsabnahme
bleiben offen**. Die aktuelle Korrekturfassung besteht30 SQLite-Updatefälle
und den neuen PostgreSQL-Fall ohne Skip, einschließlich echter A→B→C-Kette,
Wiederherstellung, Worker und fünf echter Crashausgänge. Die13 unveränderten
PostgreSQL-Recoveryfälle bestehen in ihrem getrennten vorangegangenen Lauf.
Fachlich bestehen14 aktuelle Auftragsfälle; sieben reine und neun Stage-Fälle
bleiben getrennte Nachweise desselben unveränderten Fachcodes. Der ursprüngliche
Lauf mit27 bestandenen und drei am Testinventar gestoppten Fällen bleibt erhalten.

Ein tatsächlicher Freigabewiderruf nach Updatezulassung blockierte zunächst
Status und Neuvorbereitung. Der identische Gegenversuch und zwei echte Regressionen
bestehen nach enger Korrektur: Neue Arbeit wartet auf neue unabhängige Freigabe;
alte Freigaben und alte laufende Aufträge erlangen keine Ausführungsrechte.
16 aktuelle API-/CLI-Grenzfälle bestehen ebenfalls.53 Frontendfälle mit Typprüfung/
Build und acht reine Installerfälle sind getrennte unveränderte Komponentenbelege.
Die aktuelle gemeinsame Probe besteht34 echte ASGI-Antworten, sechs tatsächliche
TypeScript-Phasenseiten, neun synthetische Negativfälle und React-/Sitzungswechsel-
prüfungen. Ihr ursprünglicher OPA-Prüfskriptfehler bleibt separat erhalten.

Der Ledger führt400 Definitionen ohne Ausführungs- oder Abnahmebehauptung.
Pflichtvalidierung, revisionsgebundene Reviews und signierte Mac-/Linux-/Hosted-
Lieferung werden als eigene Nachweise für den jeweiligen Stand in PR450 geführt.
Ein Komponentenpass oder ein historisch qualifiziertes Paket erfüllt das Goal nicht.
Für den historischen signierten und gepushten GCR210-Stand `59c51c8b` gilt:
Dasselbe signierte Testpaket besteht je91 Mac-/Linux-VM-Fälle ohne Fehler oder Skips;
der unabhängige Vergleich, Nachweise und das kanonische Testartefakt sind
getrennt dauerhaft gesichert. Diese Qualifikation gilt für59 und nicht für den
neuen Arbeitsbaum. Die Hosted-Qualifikation von59 ist jetzt abgeschlossen:
alle13 unterschiedlichen Workflowpfade sind erfolgreich, einschließlich aller
acht Runtimejobs und des einmal gezielt wiederholten VM-Installationsjobs mit
allen drei tatsächlichen Qualifiern. Originalabbruch und neue Ausführung bleiben
getrennt nachweisbar; wiederverwendete Consumer-Jobmetadaten zählen nicht als
zweite Ausführung. Matrix- und andere Umgebungs-Skips bleiben je Lauf ausgewiesen.

[Draft PR450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
bleibt der einzige Integrations-PR. Den jeweils aktuellen Commit und seine getrennten Liefernachweise führt der PR. Main,
veröffentlichte Baselines/Tags, die24 geschützten Pilotdateien und die
ursprüngliche Nutzerarbeit bleiben erhalten. Alle210 Inventargegenstände behalten
ihren bisherigen Abnahmestatus. Gesamtgoal und Betriebsabnahme bleiben offen.

## Ergänzung der nativen Startdiagnose

Der signierte Folgecommit `cc887030` korrigierte Browser-Testkonfiguration und
Git-Historienvoraussetzung. Sein Browser-Workflow besteht tatsächlich. Der native
Pakettest erreicht nun als ersten Fehler `Check actual API liveness`; API und
Worker beenden sich mit Exitcode2, noch vor Testdaten und Paketwechsel. Die innere
Startursache ist weiterhin offen. Der Lauf verwendet einen neu gebauten A59 und
B aus einem PR-Merge-Commit mit demselben Baum wiecc; diese Identitäten bleiben
vom kanonischen A-Paket388d und vom signierten Branch-Commit getrennt.

Die nächste Diagnose liest vor dem Aufräumen begrenzt das Journal exakt der
beiden eigenen Testdienste, aus dem aktuellen Boot und seit Beginn des Plays.
Nur vollständige öffentliche CLI-Fehlermeldungen mit bekannten Fehlercodes oder
kanonischer begrenzter errno-Nummer werden als Codes ausgegeben. Beliebige
Journalnachrichten, Pfade, Konfigurationen und Geheimnisse bleiben ausgeschlossen;
Laufzeit und Datenmenge sind begrenzt, eigene Abfrageprozesse werden beendet und
abgewartet.22 reine Diagnose-/Installerfälle bestehen ohne Skip. Das sind keine
Dienststarts oder nativen Paketwechselnachweise. Der Ledger enthält414
Definitionen; alle210 Gegenstände behalten ihren Abnahmestatus.

## Aktueller CI-Nachlauf zum Paketwechsel

Der kontrollierte Source-Commit `9b4703a7` ist signiert und gepusht. Seine lokalen
Pflichtprüfungen,168 API-Fälle und Reviewperspektiven sind separat nachgewiesen;
der neue installierte B-Stand ist dadurch noch nicht qualifiziert.
Drei Hosted-Jobs schlugen fehl. Der Browser-Testserver
legte seine private Konfiguration im frischen State-Verzeichnis ab. Die Prüfung
gegen verlorenen Datenbankzustand verweigerte das korrekt. Der Test legt die
Konfiguration nun außerhalb des State-Roots exklusiv mit0600 an; alle vier echten
lokalen Chromium-Journeys bestehen, der Produktguard bleibt unverändert.

Der neue native Pakettest scheiterte bei Installation A, bevor Daten gesetzt
oder B aktiviert wurden. Das Artefakt enthält Exitcode2 und den Hash des inneren
Ansible-Logs, aber keine Aufgabenmeldung; die ursprüngliche Ursache ist noch
nicht belegt. Ein enger Nachlauf ergänzt deshalb begrenzte erlaubte Aufgaben- /
Fehlercodes und feste Dienstzustände vor dem Aufräumen, ohne beliebige Logs,
Konfigurationen, DSNs oder Schlüssel auszugeben.15 reine Installer-/Diagnosefälle
bestehen ohne Skip. Ein getrennt belegter späterer Token-Dateimodus im Testaufbau
ist auf Servicebesitz mit0600 korrigiert; das ist keine behauptete Startursache.

Der PostgreSQL-Job verweigerte zusätzlich den neuen Pakettest bereits in
setUpClass: Dem flachen Checkout fehlte der fest gepinnte A-Commit59c51c8b.
Native-Matrix und PostgreSQL beziehen deshalb nun die vollständige Git-Historie.
Der beobachtete Fehler war kein ausgeführter PG-Pakettest; seine eigentliche
Prüfung bleibt erst nach der neuen CI-Ausführung belegt.

Die CI prüft einen PR-Merge-Commit: dessen Baum entspricht exakt dem signierten
Branchstand, seine Commitidentität bleibt getrennt. Der Folgelauf muss die
ursprüngliche A-Installationsursache erst sichtbar machen und beheben, bevor
native Betriebsqualifikation behauptet wird. Der Ledger führt jetzt407
Definitionen; alle210 Gegenstände behalten ihren Abnahmestatus.

## Vorangegangener Anschluss: Arbeitsmodell- und Architekturergebnisse aufnehmen

Der vor diesem Anschluss vollständig qualifizierte, signierte und gepushte
Lieferstand war `235cf930` (GCR209): identisches signiertes Testpaket mit59 Mac- und59 Linux-VM-
Fällen ohne Fehler oder Skips, alle elf angefragten Hosted-Workflowbereiche und
zwei zusätzliche Workflows erfolgreich. Originalnachweise sind getrennt dauerhaft
gesichert. Das ist eine abgegrenzte Testqualifikation; Gesamtgoal und Betriebs-
abnahme bleiben offen. [Draft PR450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
führt den aktuellen revisionsgebundenen Liefernachweis.

Auf demselben Branch `feat/axiom-v2.1` erweitert
[GCR-2026-210](../../governance/change-requests/GCR-2026-210-v2.1-manual-domain-result-intake.md)
jetzt den gemeinsamen manuellen Aufnahmedienst um46 Arbeitskontrollen sowie
vier Architekturgates mit vier beziehungsweise elf Anforderungsmarkern.
Die Aufträge, Quittungen, Konflikte, Historie und Wiederherstellung nutzen
dieselben Dienste. Das alte16-Profil bleibt erhalten; Marker werden weiterhin
nicht individuell bewertet. Es entstehen keine neue Trust-Stufe, offizielle
Latest-Auswahl, Quellenfreigabe, Datenbankmigration oder Blocking-Regel.

Die Quellqualifikation dieses Anschlusses ist getrennt von der signierten
Paketlieferung dokumentiert. Neue reine8 und Runtime12 sowie alte6/16 Fälle bestehen ohne Skip;
Frontend49 mit Typprüfung/Build sowie signierte SQLite7/PG1 ebenfalls. Die
vollständige API besteht152 Fälle ohne Skip in390,195 Sekunden bei identischen
2324 Quellen und Modi. Echte ASGI-Daten aller drei neuen Profile, eines zusätzlichen
Policy-only-Falls und des alten16-Profils bestehen den tatsächlichen TypeScript-
Leser und die React-Ansicht:92 Kontrollzeilen, acht Gates und15 unbewertete Marker
sowie separat16 alte Kontrollzeilen; acht Negativprüfungen. Auch die tatsächliche
CLI und ein separater Worker bewahren das Original bei erneuter Aufnahme. Jeder
Nachweis behält seinen Umfang; Browser-Unternehmens-OIDC ist damit nicht belegt.
Ursprüngliche Fixture-/Setupfehler bleiben separat erhalten. Der Funktionsnachweis
führt315 Definitionen ohne Ausführungs- oder Abnahmebehauptung. Alle elf Schritte
der Pflichtfolge bestehen;1210 Fälle mit sechs bestehenden Skips in186,942 Sekunden.
24 erzeugte Metadatendeltas sind frisch unabhängig geprüft und nach expliziter
Koordinatorentscheidung exakt zurückgelegt; alle2325 Dateien und Modi stimmen
mit dem erfassten Vorzustand überein. Classifier-Exit2 und Rohdaten bleiben erhalten.
Drei echte Paket-/Quellidentitäts-/Prozessprüfungen bestehen ohne Skip.
Abschlussreview, Signatur/Push und neue Mac-/Linux-/Hosted-Paketqualifikation werden
im Integrations-PR als eigene revisionsgebundene Liefernachweise geführt.
Alle210 Inventargegenstände behalten ihren bisherigen Abnahmestatus. Produktions-OSCAL bleibt getrennt.

## Vorangegangener Anschluss: native manuelle Bewertung dauerhaft aufnehmen

[GCR-2026-209](../../governance/change-requests/GCR-2026-209-v2.1-native-manual-result-intake.md)
verbindet den tatsächlichen nativen DevSecOps-Bericht der freigegebenen L1-Baseline
mit einem verschlüsselten fachlichen Datensatz, getrennten lokalen Versuchen und
Konflikten sowie einem geschützten Verlauf im Control Center. Das zunächst feste
manuelle Profil bewahrt alle16 Ergebnisse und das ursprüngliche Gesamturteil.
Es bestätigt weder Producerherkunft noch offiziellen Latest-Stand oder Freigabe.
Andere native Profile und die noch fehlenden fachlichen Übergänge bleiben offen.

Die spezialisierte Mannschaft implementiert auf demselben Integrationsbranch.
Aktuell bestehen16 Laufzeitfälle,31 Belegspeicherfälle, sieben signierte
SQLite-Restorefälle, ein echter PostgreSQL-Restore und drei Paket-/Git-/Collector-/
Prozessprüfungen ohne Skip. Alle44 Frontendtests und der Build bestehen. Die
vollständige aktuelle API besteht148 Fälle ohne Skip in394,793 Sekunden;
alle2316 erfassten Quelldateien und Modi bleiben unverändert. Echte OPA-/Berichts-/
Aufnahme-/Redelivery-/HTTP-Daten bestehen anschließend im tatsächlichen
TypeScript-Leser und der montierten React-Ansicht drei Positiv- und fünf
Negativprüfungen mit16 exakten Ergebniszeilen. Dieser Transportfixture-Nachweis
ist weder ein realer Unternehmens-IdP noch eine Linux-Installationsabnahme.

Drei echte fachliche Fehler sind mit identischen Gegenversuchen korrigiert:
Policybefunde trotz16 bestandenen Kontrollen, Verlust einer bereits zugesicherten
Datensatzquittung und ein vollständiger FINISHED-Speicherzustand vor anschließendem
Jobfehler. Eine verlorene zugesicherte Quittung wird nicht still neu angelegt.
FINISHED bindet jetzt ausdrücklich den tatsächlichen Originaldatensatz; ein
fehlgeschlagener Job bleibt fehlgeschlagen und außerhalb erfolgreicher Historie.
Die ursprünglichen Fehlerläufe bleiben erhalten. Die erste Pflichtfolge bestand
alle elf Schritte und1202 Tests mit sechs bestehenden Skips;24 reine erzeugte
Metadatendeltas wurden frisch unabhängig geprüft und exakt zurückgelegt.
Die spätere abschließende Pflichtfolge besteht1202 Fälle mit sechs bestehenden
Skips. Der signierte und gepushte Stand235cf930 besteht59 Mac- und59 Linux-VM-
Fälle ohne Skip sowie alle13 Hosted-Workflowbereiche; der revisionsgebundene
Abschlussreview ist vollständig. Diese Nachweise gelten für235. Ein laufender neuer
Intakeauftrag bleibt zunächst ausdrücklich von Queue-Backup/Wiederaufnahme ausgeschlossen.

Der vollständig qualifizierte, signierte und gepushte Vorgänger von235 ist
`9002d0fe` (GCR208): identisches signiertes Paket mit13 Mac- und13 Linux-VM-Fällen
jeweils ohne Skip sowie alle elf Hosted-Workflowbereiche erfolgreich. Die
Originalnachweise sind getrennt dauerhaft gesichert. Diese Qualifikation gilt
für9002 und wird nicht auf die aktuellen Arbeitsbytes übertragen. Alle210
Inventargegenstände bleiben ohne funktionale Gesamtannahme. Reale benötigte
Integrationen, vollständige fachliche Parität, Betriebsabnahme und menschliche
Freigaben bleiben Teil des aktiven Gesamtgoals; Produktions-OSCAL ist getrennt.

## Vorangegangener Anschluss: ältere gespeicherte Vorschläge auffinden

Auf `feat/axiom-v2.1` ergänzt
[GCR-2026-208](../../governance/change-requests/GCR-2026-208-v2.1-retained-proposal-discovery.md)
eine repositorygebundene Suche über gespeicherte erfolgreiche Vorschlagsbezüge.
Ein tatsächlicher nativer Bericht bleibt nach101 späteren echten Jobs auffindbar,
obwohl die generische letzte100-Liste ihn nicht mehr enthält. Auswahl und Anzeige
nutzen anschließend die bestehenden starken Job-/Berichtsleser. Metadaten allein
klassifizieren keinen nativen Bericht und bestätigen weder vollständige Historie
noch offiziellen Latest-Stand. Cursor, Lookahead und gleiche Zeitstempel werden
authentifiziert; Body-/Receiptprüfungen erfolgen erst bei konkreter Auswahl.

Der gemeinsame Leser, strikte DTO, geschützte API und tatsächliche RuntimeView
sind implementiert. Acht SQLite-, vier API-, fünf echte PostgreSQL- und alle41 Frontendfälle sowie
der Build bestehen ohne Skip. Die echte Python-zu-TypeScript/React-Kette besteht
drei Positiv- und fünf Negativprüfungen und zeigt exakt16 gespeicherte Controls.
Die fünf PostgreSQL-Fälle sind zusätzlich im bestehenden Hosted-Job angeschlossen.
Die abschließende Pflichtsuite besteht1196 Fälle mit sechs bestehenden Skips
in179,307 Sekunden; die vollständige API besteht144 Fälle ohne Skip in382,644
Sekunden. Beide Quellenkarten blieben jeweils unverändert.24 reine erzeugte
Metadatendeltas wurden frisch unabhängig geprüft und exakt zurückgelegt; der
ursprüngliche Classifier-Exit2 bleibt erhalten. Danach ergänzten ausschließlich
zwei Testdateien die vier gezielten OPA-Voraussetzungen: mit OPA laufen alle
Berichtsfälle, ohne OPA bleiben nur diese explizit übersprungen. Produktcode und
Fixtureklasse blieben dabei unverändert; aktuelle fokussierte und vollständige
API-Nachläufe bestehen. Signatur, Push und installierte Lieferung bleiben eigene
Liefernachweise. Ein real reproduzierter
UI-Fehler beim Zurückwechseln in ein vorheriges Repository ist mit identischer
Regression korrigiert. Alle210 Inventargegenstände bleiben unaccepted.

Der spätere signierte und gepushte GCR208-Stand `9002d0fe` besteht13 installierte
Mac- und13 Linux-VM-Fälle ohne Skip und alle elf Hosted-Workflowbereiche.
Die getrennten dauerhaften Originalnachweise und aktuellen Revisionsbezüge führt
[Draft-PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
Diese Nachweise gelten ausschließlich für9002. Die GCR209-Arbeitsbytes übernehmen
keine Qualifikation ihres Vorgängers. Gesamtgoal und Betriebsabnahme bleiben offen.

## Vorangegangener Anschluss: Quellenreview mit tatsächlichem GRQ-/DCR-Kontext

Auf demselben Branch `feat/axiom-v2.1` entsteht die aktuelle lesende
Entscheidungshilfe aus zwei tatsächlich aufgenommenen Originalen, ihrem Vergleich
und dem getrennten Review.
[GCR-2026-207](../../governance/change-requests/GCR-2026-207-v2.1-source-case-support.md)
verbindet echte aktive GRQ-Klassifizierungen und die exakte registrierte
Versions-/Bytezuordnung mit den vorhandenen DCR-Kernen. Die tatsächliche
Control-Center-Ansicht zeigt beide Versionen, alle analysierten Deltaseiten und
ausgeführte DCR-Regeln oder einen ausdrücklichen Nichtausführungsgrund.

Der Kontext wird aktuell beobachtet und erneut geprüft; es entsteht kein
historisch eingefrorenes Dossier. Quellenfreigabe, formaler GRQ-Fall und Aktivierung
werden nicht ausgeführt. Eine fehlende saubere Git-Revision bleibt null und kann
nicht durch Paketmetadaten ersetzt werden. Die bestehende formal geregelte
Operatorstrecke bleibt verfügbar. Implementierung, fokussierte Nachweise und
vollständige revisionsgebundene Lieferqualifikation bleiben getrennt.

Sechs reine, zehn Kontext-, fünf Reader- und drei authentifizierte API-Fälle
bestehen ohne Skip; Frontend38 und Build ebenfalls. Sechs reale Pythonketten
werden vom tatsächlichen TypeScript-Validator mit34 Negativabweisungen geprüft.
Vier unabhängig gefundene Fehler sind mit tatsächlichen Vorher-/Nachherbelegen
korrigiert. Der beschreibende Funktionsnachweis führt198 Testdefinitionen für
dieselben210 Gegenstände, weiterhin ohne funktionale Abnahmeerhöhung.
Die endgültige aktuelle API besteht140 Fälle ohne Skip in376,011 Sekunden.
Alle elf Bootstrap-/Generator-/Demo-/Validierungsschritte bestehen; die
Pflichtsuite besteht1196 Fälle mit sechs bestehenden Skips in169,674 Sekunden.
24 reine Metadatenänderungen wurden frisch unabhängig geprüft und exakt
zurückgelegt; alle2294 erfassten Dateien und Modi sind danach identisch mit dem
unmittelbaren Vorlauf. Der ursprüngliche Classifier-Exit2 bleibt erhalten.
Der abschließende Statusnachtrag verändert ausschließlich diesen Nachweis und
die GCR-Beschreibung. Der spätere signierte und gepushte GCR207-Stand `771e3adf` besteht zudem
25 installierte Mac- und25 Linux-Fälle; aktuelle Hosted-Ergebnisse führt der PR.

Der signierte und gepushte Stand `7dc8193e` vor diesem Anschluss hat die lokale
API-/Pflichtvalidierung und37 installierte Mac-Fälle bestanden. Seine identische
Linux-Paketprüfung besteht ebenfalls37 Fälle ohne Skip; alle elf eindeutigen
Hosted-Workflowbereiche sind erfolgreich. Diese Nachweise gehören ausschließlich
zu7dc. Ihre revisionsgebundenen Originalbelege führt weiterhin der eine
[Draft-PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
Der Vorgänger `2aa7201a` hat Mac34, Linux34 und alle zehn damaligen Hostedbereiche
bestanden. Kein Ergebnis wird auf die neuen Arbeitsdateien übertragen. Das
Gesamtgoal und die fachliche Betriebsabnahme bleiben offen.

## Vorangegangener Anschluss: gespeicherte native Ergebnisse im Control Center

Auf demselben Branch `feat/axiom-v2.1` entsteht jetzt die geschützte lesende
Ergebnisansicht aus tatsächlich abgeschlossenen nativen Berichten.
[GCR-2026-206](../../governance/change-requests/GCR-2026-206-v2.1-native-result-view-consumer.md)
verbindet den gemeinsamen Ergebnisprojektor und einen expliziten Report-ID-Leseport
mit dem vorhandenen installierten Control Center. Angezeigt werden alle16/46
Controlentscheidungen, vier Architekturgates mit Maßnahmen und Hinweisen oder16
technische und16 Assurancezeilen. Quellen, Ergebniswahl und Trust behalten ihren
aufgezeichneten Umfang. Keine neue Ergebnisfreigabe wird verlangt.

Die gespeicherten Berichtjobs bleiben die dauerhafte Quelle. Dieser Anschluss
benötigt keine neue Ergebnistabelle oder Zustandsmigration und erzeugt keine
vollständige Historie, Replayaufnahme oder offizielle Latest-Aussage. Es gibt
keinen100-Job-Bodyscan und keine öffentliche Statusdatei. Native opaque
Repositoryidentität bleibt von einem Anzeigenamen oder Pfad getrennt.

Der Frontendbuild,35 Fälle und beide bestehenden DOM-Integrationen bestehen,
einschließlich tatsächlicher Darstellung aller Fachprofile und Schutz vor alten
Sitzungsantworten. Sechs DTO-, sechs Reader-,17 Viewer- und drei authentifizierte
API-Fälle bestehen ebenfalls ohne Skip. Der ursprüngliche DOM-Fixturefehler bleibt
dokumentiert. Ein unabhängig gefundener UI-Bindungsfehler ist mit echtem
Vorher-Fehlversuch und identischer bestandener Regression korrigiert: Inhalt,
Repositoryidentität und echte Prüfsummen werden mit dem ausgewählten gespeicherten
Bericht abgeglichen. Der Funktionsnachweis enthält174 Definitionen für dieselben
210 Gegenstände, ohne Abnahmeerhöhung. Die vollständige API besteht137 Fälle ohne
Skip; die gepinnte Pflichtvalidierung besteht1190 Fälle mit sechs bestehenden
Skips. Alle elf Bootstrap-/Generator-/Demo-/Validierungsschritte waren erfolgreich.
24 reine Metadatenänderungen wurden frisch unabhängig geprüft und exakt
zurückgesetzt; der ursprüngliche Klassifikator-Exit2 bleibt erhalten. Zur Lieferung
gehören außerdem Abschlussreview, Signatur und revisionsgebundene installierte
Mac-/Linux-Prüfung. Deren aktuellen Stand führt der Integrations-PR.

Der signierte und gepushte Vorgänger `2aa7201a` ist lokal und mit34 installierten
Mac-Fällen geprüft. Dessen getrennte identische Linux-Paketprüfung und neue
Hosted-CI liefen beim Beginn dieses Anschlusses noch; ihre späteren Ergebnisse
gehören ausschließlich zum Vorgänger. Aktuelle revisionsgebundene Lieferbelege
führt weiterhin der eine
[Draft-PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).
Das Gesamtgoal bleibt aktiv und unvollständig.

## Vorangegangener Anschluss: allgemeine DevSecOps-/Architekturberichte

Alle Produkt- und Featurearbeiten werden auf `feat/axiom-v2.1` als AXIOM V2.1
zusammengeführt. Signierter, gepushter und vollständig paketqualifizierter
Vorgänger dieses Berichtsanschlusses ist
`20434a5990c5c8fa2aa0e25cfd0bf1d05154c735`.
[Draft-PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450)
führt die revisionsgebundenen Liefer- und Reviewnachweise. Der neue Anschluss
allgemeiner Berichte ist implementiert und lokal geprüft. Zur Lieferabnahme
gehören außerdem Pflichtvalidierung, Signatur und exakte Mac-/Linux-Paketprüfung;
deren aktuelle revisionsgebundene Ergebnisse führt der PR.

Die vollständige fachliche Bestandsprüfung erfasst weiterhin alle210
Inventargegenstände:22 Funktionsbereiche,135 Einstiegspunkte,37 CI-Definitionen
und16 Betriebsabläufe. Drei getrennte Agentenprüfungen deckten zusammen diese
210 Gegenstände ab; sechs Funktionsbereiche überlappen zwischen den Perspektiven.
Retainierte V1-Operatorwege zählen dort, wo sie die erforderliche Wirkung erfüllen.
Ein zusätzlicher Runtime-Endpunkt oder eine CLI-Kopie ist kein Selbstzweck.

Der nächste echte Anschluss ergänzt vollständige interne Berichte und redigierte
öffentliche Vorschlagsdateien für die bereits laufende allgemeine
`assess_evidence`-Bewertung. Das ausgewählte freigegebene L1- oder aktuelle
Repository-Modell behält seine16/46 Controlentscheidungen beziehungsweise vier
Architekturgates mit Remediation und Hinweisen. Der Bericht erteilt keine neue
Vertrauensstufe oder fachliche Abnahme.
[GCR-2026-205](../../governance/change-requests/GCR-2026-205-v2.1-general-domain-report-delivery.md)
beschreibt Profil, echte Parent-/Eingangsbelegbindung und Grenzen.

Weitere offene Anschlüsse sind die berechtigungsgebundene native Ergebnisaufnahme,
die versionierte Quellen-/GRQ-/DCR-/Finding-Brücke, der Collector-Lebenszyklus,
kontrollierte kompatible Paket-/Zustandsübergänge und unabhängig gebundene
Attestation-/Replaybelege. Reale benötigte Integrationen und menschliche
Quellen-, Betriebs- und Releaseentscheidungen bleiben getrennte Abnahmebedingungen.
Produktions-OSCAL bleibt ein Folgeauftrag. Kein Abnahmestatus wird erhöht.

## Lokale Prüfung des allgemeinen Berichtsanschlusses

| Prüfung | Aktueller tatsächlicher Umfang |
| --- | --- |
| Vollständige native Runtime |546 Fälle, ein Plattformskip; echte PostgreSQL-Fälle konfiguriert und ausgeführt |
| Vollständige Control-Center-API |134 Fälle, keine Skips; gepinntes OPA konfiguriert |
| Frontend |32 Fälle, Build und beide DOM-Integrationen |
| Allgemeine Fachprofile |Alle vier Domain-/Modellkombinationen; vollständige16/46 Controlzeilen beziehungsweise vier Gates mit privaten Details und redigierten öffentlichen Dateien |
| Neuer SQLite-/PostgreSQL-Rundlauf |Neun SQLitefälle und ein tatsächlicher PostgreSQL-Matrixfall für alle vier Profile, Original-/Archivbezug, unabhängige Freigabe und signierter Fresh-Restore |
| Historische Repository-Umbenennung |Identische private Probe mit zwei echten Parentarten: vorher zwei Fehler, nach Korrektur zwei bestandene Fälle; dauerhafte Regression erhält aktuelle Publikationsgrenzen |

Runtime und API hielten jeweils2.272 erfasste Projektdateien und ihre Modi
unverändert. Dieser Statusnachtrag folgt den Läufen und verändert ausschließlich
zwei Dokumente. Die erste SQLiteprüfung bleibt fehlgeschlagen: Ein ungefilterter
Testanbieter lieferte fremde Drafts zurück; ein Altformat-Test verwendete ein
ungeeignetes Originalspeicherverzeichnis. Beide Fixturekorrekturen behalten die
Produktgrenzen. Der getrennt nachgewiesene Produktfehler bei historischen
Repositorypfaden ist behoben; derselbe Vorher-/Nachher-Test belegt die Wirkung.

157 konkrete Nachweisdefinitionen beziehen sich weiterhin auf alle210
Gegenstände, ohne Abnahmeerhöhung. Die neuen34 installierten Paketfälle sind
vorbereitet und ihre privaten Prüfhelfer unabhängig geprüft. Ihre Ausführung an
einem konkreten signierten Commit und die Ergebnisse gehören zum Liefernachweis
im PR. Commitreife setzt zusätzlich die gepinnten Repositorypflichtprüfungen und
den endgültigen revisionsgebundenen Review voraus.

## Qualifizierte Lieferung20434: native L1-Berichte und Candidate-Publikation

[GCR-2026-204](../../governance/change-requests/GCR-2026-204-v2.1-native-assessment-report-candidates.md)
verbindet echte abgeschlossene Mess-/Consolidated-Parents mit vollständigen
internen JSON-/Textberichten und einer getrennten öffentlichen Projektion
mit16 technischen und16 Assurancezeilen. Der bestehende Vorschlags-/Freigabeweg
liefert ausschließlich die begrenzten öffentlichen Dateien als geprüften Draft.

| Prüfung | Tatsächlicher Umfang an20434 |
| --- | --- |
| Native Runtime |523 Tests, ein Linux-ACL-Skip auf Mac; konfigurierte reale PostgreSQL-Fälle ausgeführt |
| Control-Center-API |131 Tests, keine Skips; gepinntes OPA konfiguriert |
| Frontend |31 Tests, Build und beide DOM-Integrationen |
| Pflichtvalidierung |1.182 Tests, sechs bestehende Skips; erfolgreicher gepinnter Gesamtlauf |
| Neue PostgreSQL-Berichtskette |105 Mess-/14 Staging-/Compose-Originale mit24MiB-Streamoriginal, vollständige Berichte, unabhängige Freigabe und Draft; signierter Fresh-Restore erhält29 Jobs/Ereignisse/Receipts und Artefaktbytes |
| Readonly-Originalport |27 Storefälle inklusive exaktem32MiB-Read und Tag-/Digest-/Inode-/Limit-/Abbruchnegativen |
| Installiertes Mac-Paket |Frisch aus dem exakten signierten Commit;22 Fälle ohne Fehler oder Skip; Signatur,1.668 Manifestdateien und Quellbindungen unverändert |
| Dasselbe Paket auf realer Linux-VM |22 Fälle ohne Fehler oder Skip; kein Linux-Neubau; Paket und tatsächliche Import-/Quellbindungen unverändert |
| Hosted CI |Zehn Workflowbereiche erfolgreich; Runtime acht und VM-Installation zwei erfolgreiche Jobs, ohne Retry |
| Review |Revisionsgebundene Spezialistenprüfung und Repo-Steward-Synthese; keine menschliche Genehmigung behauptet |

Die vier Hosted-Runtime-Matrixjobs führten jeweils523 Runtime- und131 API-Fälle
aus; Umgebungsskips behalten ihren eigenen Scope. Der separate PostgreSQL-Job
führte die konfigurierten Datenbankfälle tatsächlich aus. Die Framework-VM-
Installation ist kein Nachweis für einen aktuellen ha-CPsWMS-Produktionsbetrieb.

Die lokalen Runtime-/API-Läufe hielten jeweils2.263 erfasste Projektdateien
unverändert; spätere Status- und Testbeobachteränderungen sind separat gebunden.
Der ursprüngliche523er-Fehlversuch bleibt fehlgeschlagen erhalten. Auch der erste
Mac-Paketversuch bleibt fehlgeschlagen: Seine22 Tests bestanden, danach wies
der Testbeobachter unvollständig erfasste Workerthread-Aufrufe zurück. Ein
gezielt geprüfter Threadbeobachter und ein vollständig frischer22er-Mac-Lauf
schlossen die Qualifikation. Der Linuxlauf verwendete genau dessen Paket.

Die Pflichtvalidierung erzeugte20 ausschließlich metadatenbezogene Änderungen.
Der ursprüngliche Klassifikator wies drei davon zurück; unabhängige vollständige
Dateivergleiche und eine explizit gebundene Wiederherstellung erhalten diesen
Fehlversuch und belegen den unveränderten Dateisatz einschließlich Modi.
Die24 geschützten Pilotdateien und201 freigegebenen Dateien blieben erhalten;
die elf Nutzeränderungen im ursprünglichen Checkout wurden nicht verändert.

Der Funktionsnachweis enthält131 Testdefinitionen für dieselben210 Gegenstände:
172 teilweise zugeordnet,38 ausstehend und keine Produktabnahme. Diese Zahlen
sind keine Fertigstellungsquote. Vollständiges Goal und Betriebsabnahme bleiben offen.

## Qualifizierte Lieferung f8e: Consolidated L1, Staging und Queue-Recovery

`assess_consolidated` verbindet einen abgeschlossenen Messjob mit13
Staging-Originalen und einem Compose-Original. Er erhält den Messparent und
erzeugt getrennte16 technische Bewertungen und16 Assurancezeilen.
[GCR-2026-202](../../governance/change-requests/GCR-2026-202-v2.1-consolidated-staging-assurance.md)
beschreibt Herkunft und Grenzen. Historische Rohdatenkalibrierung, synthetische
Providerprüfungen und aktuelle reale Consumerabnahme bleiben getrennt.

`queue-v1` erhält wartende Jobs, Ereignisse und unveröffentlichte Originale in
einem signierten verschlüsselten Checkpoint. Der frische Restore bleibt bis zur
inventargebundenen Wiederaufnahme gesperrt. Die verfügbare, exklusiv gesperrte
Quelle wird vor Zielzulassung stillgelegt; alte Änderungsfreigaben werden
widerrufen. Neue unabhängige Prüfungen, gehaltene Quellenentscheidungen und
unbekannte Ergebnisse behalten ihre Regeln.
[GCR-2026-203](../../governance/change-requests/GCR-2026-203-v2.1-controlled-queued-work-recovery.md)
führt diesen begrenzten Pfad mit demselben Paket und verfügbarer Quelle ab.

| Prüfung | Tatsächlicher Umfang an f8e |
| --- | --- |
| Repositoryvalidierung | 1.182 Tests, sechs bestehende Skips am96-Definitionen-Buchhaltungsstand;100-Definitionen-/Statusdelta getrennt geschlossen |
| Native Runtime | 495 Tests einschließlich konfigurierter echter PostgreSQL-Fälle; ein Linux-ACL-Skip auf Mac |
| Control-Center-API | 128 Tests, keine Skips |
| Frontend | Frische27 Tests, Build und beide DOM-Integrationen |
| PostgreSQL-Consolidated | 105 Mess- und14 Staging-/Compose-Originale,16+16 Ergebnisse, signierter Fresh-Restore mit unveränderten27 Jobs/Ereignissen |
| 2-GiB-Queue-Rundlauf | SQLite, signierter Checkpoint, Fresh-Restore, Resume, tatsächlicher Worker und vollständiger Größen-/SHA512-Abgleich; rund64MiB maximale RSS |
| Installiertes Mac-Paket | Frisch aus dem exakten signierten Commit gebaut;19/19 Fälle ohne Skip, unveränderte Signatur/Manifest/Quellbindungen |
| Dasselbe Paket auf realer Linux-VM |19/19 Fälle ohne Skip; kein Linux-Neubau, unveränderte Paketintegrität und ausschließlich installierte Runtimeimporte |
| Review | Acht zutreffend bezeichnete Perspektiven,22 behobene Befunde, kein offener Befund; keine menschliche Genehmigung behauptet |

Die vollständigen lokalen API-/Runtime-Läufe hielten jeweils2.055 Paket-/
Testdateien unverändert. Der reine Statusnachtrag wurde anschließend getrennt
geprüft. Alle frühen Fehler und ihre konkreten Korrekturen bleiben erhalten.
Die erste VM-Transportvorprüfung wies zusätzliche macOS-Metadaten zurück;
das unveränderte Originalpaket wurde sauber übertragen und vollständig geprüft.

Remote-Branch, Git-PR-Ref und GitHub-API stimmen auf f8e überein; die ältere
2b/PRc1-Abweichung ist behoben. Zehn aktuelle Hosted-Läufe gehören zu diesem Head.
Beide Governance-CIs, Control Center, Securitychecks, Consumer-Guard und der
separate VM-Installationsablauf bestehen. Der Consumer-Guard hat seinen echten
Providerpfad ausgeführt; der ältereHTTP401 ist historisch. Eine Tokenänderung oder
nicht erteilte menschliche Zustimmung wird daraus nicht abgeleitet.

Der Runtime-Lauf `48612082884` besteht nach dem gezielten Mac/Python3.12-Retry.
Dieser tatsächlich neu ausgeführte Job `149416052125` bekam einen Runner und
bestand. Die anderen sieben Ergebnisse stammen aus dem ursprünglichen Versuch;
sie sind keine sieben erneuten Ausführungen. Der erste kapazitätsbedingte Abbruch
und der zunächst wegen noch laufendem Workflow abgewiesene Retry bleiben historisch. Der separate VM-Lauf `48612082741` besteht beide Jobs mit
Installation, Idempotenz, Update, Fehleraktivierung, Rollback und weiteren
getrennt protokollierten Prüfungen. Hosted-Umgebungsskips behalten ihren Scope;
sie werden nicht mit den konfigurierten lokalen PostgreSQL-/API-Prüfungen gleichgesetzt.

Der letzte qualifizierte Funktionsnachweis enthält100 Testdefinitionen für210
Inventargegenstände, ohne Produktabnahme. Nächste tatsächliche Anschlüsse sind
vollständige native Berichtszustellung/Candidate-Publikation, unabhängig gebundene
Attestation-/Producer-/Replaybelege und die versionierte Finding-Lifecycle-Bridge.
Reale benötigte Integrationen, vollständiger kontrollierter Betrieb und menschliche
Entscheidungen bleiben Teil des Gesamtgoals. Vorhandene geeignete Operator-/CI-Wege
benötigen keine bloße Runtimekopie. Produktions-OSCAL bleibt ein Folgeauftrag.

## Vorangegangener Streaming-Integrationsschritt am 10. Dezember

Die damalige signierte, gepushte Lieferung war `2275c633`. Dafür sind im
nativen Lauf `48527029345` alle acht Jobs und im separaten VM-Lauf `48527029354`
beide Jobs bestanden. Diese VM-Belege gehören zu dieser Revision; die neue
nachfolgende Änderung benötigt ihre eigenen Paket-/CI-Belege. PR #450 bleibt
auf dem gemeinsamen Branch ein Draft.

Der aktuelle Kandidat verbindet versionierte Streaming-Originale, exakte
SCM-Commit-/Blobaufnahme, getrennte tatsächliche CI-Lauffakten, große geprüfte
CI-Archive und die gemeinsame 94-/105-Rollen-Messbewertung. Signierter
HTTP-Zugriff über echte lokale TLS-Provider, getrennte Workerprozesse, alle
105 Rollen mit einem tatsächlichen 24-MiB-Dockerlayer, 16 technische Ergebnisse,
16 Assurancezeilen sowie signierter vollständiger Freshrestore sind geprüft.
Die Providerinhalte sind dabei explizite Fixtures, keine Live-ha-/Enterpriseabnahme.

Eine separate Kapazitätskette mit tatsächlich geschriebenem synthetischem
2-GiB-Docker-Save-TAR und V1-Config-/Layerhashprüfung bestand über den eingebauten
GitLab-Adapter, einen realen PostgreSQL-Worker und
Post-Publication-Crash/Retry bis zum signierten 4-GiB-Snapshot und frischen
PostgreSQL-Restore. Drei Receipts blieben beim Retry identisch; maximale
Speichernutzung im isolierten Lauf rund 67 MiB. Ein Docker-Import oder echter
Producer-/Scannerlauf wird daraus nicht abgeleitet. Diese Einzelimage-Probe und der
vollständige 105er-Test sind unterschiedliche Nachweise. Der zunächst im großen
Lauf entdeckte ZIP64-Parserfehler bleibt als fehlgeschlagener historischer Lauf
erhalten; der korrigierte große Frischlauf ist bestanden.

Die Gesamt-API-Suite besteht mit 122 Fällen und die native Suite mit 438 Fällen
(auf Mac ein Linux-ACL-Skip). Beide enthalten aktuelle Sourcebindungen; alle
benötigten isolierten PostgreSQL-Tests wurden ausgeführt. Frontend: 26 Tests,
Build und beide DOM-Integrationen bestanden. Die gepinnte Repositoryvalidierung besteht mit 1.174 Fällen (sechs bestehende
Skips); das abschließend ergänzte Routing wurde zusätzlich mit acht Fällen geprüft.
Revisiongebundener Review und Prüfung eines frisch aus dem signierten Commit
gebauten Pakets gehören zur Lieferung; ihre Nachweise dürfen jeweils erst nach
der tatsächlichen Ausführung übernommen werden.

Uploadwiederaufnahme und auditiertes Verwerfen fertiger oder vor `finish`
abgestürzter neuer Inputs sind über tatsächliche HTTP-/CLI-/EX-Lease-Abläufe
geprüft. Historische Ergebnisse und publizierte Originale bleiben erhalten.
Unvollständige AXQ1-Altreservierungen ohne authentifizierbaren Owner werden
nicht automatisch einem Actor zugerechnet und bleiben eine explizite Altformatgrenze.
Quiescent Snapshots sind weiterhin terminal-only; Recovery wartender Jobs und
vollständige Update-/Migrations-/Betriebsabnahme bleiben Goal-Arbeit.

Zwei Implementierungsagenten bearbeiten disjunkte Dateien; ein separater
Reviewagent prüft die Grenzen. Der Koordinator verbindet API, CLI und Adapter.
Die Gesamtverantwortung und der vollständige Auftrag vom 4. Dezember bleiben
beim Koordinator. Die 210 Inventargegenstände sind jetzt 77 konkreten
Nachweisdefinitionen zugeordnet; alle Produktabnahmen bleiben offen.

## Liefernachweis und gezielte CI-Korrektur

Der Ausbau wurde als `c1a59dec` signiert und auf `feat/axiom-v2.1` gepusht.
Das frisch aus diesem Commit gebaute Mac-Paket besteht alle 13 installierten
HTTP-/CLI-/Messabläufe, inklusive 105 Originalrollen, echter lokaler TLS-Provider,
getrennter Worker und signiertem Freshrestore. Paketintegrität und tatsächliche
Quellbindungen blieben unverändert. Ein früherer Sandboxversuch mit zwei
Loopback-Bindfehlern bleibt getrennt als Infrastrukturfehler erhalten.

Der neue native CI-Lauf `48555148142` entdeckte eine Auswahlrace in der
GitHub-Artefaktqualifikation: Ein bereits sichtbares Artefakt kann aus einem noch
laufenden Quelljob stammen. [GCR-2026-201](../../governance/change-requests/GCR-2026-201-v2.1-ci-metadata-fixture-selection.md)
führt die begrenzte Auswahl tatsächlich abgeschlossener Quellen und konkrete
Regressionen. Dieser fehlgeschlagene Lauf wird nicht durch ältere grüne Läufe
ersetzt. Der unabhängige Lifecycle-Guard meldet zusätzlich HTTP401 für einen
Zugang; dieser Zustand benötigt eine separate Zugangsklärung.

Der branchgebundene PR bleibt Draft; neue Paket-/CI-/VM-Ergebnisse werden erst
nach tatsächlicher Ausführung und mit ihrer eigenen Revision ausgewiesen.
Alle 210 Produktabnahmen, erforderliche reale Integrationen, Governance-/Betriebs-
und Recoveryabschlüsse bleiben Bestandteile des aktiven Gesamtgoals.

## Verbindlicher Auftrag

AXIOM V2.1 bis zur nachgewiesenen Fertigstellung auf dem gemeinsamen Branch
`feat/axiom-v2.1` entwickeln. Die ausdrückliche Präzisierung vom 4. Dezember
2026 bestimmt Architektur und funktionale Gleichwertigkeit. Für Lieferumfang
und Abnahme gilt ergänzend der [Beschluss vom 16. Dezember](#16-dezember-2026-lieferumfang-des-kernprodukts).
Die Bezeichnung V2.1
wurde am 8. Dezember ausdrücklich beauftragt. Sie ersetzt die aktuelle
Produkt-/Featurebezeichnung V2 für diese Fortsetzung; sie ist keine neue
Baseline-Version oder veröffentlichte Produktfreigabe.

Fachliche Gleichwertigkeit zu V1 bedeutet gleiche erforderliche Wirkung,
Regeln, Entscheidungen und Fehlerbehandlung an den vereinbarten Schnittstellen.
Gemeinsame Dienste und konsolidierte Abläufe dürfen mehrere alte Einstiegspunkte
ersetzen. Historische Dateinamen, CLI-Struktur, interne Reihenfolge und
Darstellungsbytes sind nur verbindlich, wenn ein konkreter Nutzungs-, Sicherheits-,
Integritäts- oder Schnittstellenvertrag davon abhängt. Bekannte Funktionsfehler
bleiben zu beheben; historische Nachweise werden nicht nachträglich umetikettiert.

## Architektur und Funktionsumfang

- Ein modularer, anbieterneutraler Kern trägt Fachlogik, Governance-Regeln,
  normalisierte Modelle, Evidenzprüfung und fachliche Abläufe.
- Git-Transport und SCM-Plattformoperationen haben unterscheidbare Verträge.
  Adapter kapseln Plattform-APIs, Authentisierung, Repository- und Reviewoperationen.
- CI/CD-Adapter kapseln Ereignisse, Pipeline-/Jobkontext sowie benötigte Lauf-,
  Ergebnis- und Artefaktschnittstellen. SCM- und CI-Anbieter können verschieden sein.
- Adapterfähigkeiten sind explizit und funktional an den Kern angeschlossen.
  Ein weiteres Backend muss ohne Anbieterzweige in der Fachlogik ergänzbar sein.
  Eine leere Adapterklasse oder ein synthetischer Test ersetzt keine reale Abnahme.
- Formatunabhängiger Source Intake bewahrt Quellenidentität, Version, Herkunft,
  Originalbytes, Fundstellen und Quellenentscheidungen. Dokumentenimport bleibt
  erhalten. Ein produktiver OSCAL-Importer und die Ablösung bestehender Quellen
  sind gesonderte Folgeaufträge; DSCB-Kennungen und Entscheidungen bleiben erhalten.

Die Inventare mit **22 Funktionsbereichen, 135 Einstiegspunkten, 37 CI-Definitionen
und 16 Betriebsabläufen** bleiben vollständige Such- und Zuordnungsgrundlage.
Jeder Gegenstand benötigt eine nachvollziehbare Zuordnung zu gemeinsamem Dienst,
Adapter und fachlichem Positiv-/Negativnachweis oder eine ausdrücklich beschlossene
Abgrenzung mit erhaltener Referenz-ID. Die Anzahl begründet keine Pflicht
zu entsprechend vielen getrennten Ersatzkommandos. Die vorhandenen 1.159
Originaltestfälle, eingefrorenen V1-/Consumer-Referenzen und historischen Ergebnisse
bleiben nutzbar. Auswahl und Ergänzung der Prüfungen folgen Vertrag und Risiko.

Die [Funktions-/Adapter-/Abnahmematrix](axiom-v2-functional-architecture-acceptance.md)
führt die 22 Bereiche und ihre Lücken. Die
[Runtime-Implementierung](axiom-v2-runtime-implementation.md) und der
[Plattformleitfaden](../guides/axiom-v2-runtime-platforms.md) beschreiben den
vorhandenen gemeinsamen Kern und die Betriebsgrenzen.

## Ein gemeinsamer Entwicklungsstand

| Gegenstand | Verbindliche Einordnung |
| --- | --- |
| Aktiver Integrationsbranch | `feat/axiom-v2.1` |
| Dauerhaftes Arbeitsverzeichnis | `/Users/joku/DevSpace/axiom-v2.1` |
| Produkt-/Featurebezeichnung | AXIOM V2.1; Paketversion `2.1.0-dev.0`, unveröffentlichter Entwicklungsstand |
| Exakter lokaler Quellstand | `git rev-parse HEAD`; offene Änderungen zusätzlich mit `git status --short` prüfen |
| Ausgangspunkt Runtime | `f421cb1f519fefbed869e9c91397ed57a436d082` |
| Enthaltener Adapterstand | `c103a2743d9ae90d70e576e67f432d0f317eedc1`, aus PR #449 einschließlich seiner Vorgänger |
| Eingebundene main-Historie | `7bddab2681723ba9762700fc8fd08db07e5bb286`; dieser Merge ändert den Adapter-Quellbaum nicht |
| OIDC und internes HTTPS | PR #447, Stand `baccb752bb537bb0f00f62f33c36605423a749fe`; auf diesem Branch integriert; gemeinsame Browser-/Rollen-/Sitzungsprüfung vorhanden, reale Zielabnahme offen |
| PR-Ziel | [#450](https://github.com/joku-dev/devsecops-governance-framework/pull/450), Draft von `feat/axiom-v2.1` nach `main` |
| Bisheriger Maintainer-Checkout | Bleibt auf `feat/axiom-v2-runtime`; enthält unveränderte lokale Nutzerarbeit, unter anderem Backup-Arbeit |
| Frühere V2-Branches und PRs | Historische Referenzen oder gezielte Funktionslieferanten; keine zusätzliche aktive V2.1-Entwicklungslinie |

Alle weiteren zum Goal gehörenden Änderungen werden auf diesem Branch konsolidiert.
PR-Titel, aktuelle Produkttexte und Featurebeschreibungen verwenden V2.1.
Technische API-/Schema-/Signaturversionen und historische Pfade werden nur bei
inhaltlichem Vertragsbedarf geändert. Die bestehenden Baselines `l1-baseline-v1.1.3`
und `architecture-baseline-l1-v0.1.0` erhalten durch die Produktkennung keine neue Version.

## Arbeitspakete und Abnahme

| Paket | Erforderliches Ergebnis | Aktueller Stand |
| --- | --- | --- |
| V2.1-01 Integration und Orientierung | Ein Branch, verbindliches Goal, sichtbare Kennung, zentrale Statusführung und reviewbarer PR | Branch, Goal und PR #450 eingerichtet; Runtime, CI-Beobachtung und OIDC/HTTPS zusammengeführt, gemeinsame Sitzung implementiert; reale Zielabnahme offen |
| V2.1-02 CI und Evidenz | Begrenzter Job-/Artefaktabruf, korrekte Subjektbindung und gemeinsame Evidenzprüfung | Lauf-/Job-/Artefaktadapter für GitHub/GitLab mit gemeinsamer Archivprüfung und verschlüsselter Evidenzaufnahme implementiert; reale Zielabnahme und vollständiger Herkunfts-/Kontextnachweis offen |
| V2.1-03 Fachliche Bewertung | Vollständige benötigte DevSecOps-/Architekturbewertung über gemeinsame Services | Gemeinsamer Fachbewertungsdienst für 16 freigegebene L1-/46 aktuelle Modellcontrols und vier Architektur-Gates mit V1-Vergleich/HTTP-Worker-Nachweisen implementiert; vollständige Mess-/Herkunfts-/Gesamtabnahme offen |
| V2.1-04 Quellen und Review | Dokumentenimport, Quellenänderung, Delta und menschlicher Review durchgängig verbunden | Originale, Text-/Dokumentenimport, gebundener Versionsvergleich und getrennte Review-Empfehlung implementiert; normative Owner-/Quellenentscheidung und Gesamtabnahme weiterhin separat offen |
| V2.1-05 Governance-Abläufe | Vollständige benötigte Lineage-, Ergebnis-, Trust-, Replay- und Finding-/Maßnahmenabläufe | Bestehende Werkzeuge erhalten; gemeinsame Integration und Abnahme offen |
| V2.1-06 Betrieb und Sicherheit | Signierte isolierte Mac-/Linux-Installation, Update, Migration, Backup/Restore, Wiederanlauf und erforderliche Transport-/Identitätssicherheit | Testsignierte Mac-Prüfung und native Ubuntu-24.04-Installation auf amd64/arm64 bestanden; quiescent Backup/Restore in frische SQLite-/PostgreSQL-Ziele implementiert und isoliert geprüft; Update/In-place-Recovery und endgültige Betriebsabnahme offen |
| V2.1-07 Reale Adapterziele | GitHub und GitHub Actions mit konkreten Versionen, tatsächlichem Runtimezugriff und Negativfällen qualifizieren | Reale Referenzabnahme offen. Unternehmens-IdP und weitere Anbieter folgen in V2.2. |
| V2.1-08 Gesamtlieferung | Alle 210 Referenzen einordnen, 202 Einträge im Kern fachlich nachweisen, Pflichtvalidierung und revisionsgebundene Reviews durchführen, Integrations-PR nach main liefern | Acht Einträge zurückgestellt. Zuordnung, Ausführung und Abnahme getrennt belegen. |

Ein vollständiger Pilotablauf vom Quellenimport bis zum sichtbaren Ergebnis ist
ein Zwischenziel. Er ersetzt die Abnahme aller vereinbarten Fähigkeiten nicht.
Vorhandene Liefer-, Kapazitäts-, Migrations- und Sicherheitsanforderungen bleiben
anhand ihres Bezugs zum funktionalen Ziel zu prüfen und nachzuweisen. Reale
Zugangs- oder Freigabeblocker werden je Kriterium mit fehlender Voraussetzung,
erledigtem unabhängigem Umfang und kleinstem nächsten Schritt ausgewiesen.
Ein Blocker erfüllt das betreffende Kriterium nicht.

## Nachweisgrenzen und nächste Schritte

Die bisherige Evidenz gehört zum jeweiligen Quellstand: `c103a274` bestand die
1.159 Basistests (6 Skips) und neun gehostete Workflows. Runtime (153 Fälle,
1 PostgreSQL-Skip), API (39 Fälle), Frontend (18 Fälle) und das frisch entpackte
Mac-Testpaket wurden beim ausführbaren Vorgänger `8f72bea8` geprüft; `c103a274`
ändert dazu nur GCR-Bezeichnung und Dokumentationslink. Das Paket nutzt einen
Testsignaturschlüssel. Diese Nachweise sind keine Abnahme neuer V2.1-Änderungen,
einer realen Anbieteranbindung oder des gesamten Produkts.

Der Integrationsstand `842346bb` ist signiert und in PR #450 veröffentlicht.
Er besteht die lokalen 1.159 Basistests (6 Skips), 156 Runtime-Tests (2 lokale
PostgreSQL-Skips), 70 API-Tests, 25 Frontend-Tests, beide DOM-Integrationen sowie
vier HTTPS-Chromium-Abläufe. Dieselben vier Browserabläufe bestanden aus dem
frisch entpackten ML-DSA-testsignierten Mac-Paket mit unveränderter Integrität.
Separate OIDC-/Caddy-Containerprüfungen einschließlich CA-Erhalt bestanden.

Im gehosteten PostgreSQL-Job scheiterte die neue Sitzungsprüfung zunächst am
fehlenden Modul-Importpfad, bevor sie die Datenbank erreichte. Die signierte CI-Korrektur `05f4fdfb` bestand den gehosteten Lauf
`48009957918` mit allen fünf Jobs (Mac/Ubuntu und echtem PostgreSQL); gegen den exakt gepinnten separaten PostgreSQL-Container
bestanden 45 Job-/Store-Fälle und beide SQLite-/PostgreSQL-Kapazitätsfälle ohne
Skip. Dieser Nachweis qualifiziert die Tests, nicht den neuen nativen Installer.

Der vorhandene Workflow **VM installation** prüft den bestehenden Deployment-/
Collector-Pfad auf einem wegwerfbaren Ubuntu-Host. Er nimmt die neue native
V2.1-Installation aus `infra/ansible/runtime.yml` nicht vollständig ab. Diese
Installation und ihre Betriebs-/Recoveryprüfung bleiben ausdrücklich offen;
die bestehende persönliche Ziel-VM wird nicht als Testmaschine verwendet.

1. Den gemeinsamen V2.1-Stand mit OIDC/HTTPS aktuell validieren, signiert
   committen und auf demselben Branch in Draft-PR #450 fortführen.
2. Gemeinsame Sitzung und tatsächliche Runtime-Arbeit sind in signierten
   Test-IdP-/HTTPS-Browserabläufen geprüft; installierte Pakete und reale
   Zielkombinationen bleiben jeweils anhand eigener Nachweise abzunehmen.
3. V2.1-02 bis V2.1-07 in kohärenten Schritten implementieren und qualifizieren.
4. Jede akzeptierte Änderung mit Quellstand, Prüfumfang und offenen Grenzen
   festhalten; aktuelle Branch-/PR-Zuordnung an dieser Stelle fortführen.
5. V2.1-08 vollständig nachweisen und die erforderliche menschliche Abnahme
   getrennt einholen. Ein Merge oder ein bestandener Teiltest beendet das Goal nicht.

## Native Linux-Qualifizierung

[GCR-2026-192](../../governance/change-requests/GCR-2026-192-v2.1-native-linux-qualification.md)
führt die aktuelle Betriebsarbeit: explizite interne CA für API-JWKS, eindeutige
Installations-/Dienstzuordnung, geschützte PostgreSQL-Identität und Prüfung der
tatsächlich wirksamen systemd-Härtung vor der Installation. Vier zusätzliche
echte HTTPS-Fälle bestehen; die vollständige API-Suite umfasst jetzt 74 Fälle,
die Runtime-Suite weiterhin 156 Fälle mit zwei lokalen PostgreSQL-Skips.

Auf der eigenen isolierten Ubuntu-24.04-arm64-OrbStack-Maschine bestand die
signierte Paketaufnahme. Der Dienststart scheiterte, weil ein globales Drop-in
Credentials und Härtung außer Kraft setzt. Die Testdienste sind gestoppt; dieser
Fehllauf wird erhalten und zählt nicht als Betriebsabnahme. Die Rolle weist eine
solche Umgebung künftig früh ab. Vollständige Ubuntu-CI-VMs erhalten einen
separaten nativen Installations-/API-/Worker-/Neustarttest. Dessen tatsächliche
Ergebnisse bleiben quellstandsgebunden zu prüfen. Konfigurierte Jobs gelten
nicht als bestanden. Paket-/Betriebsprotokoll-Uploads sind nicht eingerichtet.

Am Stand `f0cda0fb` bestanden alle fünf bisherigen Runtime-/PostgreSQL-Jobs.
Der neue vollständige Ubuntu-amd64-Installationsjob in `48018811034` scheiterte
innerhalb der Installation. Der Test erhält eine Diagnose aus festen Feldern,
damit die konkrete Aufgabe ohne Veröffentlichung privater Protokolle erkennbar
ist. Dies behebt noch keinen unbekannten Installationsfehler; der erfolgreiche
Betriebsnachweis bleibt offen. Die Folgeausführung `48020649812` am Stand
`a4c0727e` grenzt beide Fehler auf fehlende API-Erreichbarkeit nach bestandener
Paket-/systemd-Vorabprüfung ein. Feste Startfehlercodes und eine begrenzte
Journalauswertung werden ergänzt; private Ausnahmetexte werden nicht ausgegeben.
Die aktuelle Runtime-Suite besteht 157 Fälle mit zwei lokalen PostgreSQL-Skips.

Am Stand `1bb4e7a5` zeigt Lauf `48022541712` auf beiden vollständigen VMs
`runtime_configuration_requires_private_regular_file`. Ein echter Linux-ACL-
Reproduktionstest mit dem Dienstnutzer erzeugt denselben Fehler im alten Loader:
die sichtbare Gruppenmaske wurde mit tatsächlichem Gruppenzugriff verwechselt.
Die Korrektur prüft effektive ACL-Rechte und akzeptiert nur root/aktuellen Leser;
zusätzliche Nutzer-, Gruppen- und öffentliche Rechte bleiben abgewiesen.
162 lokale Runtime-Fälle bestehen (zwei PostgreSQL- und ein Linux-ACL-Skip auf Mac);
echte Linux-Kernel- und Dienstnutzerprüfungen bestehen zusätzlich. Die komplette
VM-Installation mit dieser Korrektur bleibt bis zum tatsächlichen Ergebnis offen.

**Vollständiger nativer Prüflauf bestanden:** Quellbaum `9b758378` besteht in
[Lauf 48025358833](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48025358833)
alle sieben Jobs. Die vollständigen Ubuntu-24.04-Prüfungen auf amd64
(Job `147336521481`) und arm64 (Job `147336521268`) prüfen signierte Paketaufnahme,
private Konfiguration und Dienstidentität, tatsächlichen HTTPS-JWKS-Abruf,
authentisierten HTTP-Auftrag bis zur Worker-Evidenz, Idempotenz, Neustart,
unveränderte Paketintegrität sowie Ablehnung von Dienstkonflikten und Manipulation.
Die fünf anderen Jobs prüfen Mac/Ubuntu mit Python 3.12/3.13 und PostgreSQL.

Ausgeführt wurde der PR-Mergekontext `e80287ac1cecedb1b69e7205229d9484db9476e6`;
sein Git-Baum `0bb74e4ea36bbf8a8f2c155add42250d74e91d3c` ist nachweislich identisch
mit `9b758378a95e3a201aa82632bc738fefdecb1635`. Archiv-/Evidenzmetadaten behalten
diesen tatsächlichen Kontext. Die Prüfung verwendet Testsignierer und Test-JWKS,
keinen realen Unternehmens-IdP und keine produktive Release-/Blocking-Autorität.
Der Linux-Startfehler ist damit für diese Profile behoben. Historische Fehlläufe
bleiben erhalten; das gesamte Betriebs- und Funktionsgoal bleibt offen.

Update/Recovery, tatsächlicher Backup/Restore, reale Zielsysteme und das ganze
Funktionsinventar bleiben offen. Bestehende persönliche VMs wurden nicht verändert.

## Integrierte Identität

Die gemeinsame OIDC-Sitzung verbindet gespeicherte Ergebnisse und Runtime.
Snapshot-Leserollen und konfigurierte Runtime-Rollen bleiben getrennt. Native
Sitzungen/Anmeldevorgänge sind verschlüsselt, begrenzt und dauerhaft; die bisherige
Snapshot-Compose-Variante behält ihren expliziten Einzelprozessbetrieb. Callback-
Migration und unabhängige Snapshot-Policy sind im
[Plattformleitfaden](../guides/axiom-v2-runtime-platforms.md) dokumentiert.
[GCR-2026-191](../../governance/change-requests/GCR-2026-191-v2.1-shared-identity.md)
beschreibt die Integrations- und Abnahmegrenzen. Ein Test-IdP oder eine lokale
HTTPS-Prüfung ist keine reale Unternehmens-IdP- oder Betriebsfreigabe.

## Geschützte Grenzen

Die 24 fingerprintgebundenen Pilotdateien, veröffentlichte Pakete/Tags,
historische Signaturen, Ergebnisse und Quellenentscheidungen bleiben erhalten.
Anbieterstatus erteilt keine Governance-, Trust-, Release- oder Blocking-Autorität.
Neue Consumer bleiben report-only. Reale Dienste und bestehende Installationen
werden nicht zur Testumgebung umfunktioniert. Prüfprotokolle und private
Reviewpakete liegen außerhalb des Checkouts; sie ersetzen keine menschliche Freigabe.

Dieser Auftrag erlaubt die autonome Entwicklung, Validierung und Lieferung
reviewbarer Branchänderungen. Produktive Aktivierung, neue Durchsetzung und
abschließende menschliche Abnahme behalten ihre gesonderten Entscheidungen.

## CI-Artefaktaufnahme: aktueller Implementierungsstand

[GCR-2026-193](../../governance/change-requests/GCR-2026-193-v2.1-ci-artifact-acquisition.md)
verbindet `catalog_ci` und `collect_ci` über CLI, API und Control Center mit dem
gemeinsamen Prüfdienst und `EvidenceStore`. Originalarchive und Dateien erhalten
getrennte SHA-512-/AES-GCM-Nachweise; ein Paketbestandteil gelangt im Test bis zur
tatsächlichen report-only OPA-Bewertung. Anbieterfalsche Zuordnung, veränderte
Downloads, Digestfehler, gefährliche Archive und Credential-Weitergabe werden
gezielt geprüft. Ein drittes synthetisches Backend nutzt denselben Kern.

GitHubs Artefakt-API bestätigt keinen Job-/Versuchsbezug. Dieser bleibt ausdrücklich
`unavailable`; eine vom Nutzer gewählte Jobkennung oder ein Zeitfenster schließt
die Lücke nicht. GitLab bindet das Archiv an die native Jobkennung; Pipelineversuch 1
bleibt die Konvention für den aktuellen Snapshot. Diese Implementierung ersetzt
keine reale Zielqualifikation, unabhängige Produzentenherkunft, vollständige
SCM-/Checkout-Kontextprüfung oder vollständige fachliche Bewertung. Gesamtgoal,
Betriebsabnahme und menschliche Freigaben bleiben offen.

## Beauftragtes spezialisiertes Agententeam

Am 8. Dezember hat der Nutzer die Weiterentwicklung mit einem spezialisierten
Team beauftragt und das Goal wieder aktiviert. Die tatsächliche Ausführung
besteht jetzt aus einem Koordinator und drei separaten Subagenten:

| Ausführender | Zuständigkeit und Schreibgrenze |
| --- | --- |
| Koordinator | Gemeinsame Schnittstellen, Application/API/CLI/UI/Store-Anschluss, Integration, zentrale Docs/Validierung und signierter Branch/PR |
| `domain_assessment` | Assessmentdienst und zugewiesene Fach-/HTTP-/Operator-CLI-Tests; übrige Dateien nur lesen |
| `controlled_operations` | Backup-/Snapshotmodule und ihre Tests; Originalnutzerarbeit nur lesen |
| `security_evidence_review` | Separater Read-only-Review, konkrete Reproduktionen und Korrekturprüfung; keine Quellschreibrechte |

Dies sind tatsächlich ausgeführte Subagenten. Sie sind von den früheren vier
Rollenlinsen eines einzelnen Koordinators zu unterscheiden. Implementierung,
separater Agentenreview und menschliche Abnahme bleiben unterscheidbare Vorgänge.
Nur der Koordinator integriert und publiziert auf `feat/axiom-v2.1`/PR #450;
Dateizuständigkeiten verhindern parallele Änderungen derselben Schnittstellen.
Private Notizen/Reviews bleiben außerhalb des Checkouts. Revisionsgebundene
Rollenreviews und Steward-Synthese erfolgen nach stabiler Integration.

[GCR-2026-194](../../governance/change-requests/GCR-2026-194-v2.1-shared-domain-assessment.md)
und [GCR-2026-195](../../governance/change-requests/GCR-2026-195-v2.1-controlled-runtime-snapshots.md)
führen Fachbewertung und tatsächliche Snapshotabläufe samt Sicherheitskorrekturen.
Der separate Review reproduzierte Kontextwidersprüche, langsame Netzwerkreads,
fehlende Evidenzreferenzen und eine fehlende explizite Signieridentitätsbindung;
diese Befunde werden vor Auslieferung korrigiert und erneut geprüft. Das gesamte
Goal, vollständige Fach-/Betriebsabnahme und menschliche Freigaben bleiben offen.

## Fortsetzung am 10. Dezember: Inventar und Quellenworkflow

[GCR-2026-196](../../governance/change-requests/GCR-2026-196-v2.1-functional-inventory.md)
führt die vollständige öffentliche Referenz mit 22/135/37/16 Gegenständen und die
[generierte Zuordnung](https://github.com/joku-dev/devsecops-governance-framework/blob/feat/axiom-v2.1/generated/reports/axiom-v2.1-functional-coverage.md)
zu gemeinsamen Diensten, Adaptern und konkreten Testdefinitionen. Alle 210
Gegenstände bleiben unaccepted; Mapping und Testdefinitionen sind keine Ausführung
oder Abnahme. Die historische V1-Referenz und aktuelle, bewusst versionierbare
Quellbindungen sind getrennt. Es besteht kein pauschales Änderungsverbot für die
172 ursprünglichen Script-/CI-Dateien.

[GCR-2026-197](../../governance/change-requests/GCR-2026-197-v2.1-source-lifecycle.md)
verbindet Originaldatei, Versionsdelta und getrennte Review-Empfehlung mit Runtime,
API, CLI, Control Center und Backup/Restore. Zuständige Owner-Entscheidung,
Registerpromotion und Ableitung bleiben gesonderte Schritte. Reine Prosa oder
SHALL/MUST ohne explizite Deklaration erzeugt keine Anforderungen; übermittelte
Autoritätsangaben verleihen keine Quellenfreigabe.

Der vorherige signierte Stand `fc596dca` besteht inzwischen zusätzlich beide Jobs
im getrennten [VM-Installationslauf 48043024913](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48043024913),
einschließlich tatsächlicher systemd-Installation, UID-/Credential-Trennung und
Collector-Prüfungen. Die acht Jobs des nativen
[Runtime-Laufs 48043024865](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48043024865)
sind ebenfalls erfolgreich. Diese Nachweise gehören zum damaligen Quellstand;
neue Quellen-/Inventaränderungen benötigen eigene aktuelle Validierung. Reale
Zielsysteme, Herkunfts-/Messsicherheit, vollständige Governance-Abläufe, kontrolliertes
Update/Recovery und das Gesamtgoal bleiben offen.

Die lokale Prüfung dieses Quellen-/Inventarinkrements besteht 1.171 Basistests
(sechs bestehende Skips), 267 Runtime-Fälle mit tatsächlichen PostgreSQL-Job-,
Sitzungs- und Source-Chain-Restoreprüfungen (ein Linux-ACL-Skip auf Mac), 98
API-Fälle, 25 Frontend-Fälle, Build, beide DOM-/API-Integrationen und strikten
Dokumentationsbau. Source-/Viewer-Generatoren und Coverage-Driftprüfung wurden
zusätzlich ausgeführt. Die Testdefinitionen in der Inventarmatrix behalten ihre
getrennte Semantik; dieser lokale Prüflauf setzt dort keine Abnahmeflags.
Gehostete Ergebnisse neuer Commits bleiben bis zur tatsächlichen Ausführung offen.

## Weiterentwicklung: receiptgebundene Scannerverifikation und VM-Testfixture

[GCR-2026-198](../../governance/change-requests/GCR-2026-198-v2.1-receipt-bound-scan-verification.md)
verbindet den bestehenden normalisierten Scannerinput mit Originalbelegen,
Fachprüfung und separater typisierter Ausgabe über Runtime, API, CLI und Control
Center. Die Inventarzuordnung bleibt candidate/unaccepted; vollständiger gemessener
L1-Assurancejoin, weitere Typen, große Imagearchive und reale Herkunftsqualifikation
bleiben offen. Eine positive Inhaltsprüfung erteilt keine Governancefreigabe.

Alle acht Jobs des nativen Runtime-Laufs `48507190172` für `fc64fdbc` bestanden.
Der getrennte VM-Lauf `48507190381` bestand den Consumer-Smoke, scheiterte aber an
der synthetischen Erstinstallationsfixture. Die absichtlich veränderte V1-Helferdatei
benötigt eine explizite aktuelle Quellbindung; absolute historische Gleichheitszähler
in Tests waren zusätzlich zu starr. [GCR-2026-199](../../governance/change-requests/GCR-2026-199-v2.1-disposable-vm-fixture-bindings.md)
führt die reproduzierte Ursache und Korrektur. Ein neuer tatsächlicher Ubuntu-
Aktivierungs-/Recoverylauf bleibt bis zu seinem Ergebnis offen.
