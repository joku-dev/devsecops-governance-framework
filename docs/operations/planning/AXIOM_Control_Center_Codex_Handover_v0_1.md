---
title: "AXIOM Control Center – Entscheidungen und Entwicklungsplan für Codex"
document_id: "AXIOM-CC-HANDOVER"
version: "0.1"
date: "2026-12-03"
language: "de-DE"
status: "Konsolidierter Planungsstand; noch keine produktive Implementierung"
repository: "https://github.com/joku-dev/devsecops-governance-framework"
---

# AXIOM Control Center – Entscheidungen und Entwicklungsplan für Codex

**Stand: 3. Dezember 2026 · Version 0.1**

> Historische Planungsbasis: Dieses Dokument bewahrt den Übergabestand vor dem Implementierungsstart. Der konkrete erste Umfang und seine Grenzen sind in der [Foundation-ADR](control-center-foundation-adr.md), der [Quellenbestandsaufnahme](control-center-source-inventory.md) und der [Betriebsanleitung](../guides/control-center.md) beschrieben. Aussagen wie „noch nicht implementiert“ beziehen sich hier auf den ursprünglichen Planungsstand.

Dieses Dokument hält die bisherige Diskussion zu einem operativen AXIOM Control Center fest. Es ist eine eigenständig lesbare Übergabe für eine spätere Entwicklung mit Codex: Ziele, Architekturvorschlag, fachliche Grenzen, Wiederverwendung, Arbeitspakete und überprüfbare Abnahmekriterien.

Der Auftrag für dieses Dokument ist die Dokumentation des Planungsstands. Eine produktive Anwendung, eine Container-Bereitstellung oder eine neue Management-API wurden damit noch nicht implementiert. Technologieempfehlungen werden nicht nachträglich als ausdrücklich bestätigte Architekturentscheidungen ausgegeben.

## 1. Orientierung für die spätere Umsetzung

### 1.1 Ziel in einem Absatz

AXIOM soll ein übersichtliches Control Center erhalten, das den operativen Governance-Betrieb verständlich darstellt: Welche Consumer-Repositories sind angebunden, welche verwenden welche Governance-Version, welche Prüfungen wurden tatsächlich beobachtet, welche offiziellen Ergebnisse und Nachweise liegen vor und wo besteht Handlungsbedarf? Zusätzlich soll es die Vorbereitung, Durchführung und Nachverfolgung von Compliance-Audits unterstützen. Die bevorzugte Zielrichtung ist eine eigenständige, remote angebundene Webanwendung, die auf eigener Infrastruktur betrieben und für einen portablen Betrieb in Docker paketiert werden kann.

### 1.2 Empfohlene technische Arbeitsbasis

- **Oberfläche:** React, TypeScript, Vite und Carbon-Komponenten mit AXIOM-Gestaltung.
- **Backend:** Python, FastAPI und Pydantic; vorhandene AXIOM-Funktionen und fachliche Verträge weiterverwenden.
- **Schnittstelle:** REST mit OpenAPI; automatische Aktualisierung später ergänzend über Server-Sent Events (SSE).
- **Auditdaten:** PostgreSQL ab dem ersten dauerhaft nutzbaren Auditmodul.
- **Identität:** OpenID Connect (OIDC) über den vorhandenen Unternehmens-Identitätsdienst; Berechtigungen im Backend.
- **Betrieb:** Linux-Container, zunächst Docker Compose auf einem Server; Konfiguration, Secrets und dauerhafte Daten außerhalb der austauschbaren Anwendungsimages.
- **Struktur:** zunächst ein modular aufgebautes Backend mit klaren Fachmodulen; getrennte Frontend- und Backend-Bausteine, ohne sofort eine Vielzahl verteilter Dienste einzuführen.

Diese Kombination ist die im Gespräch empfohlene Arbeitsbasis. Die konkrete Auswahl kompatibler Versionen, die Einpassung in das Repository und etwaige Abweichungen gehören in die erste technische Bestandsaufnahme.

### 1.3 Nächster sinnvoller Entwicklungsschritt

**Ein echter, zunächst lesender Ablauf für ein angebundenes Repository:**

**Repository → offizielles Ergebnis beziehungsweise gemessener Control → zugehöriger Nachweis.**

Dieser Ablauf muss Repository, Commit, Run, Versuch und Governance-Baseline korrekt zusammenhalten. Er ist erst mit tatsächlichen Daten und überprüfter Nachweisbindung erfüllt. Weitere Mockup-Seiten allein erfüllen dieses Ziel nicht.

### 1.4 Wie Codex dieses Dokument verwenden soll

1. Projektvorgaben, insbesondere vorhandene `AGENTS.md`-Dateien, Architekturentscheidungen und lokale Entwicklungsanweisungen lesen.
2. Den tatsächlichen Repository-Stand und Commit festhalten; die unten dokumentierten Beobachtungen gegen diesen Stand prüfen.
3. Bereits vorhandene Implementierungen, offene Änderungen und laufende Arbeitspakete berücksichtigen.
4. Mit **WP-CC-00** beginnen und anschließend das im aktuellen Auftrag enthaltene Arbeitspaket umsetzen.
5. Abweichungen von dieser Arbeitsbasis mit Begründung dokumentieren. Das Dokument ersetzt keine zum Ausführungszeitpunkt geltenden Projektvorgaben oder Aufträge.

## 2. Ziele, Arbeitsentscheidungen und offene Punkte

### 2.1 Statusdefinitionen

| Kennzeichnung | Bedeutung |
| --- | --- |
| **Ziel** | Vom Nutzer ausdrücklich gewünschte Funktion oder Eigenschaft. |
| **Empfehlung** | Im Gespräch vorgeschlagene technische oder gestalterische Arbeitsbasis; noch keine gesondert freigegebene ADR. |
| **Bestandsbeobachtung** | In der bisherigen Quellenprüfung festgestellt; vor Implementierung am aktuellen Commit erneut prüfen. |
| **Offen** | Entscheidung oder Information fehlt; Zeitpunkt der Klärung ist benannt. |

### 2.2 Entscheidungsregister

| ID | Gegenstand | Stand | Konsequenz für die Entwicklung |
| --- | --- | --- | --- |
| CC-D01 | Operatives Control Center für AXIOM | Ziel | Betrieb, Ergebnisse, Nachweise und Handlungsbedarf zusammenführen. |
| CC-D02 | Dynamisch sichtbar machen, welche Repositories Governance verwenden | Ziel | Tatsächliche Integrations- und Laufdaten benötigen; reine Animation genügt nicht. |
| CC-D03 | Compliance-Audits unterstützen | Ziel | Prüfgegenstand, Bewertungen, Feststellungen, Maßnahmen und nachvollziehbare Auditstände vorsehen. |
| CC-D04 | Informationen des bisherigen Dashboards sinnvoll integrieren | Ziel | Bestehende Inhalte fachlich wiederverwenden und verständlicher strukturieren. |
| CC-D05 | Eigenständige Anwendung mit Remote-Anbindung | Gewünschte, untersuchte Zielrichtung | Anwendungsgrenze und geschützte API definieren. Bevorzugt Webanwendung. |
| CC-D06 | Portabilität durch Docker | Gewünschte, untersuchte Zielrichtung | Containerbereitstellung als Teil des Entwicklungsplans aufnehmen; konkrete Umsetzung ist Empfehlung. |
| CC-D07 | React + TypeScript + Vite | Empfehlung | Komponentenbasierte Oberfläche mit klaren Datenverträgen. |
| CC-D08 | Carbon mit AXIOM-Gestaltung | Empfehlung | Echte Komponentenbibliothek in der finalen Anwendung einsetzen; Mockup war nur Carbon-inspiriert. |
| CC-D09 | Apple Human Interface Guidelines | Empfehlung als gestalterische Orientierung | Klare Hierarchie, ruhige Darstellung und nachvollziehbare Interaktion; keine Bindung an eine native Apple-Technologie. |
| CC-D10 | WCAG 2.2 AA | Empfohlenes Abnahmeziel | Zugänglichkeit gezielt prüfen; bisher keine nachgewiesene Konformität. |
| CC-D11 | Python + FastAPI + Pydantic | Empfehlung | Vorhandenen Python-Kern über neue Management-Schnittstelle erschließen. |
| CC-D12 | REST/OpenAPI, später SSE | Empfehlung | Zuerst belastbare Abfragen und Aktionen, danach beobachtete Laufereignisse. |
| CC-D13 | PostgreSQL für Auditbearbeitung | Empfehlung | Spätestens mit dem ersten persistenten Auditmodul einführen, nicht erst nach einem Mehrbenutzer-Rollout. |
| CC-D14 | OIDC mit Unternehmens-Identitätsdienst | Empfehlung | Vor dem Zugriff auf geschützte reale Daten über einen gemeinsam genutzten Dienst umsetzen. |
| CC-D15 | Docker Compose als erster Betriebsansatz | Empfehlung | Überschaubare Installation auf einem Linux-Server; spätere Verteilung nach tatsächlichem Bedarf. |
| CC-D16 | Fünf Arbeitsbereiche | Empfehlung | Übersicht, Repositories, Audits, Governance und Systembetrieb. |
| CC-D17 | Vom Mockup zum echten Datenablauf wechseln | Empfehlung | Kein weiterer vollständiger Nachbau aller Funktionen mit synthetischen Daten. |
| CC-D18 | Separates Repository, konkrete Rollen, Aufbewahrung und Signaturen | Offen | Zu den jeweiligen Arbeitspaketen entscheiden; kein pauschaler Vorabblocker für den lesenden Einstieg. |

Die fachlichen Schutzregeln dieses Plans, etwa die Trennung von fehlenden Daten und PASS, sind empfohlene Anforderungen an eine korrekte Umsetzung. Ihre konkrete technische Abbildung muss mit den bestehenden AXIOM-Verträgen übereinstimmen.

## 3. Ausgangslage und bereits geleistete Vorarbeit

### 3.1 Bestehender AXIOM-Viewer

In der bisherigen Quellenprüfung wurden insbesondere die Viewer-Dokumentation, die Oberfläche unter `apps/governance-viewer/` und die Python-Projektionen betrachtet. Danach besteht die aktuelle Viewer-Anwendung aus HTML, CSS und JavaScript und liest einen veröffentlichten Datenstand. Sie führt keine Live-Abfrage der Consumer-Repositories durch. Anmeldung, Rollen, serverseitige Bearbeitung und automatische Live-Aktualisierung sind in der dokumentierten Viewer-Version nicht enthalten. [R1]

Der Build erzeugt `generated/viewer/app/` einschließlich `data.json`. Die zugrunde liegenden Indizes und Evidenz-Snapshots bleiben maßgeblich. `data.json` ist ein internes Darstellungsartefakt und darf nicht ohne Prüfung zu einem dauerhaften externen API-Vertrag erklärt werden. Generierte Dateien werden nicht von Hand bearbeitet. [R1]

Die neue Anwendung sollte vorhandene Validierung, Auswahlregeln, Projektionen und Nachweisbindungen über geeignete Adapter weiterverwenden. HTML-Abschnitte aus dem bisherigen technischen Renderer sind keine geeignete langfristige Management-API. Falls Fachlogik noch im Renderer gebunden ist, sie gezielt herauslösen und ihr Verhalten erhalten. [R1], [R2]

**Prüfgrenze:** Diese Übergabe ist kein erneutes Audit des gesamten aktuellen Repository-HEAD und keine Abnahme der laufenden Deployment-Version. Die Quellenlinks auf `main` sind veränderlich. WP-CC-00 muss den tatsächlich geprüften Commit und seine Abweichungen dokumentieren.

### 3.2 Bestehende lokale Workbench

Die zuvor untersuchte Workbench ist auf einen lokalen Maintainer-Betrieb ausgelegt. Sie ist nicht mit der hier vorgeschlagenen Unternehmensanwendung gleichzusetzen. Bestehende lokale Zugangsmechanismen, Sitzungskonzepte und Schreibpfade dürfen nicht ungeprüft als Mehrbenutzer- oder Remote-Sicherheitsmodell übernommen werden. Maßgebliche Ausgangspunkte sind die Workbench-ADR und die Installationsdokumentation. [R3], [R4]

Die neue FastAPI-Anwendung benötigt eine eigene Identitäts- und Berechtigungsgrenze. Wiederverwendet werden fachliche Funktionen und validierte Daten; eine bloße Freigabe des lokalen Workbench-Ports erfüllt das Ziel nicht.

### 3.3 Mockups

Im Gespräch wurden interaktive Mockups für Repository-Aktivität und Auditunterstützung ausgearbeitet. Demonstriert wurden unter anderem Repository-Auswahl, Statuswechsel, Ereignislisten, Nachweisdetails, Auditbewertungen, Feststellungen und festgehaltene Auditansichten.

**Wiederverwendbar:**

- Informationsarchitektur und Bedienabläufe.
- Gestalterische Richtung und Komponentenbedarf.
- Fachliche Statusunterscheidungen und demonstrierte Fehlerszenarien.
- Akzeptanzkriterien für die späteren echten Funktionen.

**Noch keine produktiven Funktionen:**

- Simulierte Laufereignisse und künstliche Repository-Zustände.
- Notizen und Bewertungen im lokalen Arbeitsspeicher.
- Nur im Browser festgehaltene Demo-Snapshots.
- Scheinbare Verbindungen ohne echte AXIOM-Schnittstelle.

Die Mockups waren handgeschrieben und Carbon-inspiriert. Eine tatsächliche Carbon-Integration, vollständige Browser-Abnahme oder WCAG-Konformität ist dadurch nicht nachgewiesen. Die Mockup-Dateien sind dieser Markdown-Übergabe nicht beigefügt; ihre Verfügbarkeit darf für den Entwicklungsstart nicht vorausgesetzt werden. Der hier beschriebene Funktions- und Abnahmestand ist deshalb eigenständig nutzbar.

## 4. Informationsarchitektur und Integration des bisherigen Dashboards

### 4.1 Fünf Arbeitsbereiche

| Bereich | Leitfrage | Inhalt |
| --- | --- | --- |
| **Übersicht** | Wo muss jemand handeln? | Priorisierte Aufgaben, relevante Änderungen, Datenstand und verlinkte Ursachen. |
| **Repositories** | Was passiert bei diesem Consumer und was ist nachgewiesen? | Anbindung, beobachtete Aktivität, Governance-Version, offizielle Ergebnisse, Controls, Nachweise, Befunde und Läufe. |
| **Audits** | Was wird geprüft und wie ist die Prüfung dokumentiert? | Prüfungsumfang, Prüfstand, Bewertungen, Feststellungen, Maßnahmen und festgehaltene Auditstände. |
| **Governance** | Wie werden Anforderungen zu anwendbaren Regeln? | Quellen, harmonisierte Anforderungen, Controls, Baselines, Mapping zu OPA und zugehöriger Review-Lifecycle. |
| **Systembetrieb** | Funktioniert die AXIOM-Infrastruktur? | Collector/Intake, Integrationen, Konflikte, Verarbeitung, AXIOM-Eigensicherheit und Betriebsdiagnose. |

Die Übersicht ist eine priorisierte Einstiegsebene. Detailinformationen werden aus dem jeweiligen Fachbereich geöffnet, statt dieselben großen Tabellen mehrfach darzustellen.

### 4.2 Zuordnung bestehender Inhalte

| Bisheriges Thema | Zielbereich | Integrationsregel |
| --- | --- | --- |
| Übersicht und Handlungsbedarf | Übersicht | Konkrete nächste Schritte und deren Ursache hervorheben. |
| Repository-Ergebnisse und Baselines | Repositories | Offizielle DevSecOps- und Architektur-Ergebnisse getrennt erhalten. |
| Gemessene L1-Controls und Staging | Repositories | Gemessene Abdeckung und tatsächlichen Umgebungsstand separat erklären. |
| Container-Scan-Befunde | Repositories / Befunde | Befundart und Zähleinheit ausweisen; nicht als umfassenden Auditbefundbestand darstellen. |
| Evidence Trust, Replay, Herkunft, Laufhistorie | Gemeinsame Nachweisansicht | Von Repository, Control, Audit und Governance aus kontextbezogen erreichbar. |
| Repository Security | Systembetrieb | Eigensicherheit des zentralen Governance-Repositories von Consumer-Sicherheit unterscheiden. |
| Dokumentenreview | Governance | Freigegebenen Datenumfang und bestehende Redaktionsgrenzen beibehalten. |
| Controls, Modell, Quellen, Anforderungsmigration, Lifecycle | Governance | Fachliche Kette durchgängig darstellen; große Graphen gezielt als Detailwerkzeug verwenden. |
| Integration, Intake Health, Collection Attempts, Konflikte | Systembetrieb | Ursache, Auswirkungen, letzte erfolgreiche Verarbeitung und nächsten zulässigen Schritt zeigen. |
| Consumer Lifecycle / Closed Loop | Repositories und Systembetrieb | Fachlichen Consumer-Fall und technische Verarbeitung verknüpfen. |
| Auditbewertungen, formale Feststellungen, Maßnahmen | Audits | Neue persistente Funktionen; vorhandene technische Befunde referenzieren. |

Diese Zuordnung basiert auf dem zuvor geprüften Viewer-Umfang. Die genaue Datenverfügbarkeit ist am aktuellen Stand zu bestätigen. [R1], [R2]

### 4.3 Repository-Detailansicht

Empfohlene vier Abschnitte:

1. **Zusammenfassung:** Anbindung, beobachtete Aktivität, offizielle Ergebnisse, verwendete Governance-Version und Handlungsbedarf.
2. **Controls & Nachweise:** Anwendbarkeit, Bewertung, Evidenz, Trust, Replay und Herkunft.
3. **Befunde:** Technische Befunde, Ausnahmen und Verknüpfungen zu formalen Auditfeststellungen.
4. **Läufe & Umgebungen:** Run-/Versuchshistorie, diagnostische Läufe, angenommene Ergebnisse und Staging-/Deployment-Bezug.

Repository, Commit, Lauf, Versuch, Baseline und Datenstand müssen beim Wechsel in Details erhalten oder sichtbar neu gesetzt werden. Deep Links, Filter und Browser-Zurück sollen den fachlichen Kontext nachvollziehbar wiederherstellen.

Programm- oder Divisionsfilter werden erst angeboten, wenn belastbare Zuordnungen vorliegen. Entsprechende Werte nicht aus Repository-Namen erraten.

## 5. Fachliche Regeln, die bei der Umsetzung erhalten bleiben müssen

### 5.1 Unterschiedliche Aussagen getrennt darstellen

| Dimension | Beantwortete Frage | Unzulässige Vereinfachung |
| --- | --- | --- |
| Anbindung | Ist der Consumer registriert und erreichbar beziehungsweise zuletzt gesehen? | Registrierung als laufende Nutzung darstellen. |
| Laufaktivität | Welcher konkrete Lauf wurde in welchem Zustand beobachtet? | Ein altes PASS als aktuellen Laufstatus anzeigen. |
| Offizielles Ergebnis | Welcher angenommene Ergebnisstand ist maßgeblich? | Den neuesten beobachteten PR-Lauf automatisch zum offiziellen Stand machen. |
| Control-Bewertung | Was wurde für diesen Control tatsächlich gemessen oder beurteilt? | Report-only Modellabdeckung mit gemessener Erfüllung gleichsetzen. |
| Evidence Trust | Welche Integritäts- und Herkunftsaussagen sind nachgewiesen? | Vertrauen aus einem anderen Nachweistyp übernehmen. |
| Replay | Ist die Wiederverwendung dieses Nachweises im konkreten Kontext nach den geltenden Replay-Regeln widerspruchsfrei? | Integritätsprüfung als erfolgreichen Replay oder Replay pauschal als Neuausführung der ursprünglichen Prüfung ausgeben. |
| Freshness | Ist der Nachweis nach der maßgeblichen Regel aktuell? | Nur aus einer beliebigen Zeitgrenze eine neue Freshness-Policy ableiten. |
| Ausnahme / Waiver | Welche befristete Ausnahme wurde wirksam angenommen? | Eine Ausnahme als nachträgliches PASS darstellen. |
| Auditbewertung | Zu welcher Bewertung gelangte die prüfende Person? | Eine manuelle Bewertung überschreibt das technische Prüfergebnis. |
| Ausführungsmodus | War die Prüfung report-only oder durchsetzend? | Ein report-only FAIL als tatsächlich blockierten Pipeline-Schritt anzeigen. |

### 5.2 Bindung und Autorität

- Repository, Commit, Run, Versuch, Baseline und Nachweis müssen anhand der vorhandenen Verträge zueinander passen.
- Bestehende Felder und Regeln wie `evidence_binding`, `assurance_binding` und Hash-Prüfungen weiterverwenden, soweit im aktuellen Stand vorhanden.
- Offizielle DevSecOps- und Architektur-Ergebnisse können unterschiedliche Referenzen und Zeitstände haben; diese nicht zu einem scheinbar einheitlichen Ergebnis verschmelzen.
- Fehlende, unbekannte oder nicht erhobene Daten sind explizite Zustände. Fehlende Scans bedeuten nicht null Befunde.
- Ein Governance-PASS ist keine allgemeine Produktions-, Safety- oder Produktfreigabe.
- Staging-Nachweise beschreiben die tatsächlich erfasste Umgebung und ihre Artefakte. Daraus folgt keine zusätzliche Produktionsfreigabe.
- Technische Befunde und formale Auditfeststellungen sind eigene Objekte mit Verknüpfung.
- Befundzahlen nennen die Zähleinheit, etwa eindeutige CVE-IDs oder betroffene Paket-/Image-Vorkommen.
- Trust-Level, Replay und Freshness bleiben eigenständige Aussagen. Ein Gesamtindikator darf ihre Unterschiede nicht verdecken.
- Die neue Oberfläche erweitert keine Freigabe für vertrauliche Daten. Insbesondere redigierte Dokumentenreview-Projektionen nicht still durch interne Vollinhalte ersetzen.
- Ein Audit-Snapshot benötigt feste Referenzen und verfügbare Nachweise. Ein Link auf den beweglichen Branch `main` allein genügt nicht.
- Das Control Center darf keine zweite fachliche Definition von `latest_result`, Anwendbarkeit oder zulässigen Lifecycle-Schritten etablieren.

Diese Regeln konkretisieren die im Gespräch identifizierten Risiken und die vorhandenen Viewer-/Evidence-Grenzen. Replay bezeichnet in der geprüften Viewer-Beschreibung die Prüfung der Nachweiswiederverwendung; ein FAIL kann einen ungeklärten Kontextwechsel oder Widerspruch kennzeichnen. Die genaue Implementierung gegen die aktuellen Schemas und Tests prüfen. [R1], [R2], [R5]

## 6. Zielarchitektur

### 6.1 Zuständigkeiten

**Frontend:** Navigation, Darstellung, Interaktion, Filter, Formulare und verständliche Lade-/Fehlerzustände. Sicherheitsrelevante Berechtigungen und fachliche Bewertung nicht allein im Browser umsetzen.

**Management-API:** Berechtigte Sichten bereitstellen, vorhandene AXIOM-Modelle erschließen, Auditaktionen verarbeiten und spätere Aufträge nachvollziehbar annehmen. Bestehende Python-Fachlogik verwenden, statt Governance-Regeln zusätzlich in TypeScript zu implementieren.

**AXIOM-Kern und Integrationen:** Bestehende Evaluierung, Validierung, Annahme, Policy-Durchsetzung, Herkunfts- und Nachweisregeln bleiben fachlich maßgeblich. Das Control Center soll außerhalb des kritischen Ausführungspfads bestehender Pipeline-Regeln liegen.

**PostgreSQL:** Operativen Audit-Arbeitsstand, Bewertungen, Feststellungen, Maßnahmen, Bearbeitungshistorie und Metadaten festgehaltener Auditstände speichern. Normative Governance-Quellen werden dadurch nicht automatisch in die Datenbank verlagert.

**Nachweisspeicher:** Bereits maßgebliche Git-, Datei-, Objekt- oder Artefaktspeicher weiterverwenden, soweit geeignet. Verfügbarkeit, feste Referenzen und Hashes müssen zur jeweiligen Auditaufbewahrung passen.

```mermaid
flowchart TB
    U["Nutzer im Browser"] -->|HTTPS|W
    subgraph CC["Control Center · erste Containerbereitstellung"]
        W["Webserver / React-Oberfläche"] -->|REST|A["Management-API · FastAPI"]
        A --> D[("PostgreSQL · Auditbearbeitung")]
    end
    I["Unternehmens-Identitätsdienst"] -->|OIDC|A
    A --> R["Validierte AXIOM-Ergebnisse und Nachweise"]
    C["Consumer-Repositories und CI"] --> X["AXIOM-Integrationen und Intake"]
    X --> R
    A -. "Später: Statusereignisse per SSE" .-> U
```

### 6.2 Technische Begründung

| Auswahl | Zweck und Begründung | Grenze |
| --- | --- | --- |
| React + TypeScript | Wiederverwendbare Ansichten und typisierte UI-Daten für komplexe Repository- und Auditabläufe. | TypeScript ersetzt keine serverseitige Validierung. |
| Vite | Frontend bauen und statisch ausliefern. | Der Entwicklungs-/Preview-Server ist kein vorgesehener Produktionsserver. |
| Carbon | Konsistente Enterprise-Komponenten, insbesondere Tabellen, Navigation und Formulare. | Produktverständlichkeit und Barrierefreiheit müssen in der tatsächlichen Anwendung geprüft werden. |
| FastAPI + Pydantic | Python-Anbindung, validierte Ein-/Ausgaben und OpenAPI-Vertrag. | Bestehende fachliche Schemas nicht durch unabhängige neue Bedeutungen ersetzen. |
| PostgreSQL | Dauerhafte relationale Auditbearbeitung mit Transaktionen. | Eine Datenbank allein macht Daten weder unveränderlich noch revisionssicher. |
| OIDC | Unternehmensidentität einbinden. | Authentifizierung ersetzt keine objektbezogene Autorisierung. |
| REST + SSE | Abfragen/Aktionen getrennt von Ereignissen an den Browser. | Transport erzeugt keine zuverlässigen Laufdaten, wenn die Quelle sie nicht liefert. |
| Docker Compose | Reproduzierbar beschriebene Bereitstellung auf einem Server. | Mehrere Container ergeben noch keine Hochverfügbarkeit. |

Technische Grundlagen und Herstellerdokumentation: [T1], [T2], [T3], [T4], [T5], [T6], [T7], [T8]. Versionsnummern werden beim Implementierungsstart anhand der unterstützten Kombination ausgewählt und festgeschrieben; dieses Dokument legt keine vermeintlich aktuellen Patchversionen fest.

### 6.3 Remote-Anbindung und Unabhängigkeit

Das Control Center kann zentral oder auf einer separaten Maschine betrieben werden. Nutzer greifen über HTTPS im Browser darauf zu. Die API greift über definierte, berechtigte Adapter auf AXIOM-Daten zu. Technische Git-/CI-Zugangsdaten bleiben auf der Serverseite.

Die eigenständige Webanwendung erfordert nicht automatisch ein eigenes Git-Repository. Zunächst bietet sich eine modulare Integration im bestehenden Repository an, sofern dessen Vorgaben und Verantwortlichkeiten dazu passen. Ein späterer Repository-Split ist eine organisatorische und technische Entscheidung.

Der laufende Governance-Vollzug soll von der Verfügbarkeit der Bedienoberfläche unabhängig bleiben. Ein Ausfall des Control Centers darf vorhandene Policy-Durchsetzung nicht deaktivieren oder unbeabsichtigt erlaubender machen. Das entspricht auch dem grundsätzlichen Management-/Enforcement-Zuschnitt von OPA. [T12]

## 7. Daten- und Schnittstellenplan

### 7.1 Datenverantwortung

| Datenart | Maßgebliche Quelle | Aufgabe des Control Centers |
| --- | --- | --- |
| Controls, Policies, Baselines, Anforderungszuordnung | Bestehende Governance-Artefakte und deren Annahmeprozess | Berechtigt anzeigen und mit konkreten Versionen verknüpfen. |
| Offizielle Ergebnisse und Evidenz | Bestehende angenommene Indizes/Snapshots und Artefakte | Validiert projizieren; Herkunft und Bindung erhalten. |
| Beobachtete CI-/Laufaktivität | Integrationen, Collector oder Provider-Meldungen | Beobachtungen mit Quelle und Zeit anzeigen; offizielles Ergebnis getrennt halten. |
| Auditumfang, Bewertungen, Feststellungen, Maßnahmen | Neue persistente Auditverwaltung | Versioniert und identitätsgebunden bearbeiten. |
| Festgehaltener Auditstand | Persistenter Auditstand plus feste Evidenzreferenzen | Reproduzierbar abrufen und Änderungen ausschließen oder als neue Version führen. |
| Benutzeridentität | Unternehmens-Identitätsdienst | Sitzungen und autorisierte Aktionen zuordnen. |

### 7.2 Benötigte fachliche Objekte

Die folgenden Namen beschreiben ein Zielmodell, keine bereits existierenden API-Klassen:

- **Repository/Consumer:** Identität, Provider, Anbindungszustand, vorhandene Eigentümer-/Scope-Zuordnung.
- **GovernanceReference:** tatsächlicher Governance-Commit beziehungsweise Bundle-/Baseline-Bezug; konfigurierte und beobachtete Version unterscheiden.
- **RunObservation:** Repository, Commit, Run, Versuch, beobachteter Zustand, Quelle und Zeitpunkte.
- **Evaluation:** Art der Bewertung, offizieller/diagnostischer Status, Ausführungsmodus, Baseline und Ergebnisbindung.
- **ControlEvaluation:** Control-Version, Anwendbarkeit, Ergebnis, Messumfang, Begründung und Nachweisreferenzen.
- **EvidenceReference:** unverwechselbare Referenz, Inhaltshash, Verfügbarkeit, Herkunft, Trust-, Replay- und Freshness-Aussagen.
- **Audit:** Umfang, Verantwortliche, Prüfzeitraum, Prüfstand und Bearbeitungsstatus.
- **AuditAssessment:** Bewertung eines Prüfgegenstands, Begründung, Nachweise, Prüferidentität, Zeit und Version.
- **AuditFinding/Action:** formale Feststellung, Schwere/Einordnung, verknüpfte technische Befunde, Verantwortliche, Frist und Status.
- **AuditSnapshot:** festgehaltener Umfang und Bewertungsstand mit vollständigen Referenzen auf die zugrunde liegenden Daten.
- **ChangeRecord:** nachvollziehbare Änderung mit Akteur, Zeitpunkt, Objekt, Version und gegebenenfalls Begründung.

Nullwerte, nicht anwendbare Werte und unbekannte Daten dürfen nicht still auf positive Zustände abgebildet werden. Bei Änderungen konkurrierender Bearbeiter eine erkennbare Konfliktbehandlung vorsehen; zuletzt gespeicherte Daten nicht unbemerkt überschreiben.

### 7.3 Beispielhafte API-Ressourcen

Die Pfade sind Vorschläge für die Vertragsarbeit in WP-CC-00, keine zugesicherten bestehenden Endpunkte.

| Stufe | Beispiel | Zweck |
| --- | --- | --- |
| Lesen | `GET /api/v1/repositories` | Berechtigte Consumer-Liste und Zusammenfassungen. |
| Lesen | `GET /api/v1/repositories/{id}` | Repository-Kontext und Datenstand. |
| Lesen | `GET /api/v1/repositories/{id}/evaluations` | Ergebnisse einschließlich Art und offizieller Einordnung. |
| Lesen | `GET /api/v1/evaluations/{id}/controls` | Controls eines konkreten Bewertungsstands. |
| Lesen | `GET /api/v1/evidence/{id}` | Gebundene Nachweisdetails und berechtigter Zugriff. |
| Audit | `/api/v1/audits` | Auditverwaltung mit ausdrücklich definierten Lese-/Schreiboperationen. |
| Audit | `/api/v1/audits/{id}/assessments` | Bewertungen mit Version und Identität. |
| Audit | `/api/v1/audits/{id}/snapshots` | Festhalten und Lesen eines Auditstands. |
| Dynamik | `GET /api/v1/events` | Berechtigte Ereignisse mit Wiederanlaufstrategie. |

OpenAPI sollte die Implementierung und den Frontend-Client zusammenhalten. Der Vertrag braucht Pagination, Filter, stabile Objektbezüge, nachvollziehbare Fehler sowie Datenstand/Quellenstatus. Berechtigungsfilter sind serverseitig und für jede Objektabfrage anzuwenden.

Eine spätere steuernde Aktion braucht einen expliziten Auftrag und dessen Status. Lange Prüfungen sollen nicht von der Lebensdauer einer einzelnen HTTP-Anfrage abhängen. Solche Aktionen gehören nicht automatisch zum ersten lesenden Umfang.

## 8. Dynamischer Betrieb und tatsächliche Governance-Nutzung

### 8.1 Drei unterschiedliche Informationen

1. **Konfiguriert:** Das Repository ist für AXIOM eingerichtet und verweist auf eine Governance-Quelle.
2. **Beobachtet:** Ein konkreter Lauf hat eine bestimmte Governance-Version tatsächlich verwendet oder deren Nutzung gemeldet.
3. **Offiziell angenommen:** Ein Ergebnis wurde entsprechend dem AXIOM-Annahmeverfahren gültig übernommen.

Die Anwendung muss diese Aussagen unterscheiden. Besonders die Frage „welches Repository nutzt gerade das Governance-Repo?“ darf nicht allein aus einem früheren erfolgreichen Ergebnis beantwortet werden.

### 8.2 Umsetzung in Stufen

**Erste Stufe:** Vorhandene echte Datenstände über REST laden. Manuelle Aktualisierung oder begrenztes Polling ist möglich. Zeitpunkt und Art der Quelle sichtbar machen.

**Zweite Stufe:** Vertrauenswürdig zuordenbare Ereignisse integrieren. Denkbare Ereignisklassen sind Lauf beobachtet, Phase geändert, Ergebnis eingegangen, Ergebnis angenommen und Datenquelle nicht erreichbar. Die endgültige Taxonomie folgt den tatsächlichen Integrationen.

**Dritte Stufe:** SSE informiert die Oberfläche über Änderungen; anschließend können betroffene Objekte über REST neu geladen werden. SSE ist eine Verbindung vom Server zum Browser. Benutzeraktionen laufen weiter über die dafür vorgesehenen API-Operationen. [T6]

### 8.3 Anforderungen an die Ereignisverarbeitung

- Eindeutige Ereignis- und Laufreferenzen sowie Herkunft und Zeitpunkte erhalten.
- Doppelte oder verspätete Ereignisse dürfen nicht zu falschen Endzuständen führen.
- Wiederverbindung und vollständiges Nachladen des aktuellen Zustands unterstützen.
- Transportverbindung, zuletzt beobachtete Aktivität und Freshness der Nachweise separat darstellen.
- Bei ausbleibenden Meldungen keine abgeschlossene oder noch laufende Prüfung erfinden.
- UI-Pause muss als pausierte Anzeige mit Datenstand erkennbar sein; sie stoppt keine AXIOM-Prüfung.
- Neue Meldungen dürfen Fokus, aktuelle Auswahl und laufende Eingaben nicht überraschend verändern.
- Demo-Ereignisse und echte Ereignisse müssen in Entwicklung und Tests eindeutig unterscheidbar bleiben.

## 9. Compliance-Audits

### 9.1 Geplanter Arbeitsablauf

1. **Prüfungsumfang festlegen:** Repositories, relevante Controls/Baselines, Zeitraum und Verantwortliche.
2. **Prüfstand auswählen:** konkrete Ergebnisse, Commits, Runs, Versuche und zugehörige Nachweise.
3. **Nachweise prüfen:** Verfügbarkeit, Bindung, Trust, Replay, Aktualität und fachliche Aussage nachvollziehen.
4. **Bewerten:** Prüferbewertung mit Begründung und Evidenz speichern; automatische Ergebnisse bleiben erhalten.
5. **Feststellungen und Maßnahmen verwalten:** zuordnen, Verantwortliche und Fristen festhalten, Bearbeitung nachvollziehen.
6. **Auditstand festhalten:** Umfang, ausgewählte Nachweise und gespeicherte Bewertungen als unveränderlichen fachlichen Stand referenzieren.
7. **Nachverfolgen und exportieren:** spätere Änderungen und Maßnahmenabschluss gegenüber dem festgehaltenen Stand nachvollziehbar machen.

### 9.2 Anforderungen an das erste persistente Auditmodul

- Speicherung in PostgreSQL oder einer ausdrücklich begründeten gleichwertigen Architektur.
- Eindeutige, verifizierte Benutzeridentität; Prüfername nicht nur als frei eingegebenes Formularfeld.
- Berechtigung auf Audit und Repository-Umfang, serverseitig geprüft.
- Erkennbare Zustände für ungespeicherte, gespeicherte und konfliktbehaftete Eingaben.
- Änderungen an Bewertungen, Feststellungen und Maßnahmen nachvollziehbar festhalten.
- Nach Neustart, erneuter Anmeldung und Containerwechsel bleiben gespeicherte Daten erhalten.
- Technische Befunde können referenziert werden, ohne sie als identische Auditfeststellungen zu behandeln.
- Eine gespeicherte Bewertung erzeugt keine normative Governance-Freigabe außerhalb des bestehenden Annahmeprozesses.

### 9.3 Festgehaltener Auditstand

Ein Audit-Snapshot soll mindestens Prüfungsumfang, referenzierte Control-/Baseline-Versionen, ausgewählte Ergebnisse, feste Nachweisreferenzen, Hashes soweit vorhanden, gespeicherte Bewertungen, relevante Feststellungen, Erstellungszeit und Ersteller enthalten.

Spätere Änderungen am laufenden Audit dürfen einen bestehenden Snapshot nicht verändern. Die dafür benötigten Nachweise müssen weiterhin verfügbar oder entsprechend der festgelegten Aufbewahrung gesichert sein. Die UI kennzeichnet den historischen Stand und seinen Schreibschutz.

**Noch offen:** erforderliche Aufbewahrungsdauer, Exportformat, Vier-Augen-Prinzip, digitale Signaturen, externe Archivierung und gegebenenfalls besondere Unveränderlichkeitsanforderungen. Ein normaler Datenbankeintrag wird nicht als signiert, manipulationssicher oder revisionssicher bezeichnet. Diese Eigenschaften müssen gesondert entworfen und nachgewiesen werden.

### 9.4 Rollen als Ausgangspunkt

Ein mögliches Rollenmodell unterscheidet lesenden Zugriff, Auditbearbeitung, Auditverantwortung, Governance-Administration und technischen Betrieb. Die genaue Rechteverteilung ist offen. Rollen allein reichen nicht: auch der erlaubte Repository-/Programmumfang muss berücksichtigt werden. Ein technischer Administrator erhält nicht automatisch fachliche Entscheidungsautorität.

## 10. Gestaltung und Bedienqualität

### 10.1 Gestalterische Richtung

Carbon ist die empfohlene Komponentenbasis. Apple HIG dient ergänzend als Orientierung für klare Hierarchie, konsistente Interaktion und zurückhaltende Gestaltung. Es wird kein visuell exakter Nachbau einer Apple-Anwendung angestrebt. [T3], [T13]

Für AXIOM sollen wenige stabile Statusfarben, gut lesbare Typografie, angemessene Informationsdichte und verlässliche Tabellen-/Detailmuster verwendet werden. Bewegung erklärt echte Änderungen. Daueranimationen ohne zusätzliche Information sind nicht das Ziel.

### 10.2 Konkrete Bedienregeln

- Auf der Übersicht stehen Ursache und nächster Schritt vor Detailmetriken.
- Status immer durch Text oder Symbol zusätzlich zur Farbe vermitteln.
- Ladezustand, leere Daten, keine Filtertreffer, fehlende Berechtigung, veralteter Stand und Fehler unterscheiden.
- Kontextfilter und direkte Links erhalten den Prüfgegenstand nachvollziehbar.
- Tastaturbedienung, sichtbarer Fokus, sinnvolle Beschriftungen und zugängliche Dialoge gehören zu den Kernabläufen.
- Große Tabellen angemessen filtern und paginieren; die Anzeige darf nicht sämtliche vorhandenen Daten gleichzeitig erzwingen.
- Vergrößerung und schmale Ansichten erhalten die Bedienbarkeit; Desktop bleibt der naheliegende Hauptarbeitsplatz.
- Bei dynamischen Listen Auswahl und Eingaben schützen; automatische Aktualisierung kontrollierbar machen.
- Eine Schaltfläche muss klar erkennen lassen, ob sie Daten öffnet, eine Bewertung speichert oder einen tatsächlichen Ausführungsauftrag erzeugt.

WCAG 2.2 AA ist das empfohlene Ziel für die Abnahme. Automatische Prüfungen sind durch gezielte manuelle Prüfungen der Kernabläufe zu ergänzen. Eine Konformitätsaussage setzt entsprechende Nachweise voraus. [T14]

## 11. Docker, Portabilität und Betrieb auf eigener Infrastruktur

### 11.1 Erstes Betriebsprofil

Vorgesehen sind Linux-Container auf einer einzelnen VM oder einem Linux-Server, beschrieben mit Docker Compose. Für den regulären Zugriff nutzen Anwender ihren Browser. Docker auf jedem Arbeitsplatz ist dafür nicht notwendig.

| Dienst | Inhalt | Zustandsverwaltung |
| --- | --- | --- |
| `web` | Gebaute React-Oberfläche und Reverse Proxy für die API | Keine fachlichen Daten im Container speichern. |
| `api` | FastAPI, AXIOM-Adapter, Berechtigungen und Auditlogik | Dauerhafte Daten in Datenbank beziehungsweise geeignetem Nachweisspeicher. |
| `db` | PostgreSQL für das Auditmodul | Benanntes dauerhaftes Volume oder externe Unternehmensdatenbank. |
| Optional später: `worker` | Länger laufende Aufträge oder Exporte | Erst einführen, wenn ein konkreter Auftragsbedarf besteht. |

Das zunächst rein lesende System kann ohne neue Auditdatenbank beginnen. Sobald Bewertungen oder Feststellungen dauerhaft gespeichert werden, gehört die Datenbank zum Umfang. Ein zusätzlicher Identitätsdienst wird nur aufgebaut, wenn kein geeigneter Unternehmensdienst verfügbar ist.

### 11.2 Paketierung

- Images mit festgelegten Abhängigkeiten und nachvollziehbaren Release-Versionen bauen.
- Frontend im Build erzeugen und anschließend als statische Dateien ausliefern.
- Laufzeitkonfiguration von Images trennen; Unterschiede zwischen Entwicklung, Test und Produktion dokumentieren.
- Zugangsdaten über dafür vorgesehene Secret-Bereitstellung einbinden. Keine Geheimnisse in Browser-Bundles, Images, Git oder Beispielkonfigurationen aufnehmen.
- Für produktive Images geeignete Benutzerrechte, Healthchecks und einen nachvollziehbaren Start-/Migrationsablauf vorsehen.
- Nur vorgesehene Zugriffspunkte veröffentlichen. Datenbank und interne API-Kommunikation nicht ohne Bedarf als eigene Netzwerkschnittstellen freigeben.
- API und Oberfläche möglichst über denselben HTTPS-Ursprung betreiben. Bei cookiegestützten Sitzungen auch den Schutz von Schreiboperationen gegen CSRF berücksichtigen.

Docker Compose stellt Secrets gezielt für einzelne Dienste als Dateien bereit. Die sichere Bereitstellung und der Schutz der Quelldateien bleiben Teil des Betriebskonzepts. Compose-Secrets allein sind kein vollständiger Secrets-Manager. [T9]

### 11.3 Daten, Updates und Umzug

Volumes überstehen den Austausch eines Containers. Sie sind jedoch kein Backup und machen die Anwendung nicht automatisch auf einen anderen Host umziehbar. [T10]

Ein betrieblicher Umzug umfasst deshalb:

1. Passende freigegebene Images bereitstellen.
2. Konfiguration, Zertifikate und Secret-Anbindung auf dem Ziel herstellen.
3. Datenbank und gegebenenfalls gespeicherte Nachweise mit einem konsistenten Verfahren übertragen.
4. Schema-Version, Integrationen und Berechtigungen prüfen.
5. Den dokumentierten Kernablauf und die gespeicherten Auditstände auf dem Ziel verifizieren.

Updates müssen Datenbankmigrationen berücksichtigen. Ein Zurücksetzen auf ein älteres Image ist nur dann ein vollständiger Rückweg, wenn der Datenstand dazu kompatibel ist oder ein geeigneter Wiederherstellungsplan besteht.

### 11.4 Plattformen und eingeschränkte Netze

Als erstes Serverziel ist `linux/amd64` naheliegend. `linux/arm64` ergänzen, wenn ARM-Systeme tatsächlich zum vorgesehenen Entwicklungs- oder Betriebsumfang gehören. Beide Varianten müssen mit den verwendeten Abhängigkeiten geprüft werden; allein ein gemeinsames Image-Tag ist kein Funktionsnachweis. Docker unterstützt die Veröffentlichung mehrerer Plattformvarianten. [T11]

Der Anwendungsbetrieb soll keine obligatorische externe SaaS-Abhängigkeit erhalten. Für abgeschottete Netze müssen Images, benötigte Pakete, Schriften, Icons und gegebenenfalls API-Dokumentationsassets intern verfügbar sein. Git-/CI- und Identitätsintegrationen müssen zum tatsächlichen Netzprofil passen. Offline-Betrieb gilt erst nach einem Test ohne die ausgeschlossenen externen Verbindungen als nachgewiesen.

Kubernetes, zusätzliche Event-Broker oder verteilte Datenhaltung sind keine Voraussetzung für den ersten Umfang. Hochverfügbarkeit, größere Last oder ein bereits vorgegebener Plattformstandard können später einen anderen Bereitstellungsansatz begründen.

## 12. Entwicklungsplan und Arbeitspakete

Alle folgenden Arbeitspakete sind **geplant**. Eine Bearbeitung oder Fertigstellung wird durch diese Auflistung nicht behauptet. Der Umfang einer späteren Codex-Ausführung richtet sich nach dem dann erteilten Auftrag.

| Paket | Ergebnis | Abhängigkeit |
| --- | --- | --- |
| **WP-CC-00** | Geprüfter Bestand, Quellenzuständigkeiten, API-Vertrag und Architekturabgleich | Start |
| **WP-CC-01** | Anwendungsgrundgerüst und lokale Containerbereitstellung | WP-CC-00 |
| **WP-CC-02** | Erster echter, geschützter lesender Ablauf | WP-CC-00 und WP-CC-01 |
| **WP-CC-03** | Dauerhaft nutzbarer Audit-Arbeitsbereich | WP-CC-02 |
| **WP-CC-04** | Tatsächliche Betriebsereignisse und dynamische Anzeige | WP-CC-02; geeignete Ereignisquelle |
| **WP-CC-05** | Schrittweise Integration weiterer Dashboard-Themen | WP-CC-02; je Thema eigene Datenabnahme |
| **WP-CC-06** | Abgenommener Pilot und betriebliche Übergabe | Für die jeweilige Freigabe ausgewählte Funktionspakete |

WP-CC-03 bis WP-CC-05 können nach dem echten lesenden Einstieg teilweise parallel erfolgen. Der konkrete nächste Schwerpunkt richtet sich nach Datenverfügbarkeit und Pilotnutzen. Der Audit-Arbeitsbereich ist ausdrücklich Teil des Zielumfangs; eine vollständige Dashboard-Migration muss nicht vor ihm abgeschlossen sein.

### WP-CC-00 – Bestand und Verträge

**Aufgaben:** Aktuellen Commit dokumentieren; Viewer, Workbench, Kernfunktionen, Integrationen, Schemas und Tests inventarisieren. Für die geplanten UI-Objekte Quelle, Autorität, Versionierung und Berechtigungsumfang festhalten. Vorhandene ADRs mit der vorgeschlagenen Architektur abgleichen. Einen geeigneten realen Consumer und seine Nachweise für den ersten Ablauf auswählen. Fehlende Informationen als überprüfbare Lücken dokumentieren.

**Ergebnisse:** Quellen-/Wiederverwendungsmatrix, API-/Datenvertragsentwurf, Statusmodell, kurze Architekturentscheidung oder begründete Abweichung, konkreter Plan für WP-CC-01 und WP-CC-02.

**Abnahme:** Kein fachliches UI-Objekt ist ohne bekannte Quelle geplant. Offizielle und beobachtete Zustände sowie die Grenze zwischen lokaler Workbench und neuer API sind beschrieben. Veraltete Annahmen aus diesem Dokument sind erkennbar korrigiert.

### WP-CC-01 – Grundgerüst und Container

**Aufgaben:** Frontend und API modular aufsetzen. Echte Carbon-Komponenten einbinden, falls die Empfehlung übernommen wird. Navigation und gemeinsame Kontext-/Nachweismuster vorbereiten. Dockerfiles, Compose-Konfiguration, Beispielkonfiguration ohne Geheimnisse und lokale Startanleitung erstellen. Relevante Abhängigkeiten festschreiben. Zunächst klar gekennzeichnete Fixtures für isolierte Entwicklung verwenden.

**Abnahme:** Anwendung startet nach dokumentiertem Verfahren. Frontend und API kommunizieren über den vorgesehenen Zugriffspfad. Fehler, leere Daten und Fixture-Modus sind verständlich. Keine Entwicklungsserver oder eingebetteten Zugangsdaten als Produktionslösung ausgeben.

### WP-CC-02 – Erster echter lesender Ablauf

**Aufgaben:** Vorhandene AXIOM-Read-Models beziehungsweise validierte Daten über einen Adapter bereitstellen. Ein tatsächliches Consumer-Repository von der Zusammenfassung über Ergebnis/Control bis zum gebundenen Nachweis erschließen. Kontext, Trust/Replay, fehlende Daten und offiziellen Ergebnisstand korrekt abbilden.

**Zugriffsgrenze:** Vor Bereitstellung geschützter realer Daten über einen gemeinsam genutzten Dienst OIDC und serverseitige objektbezogene Berechtigungen umsetzen. Ein früher lokaler Prototyp mit öffentlichen oder synthetischen Daten darf dafür kein dauerhaftes Ausnahmemodell schaffen.

**Abnahme:** Eine berechtigte Person kann den tatsächlichen Prüfgegenstand und seine Nachweise nachvollziehen. Direkte unberechtigte API-Abfragen werden abgelehnt. Ein neuerer diagnostischer Lauf verdrängt nicht den offiziellen Stand. Der Ablauf ist lesend und behauptet keine noch nicht vorhandene Live-Beobachtung.

### WP-CC-03 – Persistente Audits

**Aufgaben:** PostgreSQL und Schema-Migrationen einführen. Auditumfang, individuelle Bewertungen, Feststellungen, Maßnahmen und Historie implementieren. Gleichzeitige Bearbeitung und Konflikte berücksichtigen. Festgehaltene Auditstände mit vollständigen Referenzen umsetzen. Aufbewahrungs- und Exportumfang für den Pilot konkret festlegen.

**Abnahme:** Gespeicherte Daten bleiben nach Neustart und erneuter Anmeldung erhalten. Berechtigungen und Prüferidentität werden serverseitig geprüft. Änderungen am Arbeitsstand verändern keinen bestehenden Snapshot. Gemeldete Maßnahmen-Erledigung schließt eine Feststellung erst nach dem dafür vorgesehenen Prüf-/Entscheidungsschritt.

### WP-CC-04 – Beobachtete Betriebsdynamik

**Aufgaben:** Tatsächliche Integrations-/Laufereignisse zuordnen; konfigurierte, beobachtete und offiziell angenommene Governance-Nutzung unterscheiden. REST-Zustand und Ereignisverarbeitung zusammenführen. SSE für Aktualisierungen, Wiederanlauf und sichtbaren Quellenstatus ergänzen, wenn die Quelle diese Dynamik trägt.

**Abnahme:** Beobachtete Starts, Fortschritte und Abschlüsse sind an konkrete Runs gebunden. Meldeausfall, doppelte/verspätete Ereignisse und Wiederverbindung erzeugen keine erfundenen aktuellen Zustände. UI-Pause und Auswahl funktionieren nachvollziehbar.

### WP-CC-05 – Weitere Dashboard-Inhalte

**Aufgaben:** In kleinen, fachlich geprüften Schritten gemessene Controls, Staging, Security-Befunde, Intake, Consumer-Lifecycle, Requirement-Lifecycle und Dokumentenreview integrieren. Pro Thema vorhandene Verträge und Darstellungsgrenzen erhalten. Gemeinsame Nachweisansicht und kontextgebundene Links nutzen.

**Abnahme:** Keine doppelte Bewertungslogik; eindeutige Quellen und Zähleinheiten; öffentliche/private Projektionen bleiben getrennt. Nicht vorhandene Verknüpfungen zu Runtime-Anwendung oder OPA-Prüfläufen werden als Lücken gezeigt und nicht aus anderen Feldern abgeleitet. Bestehende wichtige Links haben einen nachvollziehbaren Übergang.

### WP-CC-06 – Pilot und Betriebsübergabe

**Aufgaben:** Wenige echte Consumer und einen repräsentativen Auditfall abnehmen. Installation, HTTPS, Identitätsanbindung, Konfiguration, Updates, Datenmigration, Backup/Restore und Diagnose dokumentieren. Die tatsächlich zugesagten Plattform-/Netzprofile prüfen. Bekannte Grenzen und verbleibende Arbeit sichtbar festhalten.

**Abnahme:** Ein Betreiber kann den freigegebenen Stand aus der Dokumentation installieren, sichern, wiederherstellen und aktualisieren. Kernabläufe, Berechtigungen und Datenbindungen sind nachgewiesen. Ein Ausfall des Control Centers beeinträchtigt die bestehende Governance-Durchsetzung nicht.

## 13. Übergreifende Abnahmeszenarien

Die Szenarien sind nach dem jeweiligen Funktionsumfang umzusetzen. Sie sind keine Aufforderung, für jeden Darstellungsschritt einen isolierten Test zu schreiben. Vorrang haben Datenbindung, Berechtigungen, Persistenz und tatsächlich riskante Zustandswechsel.

| ID | Szenario | Erwartetes Ergebnis |
| --- | --- | --- |
| CC-A01 | Consumer registriert, noch kein Lauf beobachtet | Registrierung sichtbar; kein aktiver Lauf und kein erfundenes PASS. |
| CC-A02 | Aktuelle Meldungen bleiben aus | Aktuelle Beobachtung als unbekannt/veraltet nach geltender Regel; vorheriges Ergebnis mit altem Run/Commit erhalten. |
| CC-A03 | Neuer Commit mit Nachweis eines alten Commits | Keine ungeprüfte Übernahme; fehlende oder unpassende Bindung sichtbar. |
| CC-A04 | Gleicher Run-Name, anderer Versuch | Assurance nur bei gültiger vollständiger Bindung zuordnen. |
| CC-A05 | Neuere Diagnose neben älterem angenommenem Ergebnis | Diagnose separat; offizieller Ergebnisstand bleibt maßgeblich. |
| CC-A06 | Governance-PASS und Replay-FAIL | Beide Aussagen verständlich sichtbar. |
| CC-A07 | Report-only-FAIL | Befund sichtbar; keine behauptete Pipeline-Sperre. |
| CC-A08 | Fehlender Scan oder ungültiger Snapshot | Fehlend/Fehler/Unbekannt; keine null Befunde als Ersatz. |
| CC-A09 | Abweichende konfigurierte und tatsächlich beobachtete Baseline | Unterschied mit Herkunft erklären. |
| CC-A10 | Benutzer ruft fremdes Repository direkt über API auf | Zugriff unabhängig von UI-Sichtbarkeit serverseitig verweigern. |
| CC-A11 | Dokumentenreview mit redigierter Projektion | Keine privaten Quelltexte oder Entscheidungen unberechtigt offenlegen. |
| CC-A12 | SSE-Abbruch und Wiederverbindung | Quellenstatus sichtbar; vollständiger Zustandsabgleich möglich. |
| CC-A13 | Doppelte oder verspätete Ereignisse | Kein doppelter Vorgang und keine unzulässige Zustandsrückstufung. |
| CC-A14 | Aktualisierung während Auswahl oder Texteingabe | Fokus, Auswahl und ungespeicherte Eingabe bleiben kontrollierbar. |
| CC-A15 | Auditbewertung speichern, Anwendung neu starten | Daten und Zuordnung bleiben erhalten. |
| CC-A16 | Zwei Bearbeiter ändern dieselbe Bewertung | Konflikt erkennbar behandeln; keine stille Überschreibung. |
| CC-A17 | Arbeitsstand nach Snapshot ändern | Historischer Snapshot bleibt unverändert und zeigt damalige Referenzen. |
| CC-A18 | Maßnahme als erledigt melden | Feststellung nur nach vorgesehenem Nachprüf-/Entscheidungsschritt schließen. |
| CC-A19 | Container austauschen oder Datenbank wiederherstellen | Gespeicherte Auditstände und relevante Nachweisbezüge weiterhin nutzbar. |
| CC-A20 | Nachweislink nach Änderung von `main` öffnen | Festgehaltener Auditstand verweist weiter auf den richtigen historischen Inhalt. |
| CC-A21 | Negative Staging-Werte darstellen | Farbe und Text folgen dem tatsächlichen Zustand; keine hart gesetzte positive Anzeige. |
| CC-A22 | Kernablauf mit Tastatur, Vergrößerung und schmaler Ansicht | Bedienung und Kontext bleiben verständlich; Status nicht nur durch Farbe erkennbar. |
| CC-A23 | Control Center nicht verfügbar | Bestehende Policy-Durchsetzung bleibt wirksam. |
| CC-A24 | Installation auf zugesagter Zielplattform / im zugesagten Netzprofil | Dokumentierter Start und Kernablauf funktionieren; keine verschwiegene externe Abhängigkeit. |

Für die Prüfung bestehende Repository-Tests und Validierungsvorgaben wiederverwenden. Neue API-Vertragstests, wenige aussagekräftige Browserabläufe, Berechtigungstests und Persistenz-/Wiederherstellungstests dort ergänzen, wo sie konkrete Risiken abdecken. Ein visueller Eindruck allein ersetzt keine fachliche Abnahme.

## 14. Umfangsgrenzen und Einführungsstrategie

### 14.1 Erste nutzbare Stufe

Der erste nutzbare Stand umfasst die Container-Grundlage, eine geschützte API für den vorgesehenen Datenumfang, eine Repository-Liste und den vollständigen lesenden Ablauf eines echten Consumers. Datenstand und fachliche Grenzen sind sichtbar.

### 14.2 Bewusst nachgelagerte Funktionen

- Workflow-Auslösung, Retry, Re-Run, Freigabeanträge oder andere operative Schreibaktionen.
- Automatische Abhilfemaßnahmen oder selbstständige Governance-Änderungen.
- Vollständige Unternehmens-/Programmübersichten ohne belastbare Metadaten.
- Umfangreiche Graphvisualisierung ohne konkrete Nutzeraufgabe.
- Native Desktop-Anwendung als zusätzliche Verpackung.
- Mehrserverbetrieb und Hochverfügbarkeit ohne konkrete Betriebsanforderung.
- Kryptografisch signierte beziehungsweise besonders archivierte Auditpakete ohne festgelegtes Anforderungsprofil.

Diese Punkte sind nicht ausgeschlossen. Sie benötigen jeweils einen abgegrenzten Umfang und passende Daten-, Berechtigungs- und Annahmeregeln.

### 14.3 Übergang vom bestehenden Viewer

Bestehende Ansichten und Links während der schrittweisen Integration berücksichtigen. Eine neue Ansicht zunächst gegen dieselben angenommenen Quelldaten prüfen. Erst bei ausreichender Funktionsabdeckung und entsprechendem Auftrag einen bisherigen Einstieg ablösen.

Für die Nutzerprüfung reichen zunächst repräsentative Aufgaben: Engineering versteht einen fehlgeschlagenen oder unbekannten Prüfstand; Audit kann die zugehörige Evidenz nachvollziehen und eine Bewertung speichern; Betrieb kann eine Intake-Störung eingrenzen. Die Prüfung soll zeigen, ob Zustand, Ursache und nächster Schritt verständlich sind.

## 15. Offene Entscheidungen und ihre Fälligkeit

| Frage | Vorläufige Arbeitsannahme | Spätestens klären |
| --- | --- | --- |
| Welcher Consumer wird zuerst angebunden? | Ein tatsächlich vorhandener Consumer mit nachvollziehbarer Ergebnis-/Nachweiskette | WP-CC-00 |
| Welche vorhandenen Schemas/Funktionen können direkt verwendet werden? | AXIOM-Verträge haben Vorrang vor neuen Darstellungsmodellen | WP-CC-00 |
| Bleibt die Anwendung im bestehenden Repository? | Modular im vorhandenen Repository beginnen, sofern passend | WP-CC-00 |
| Welcher IdP und welche Rollen/Scopes gelten? | Vorhandenen Unternehmensdienst nutzen | Vor geschütztem gemeinsamem Zugriff in WP-CC-02 |
| Wie wird AXIOM tatsächlich remote erschlossen? | Definierter Adapter; keine ungeprüfte Freigabe der lokalen Workbench | WP-CC-00 / WP-CC-02 |
| Welche Laufmeldungen stehen tatsächlich zur Verfügung? | Vorhandene Provider-/Collector-Meldungen inventarisieren | Vor WP-CC-04 |
| Wie wird die tatsächliche Governance-Version nachgewiesen? | Aus dem jeweiligen Lauf/Nachweis, nicht nur aus Konfiguration | WP-CC-00; vervollständigen in WP-CC-04 |
| Was ist der genaue Auditumfang? | Bewertungen, Feststellungen, Maßnahmen und festgehaltener Prüfstand | Vor WP-CC-03 |
| Welche Aufbewahrung, Exporte und Signaturen werden benötigt? | Für den Pilot gezielt festlegen; keine pauschalen Compliance-Zusagen | Vor betrieblicher Auditfreigabe |
| Welche Daten sind öffentlich, intern oder besonders beschränkt? | Bestehende Sichtbarkeitsgrenzen beibehalten | Vor jedem betroffenen Datenanschluss |
| AMD64, ARM64 oder beide? | Serverprofil AMD64; ARM nach tatsächlichem Bedarf | WP-CC-01 / Pilotprofil |
| Kontrollierter Internetzugang oder abgeschottetes Netz? | Betrieb auf eigener Infrastruktur; externen Bedarf explizit erfassen | Vor WP-CC-06 |
| Datenbankcontainer oder vorhandene Datenbank? | Beide durch Konfiguration ermöglichen, eine Variante zuerst abnehmen | WP-CC-03 |
| Verfügbarkeit, Wiederherstellungsziele und Kapazität? | Zunächst einzelner Server; keine unbelegte Hochverfügbarkeitszusage | Vor WP-CC-06 |
| Welche Sprachen und Organisationsfilter? | Deutsche Oberfläche als Ausgangspunkt; weitere Bedürfnisse prüfen | Während Pilotgestaltung |

Offene Themen sollen den jeweils betroffenen Schritt konkretisieren. Unabhängige Arbeiten können weitergeführt werden, solange die vorhandenen Anforderungen und Zugriffsgrenzen gewahrt bleiben.

## 16. Vorgeschlagene Ablage im Repository

Die endgültige Struktur folgt den vorhandenen Projektkonventionen. Eine mögliche Aufteilung ist:

| Bereich | Möglicher Pfad | Hinweis |
| --- | --- | --- |
| Frontend | `apps/control-center/` | Komponenten, Navigation, API-Client und UI-Tests. |
| Neue Management-API | `services/control-center-api/` | Beispielpfad; vorhandene Python-Paketstruktur bevorzugen. |
| Fachliche Adapter | Innerhalb vorhandener Bibliotheken oder des API-Pakets | Kein zweiter Governance-Kern. |
| Bereitstellung | `deploy/control-center/` | Dockerfiles, Compose und Konfigurationsbeispiele. |
| Architektur/Entscheidungen | Bestehender ADR-Bereich | Wiederverwendung und Abweichungen nachvollziehbar festhalten. |
| Betriebsanleitung | `docs/operations/guides/` | Installation, Identität, Konfiguration, Sicherung und Diagnose. |
| Dieses Dokument | `docs/operations/planning/AXIOM_Control_Center_Codex_Handover_v0_1.md` | Vorgeschlagener Zielpfad für eine spätere Übernahme; bislang nicht in das Repository geschrieben. |

Generierte Viewer-Dateien bleiben Build-Ausgaben. Einen Repository-Split oder großflächige Umstrukturierungen nicht allein aus diesen Beispielpfaden ableiten.

## 17. Kopierbarer Startauftrag für Codex

Der folgende Text kann zusammen mit dieser Datei für einen späteren Entwicklungsauftrag verwendet werden:

```text
Lies AXIOM_Control_Center_Codex_Handover_v0_1.md und die geltenden
Projektvorgaben des AXIOM-Repositories, insbesondere AGENTS.md und relevante ADRs.

Beginne mit WP-CC-00. Prüfe den aktuellen Commit und gleiche Bestand,
fachliche Verträge, Workbench-Grenzen und vorhandene Tests mit dem Dokument ab.
Trenne bestätigte Ziele, technische Empfehlungen und aktuelle Implementierung.

Erarbeite danach den kleinsten durchgängigen ersten Entwicklungsumfang:
React-/TypeScript-Oberfläche und Python-Management-API in Docker Compose,
die für einen echten Consumer den Ablauf Repository → Ergebnis/Control →
gebundener Nachweis darstellen. Nutze vorhandene AXIOM-Funktionen und Schemas.
Falls die empfohlene Technologie dem aktuellen Projektstand widerspricht,
dokumentiere die konkrete Abweichung und ihren Grund.

Stelle geschützte reale Daten erst mit passender Authentifizierung und
serverseitiger Berechtigungsprüfung bereit. Behandle fehlende Daten,
Trust, Replay, Freshness, offizielle Ergebnisse und Laufaktivität getrennt.
Erfinde keine Live-Ereignisse oder nicht nachgewiesene Nachweisbindungen.

Lege Änderungen in nachvollziehbaren, kleinen Schritten an und prüfe die
relevanten Abnahmeszenarien. Berichte, was real implementiert, was geprüft,
was noch simuliert und was offen ist. Auditpersistenz, weitere Ansichten
und Betriebsereignisse folgen entsprechend den abgegrenzten Arbeitspaketen.

Übernimm Merge-, Veröffentlichungs- und Betriebsaktionen nur im Umfang
des jeweils gültigen Auftrags und der bestehenden Projektvorgaben.
```

## 18. Nachweise für eine spätere Entwicklungsübergabe

Eine abgeschlossene Entwicklungsstufe sollte mindestens diese Angaben liefern:

- Geprüfter Ausgangscommit und umgesetzte Arbeitspaket-/Anforderungs-IDs.
- Architekturentscheidung sowie begründete Abweichungen von dieser Arbeitsbasis.
- Implementierter Umfang mit klarer Unterscheidung zwischen echten Daten und Fixtures.
- Verwendete fachliche Quellen und Nachweisbindungen.
- Dokumentierter Start und die für diesen Stand benötigte Konfiguration.
- Relevante Prüfungsergebnisse einschließlich bekannter Grenzen.
- Bei persistenten Audits: Migration, Backup/Restore, Berechtigungen und Snapshot-Verhalten.
- Nächster sinnvoller Schritt ohne verdeckte Funktions- oder Compliance-Versprechen.

Der Fortschritt soll anhand tatsächlich erfüllter Abläufe und Abnahmekriterien bewertet werden, nicht anhand der Zahl neu gestalteter Seiten.

## 19. Quellen und Referenzen

### 19.1 Projektquellen

Die Projektbeobachtungen stammen aus der vorherigen Prüfung im Rahmen dieses Gesprächs. Verlinkte Dateien auf `main` können sich ändern. Für die Implementierung sind die tatsächlich gelesenen Versionen und der Commit zu dokumentieren.

- **R1 – Governance Viewer App:** Aufbau, Datenmodell, Generierung, Grenzen und Weiterentwicklung.
- **R2 – Viewer-Quellcode:** Ausgangspunkt für Wiederverwendung und UI-Analyse.
- **R3 – Governance Review Workbench ADR:** Abgrenzung des lokalen Workbench-Profils.
- **R4 – Linux-VM-Installation:** Bisheriges Betriebsprofil und Zugangsmodell.
- **R5 – Governance-as-Code-Systemarchitektur:** Einordnung von Runtime, Integrationen, Nachweisen und Darstellung.

[R1]: https://github.com/joku-dev/devsecops-governance-framework/blob/main/docs/operations/guides/governance-viewer-app.md "AXIOM Governance Viewer App"
[R2]: https://github.com/joku-dev/devsecops-governance-framework/tree/main/apps/governance-viewer "AXIOM Viewer-Quellcode"
[R3]: https://github.com/joku-dev/devsecops-governance-framework/blob/main/docs/operations/planning/governance-review-workbench-adr.md "Governance Review Workbench ADR"
[R4]: https://github.com/joku-dev/devsecops-governance-framework/blob/main/docs/operations/guides/linux-vm-installation.md "Linux-VM-Installation"
[R5]: https://github.com/joku-dev/devsecops-governance-framework/blob/main/docs/governance/architecture/governance-as-code-system-architecture.md "Governance-as-Code-Systemarchitektur"

Weitere im bisherigen Kontext identifizierte Prüfpunkte im Repository: `scripts/lib/viewer_app.py`, `scripts/lib/viewer_technical.py`, `scripts/generate_status_viewer.py`, `scripts/serve_governance_workbench.py` sowie die vorhandenen Ergebnis-/Assurance-/Staging-Verzeichnisse unter `status/`. Namen und Struktur am aktuellen Commit bestätigen.

### 19.2 Technische Primärquellen

Die Links dienen der nachvollziehbaren Technologieauswahl. Sie bescheinigen keine bereits erreichte Eigenschaft der neuen Anwendung. Die technischen Empfehlungen beruhen auf der bisherigen Diskussion und den zum Planungszeitpunkt geprüften Herstellerdokumentationen.

- [T1 – React: Aufbau einer Anwendung](https://react.dev/learn/build-a-react-app-from-scratch)
- [T2 – Vite: statische Bereitstellung](https://vite.dev/guide/static-deploy.html)
- [T3 – Carbon: React-Komponenten](https://www.carbondesignsystem.com/getting-started/developing/carbon-core/react)
- [T4 – FastAPI: OpenAPI, Validierung und Funktionen](https://fastapi.tiangolo.com/features/)
- [T5 – PostgreSQL: Eigenschaften](https://www.postgresql.org/docs/current/intro-whatis.html)
- [T6 – MDN: Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)
- [T7 – OpenID Foundation: OpenID Connect](https://openid.net/developers/how-connect-works/)
- [T8 – Docker Compose im Produktionsbetrieb](https://docs.docker.com/compose/how-tos/production/)
- [T9 – Docker Compose: Secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
- [T10 – Docker: Volumes](https://docs.docker.com/engine/storage/volumes/)
- [T11 – Docker: Multi-Plattform-Builds](https://docs.docker.com/build/building/multi-platform/)
- [T12 – OPA: Management und Architektur](https://www.openpolicyagent.org/docs/management-introduction)
- [T13 – Apple Human Interface Guidelines](https://developer.apple.com/design/human-interface-guidelines)
- [T14 – W3C: WCAG 2.2](https://www.w3.org/TR/WCAG22/)

[T1]: https://react.dev/learn/build-a-react-app-from-scratch
[T2]: https://vite.dev/guide/static-deploy.html
[T3]: https://www.carbondesignsystem.com/getting-started/developing/carbon-core/react
[T4]: https://fastapi.tiangolo.com/features/
[T5]: https://www.postgresql.org/docs/current/intro-whatis.html
[T6]: https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events
[T7]: https://openid.net/developers/how-connect-works/
[T8]: https://docs.docker.com/compose/how-tos/production/
[T9]: https://docs.docker.com/compose/how-tos/use-secrets/
[T10]: https://docs.docker.com/engine/storage/volumes/
[T11]: https://docs.docker.com/build/building/multi-platform/
[T12]: https://www.openpolicyagent.org/docs/management-introduction
[T13]: https://developer.apple.com/design/human-interface-guidelines
[T14]: https://www.w3.org/TR/WCAG22/

## 20. Änderungshistorie

| Version | Datum | Änderung |
| --- | --- | --- |
| 0.1 | 2026-12-03 | Erster konsolidierter Übergabestand aus der Diskussion: Ziele, Mockup-Grenzen, Dashboard-Integration, Architekturvorschlag, Docker-Betrieb, Audits, Arbeitspakete und Abnahmekriterien. |
