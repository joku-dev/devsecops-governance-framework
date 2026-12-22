# AXIOM V2.1 – vollständige Messbaseline und Nachweiszuordnung

**Baseline 1.0 · Methode 0.2.0 · Stand 12.12.2026, 10:53 Uhr (Europe/Berlin)**

**Branch:** `feat/axiom-v2.1` · **Revision:** `27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045` · **Goal:** `AXIOM-V2.1-FUNCTIONAL-PARITY-001`

## 1. Ergebnis und Bedeutung

Diese rückwirkend aufgebaute Baseline erfasst das vollständige hergeleitete Ergebnisvertragsmodell einschließlich verpflichtender Querschnittsgates. Sie enthält 32 technische Ergebnisverträge: 29 für den lokalen Entwicklungsmeilenstein und alle 32 für das vollständige V2.1-Goal. Lokale Anmeldung darf simuliert werden. Die Auswahl und Qualifikation des echten Identity Providers bleibt beim vollständigen Goal offen.

Alle 210 ursprünglichen Inventargegenstände sind auf bestehende Dienste und Ergebnisverträge abgebildet. Ihre Positiv-/Negativreferenzen sind erhalten; tatsächliche Ausführungsbelege und reine Testdefinitionen bleiben getrennt. Das vorhandene Inventar meldet 180 partial, 30 pending und keine fachliche Abnahme. Diese Ledgerangaben werden nicht in Prozentfortschritt umgerechnet.

| Profil | Ergebnisverträge | Vollständig technisch belegt | Noch nicht vollständig belegt | Pflichtkriterien | Meilenstein |
| --- | ---: | ---: | ---: | ---: | --- |
| Lokaler Entwicklungsmeilenstein | 29 | 17 | 12 | 58 | Offen; zusätzliche Pflichtgates gelten |
| Vollständiges V2.1-Goal | 32 | 16 | 16 | 65 | Offen; zusätzliche Pflichtgates gelten |

**Die Zähler messen vollständig belegte Ergebnisverträge.** Sie sind keine Aussage über den Anteil geschriebenen Codes, bereits investierten Aufwand, verbleibende Zeit oder Token. Ein nicht vollständig belegtes Ergebnis kann bereits weitgehend implementiert sein. Fehlgeschlagene Ausführung, konkrete Anschlusslücke und fehlender Nachweis werden einzeln bezeichnet.

Goal und Nutzerauftrag sind verbindliche Quellen. Die 32er Zerlegung und die gleichen Gewichte sind erstmals hier abgeleitet und deshalb im Skill als `proposed` gekennzeichnet. Der vollständige Pflichtkatalog ist zugeordnet; die genaue reale Zielmatrix ist noch nicht vollständig festgelegt. Der Rechner liefert daher keine vereinbarte Gesamtfertigstellungsquote. Seine ausdrücklich vorläufigen Vertragsanteile sind nur Modellwerte der hier gewählten Zerlegung.

Lokaler Vertragsmodellwert: **58.6 %**; vollständiger Vertragsmodellwert: **50.0 %**. Beide Profile überlappen und dürfen weder addiert noch als Aufwandseinheiten verglichen werden.

Die Source-Revision ist gegenüber der vorausgegangenen Bewertung unverändert. Neu sind die vollständige Messdefinition und die genaue Nachweiszuordnung. Historische Prozentwerte, Startzeiten oder Tokenverbräuche werden nicht rückwirkend erfunden.

Quellen: [verbindliches V2.1-Goal](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [vorhandenes Coverage-Ledger](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/generated/reports/axiom-v2.1-functional-coverage.json) · [Integrations-PR #450](https://github.com/joku-dev/devsecops-governance-framework/pull/450).

## 2. Zwei getrennte Endpunkte

| Gegenstand | Lokales Profil | Vollständiges Goal |
| --- | --- | --- |
| Fachlogik, Quellen, Bewertung, Ergebnisse, Governance | Erforderlich; kontrollierte Testdaten und passende technische Prüfprofile | Dieselben Verträge plus tatsächlich benötigte reale Autoritäts-/Zielqualifikation |
| Anmeldung | Simulierter/Test-IdP zulässig; Rollen, Sitzungen, CSRF, Callback- und Repositorygrenzen bleiben Pflicht | Benannter realer IdP, Rollen und Zieltransport tatsächlich qualifiziert |
| SCM und CI | Verbundene Adapterverträge und kontrollierte technische Wirkungsnachweise | Zusätzlich reale benötigte SCM-/CI-Ziele, Versionen, Zugänge und Kombinationen |
| Betrieb | Signierte isolierte Mac-/Linux-Pakete, Migration, Backup/Restore, Update und Wiederanlauf bleiben Pflicht | Benannte erforderliche Zielprofile plus fachliche/betriebliche Annahme |
| Lifecycle | Synthetischer gebundener TEST-ONLY-Consent/-Action-Nachweis kann technischen Vertrag erfüllen | Zusätzlich echte erforderliche Consumer-/Producer-/Consent-/Action-Ressourcen; O19-C3-FULL |
| Lieferung | Reviewbarer Integrations-PR und gültige technische Pflichtgates | Dieselben Lieferpflichten plus erforderliche menschliche Annahme; kein neu erfundener Mergezwang |
| Produktivaktivierung / neue Durchsetzung | Keine durch die Messung erteilte Autorität | Gesonderte bedingte Entscheidung; Entwicklung muss dafür nicht produktiv aktiviert werden |

Der lokale Meilenstein ist hier konservativ als vollständiger fachlicher und operabler Entwicklungsstand definiert. Er ist umfangreicher als eine einzelne Demo auf einem Laptop. Nur die ausdrücklich dokumentierten Zielqualifikationen werden getrennt geführt; Sicherheits- oder Betriebsanforderungen werden nicht wegen simulierter Anmeldung gestrichen. Die Nachweise betreffen den geprüften Branch und benannte CI-/Testumgebungen, nicht ungeprüfte lokale Änderungen auf dem persönlichen Mac.

## 3. Messregeln und Gültigkeit der Nachweise

Jeder Ergebnisvertrag hat das unveränderte Gewicht 1. Er zählt erst, wenn alle für sein Profil verpflichtenden Kriterien anwendbar bestanden sind. Teilweise erfüllte Kriterien geben keine Bruchteile. Planungsvoraussetzungen werden von harten Verifikationsabhängigkeiten getrennt; ein fehlender späterer Gesamtjourney entwertet nicht automatisch einen eigenständig belegten Komponentenvertrag.

Die obligatorischen Gates G01–G06 und H01 führen Konfigurationsstand, Traceability, aktuelle Validierung/Sicherheit, geschützte Artefakte, Review/Lieferung, Zielmatrix und menschliche Annahme. Sie erzeugen keine zusätzlichen Produktpunkte. Ein offener oder fehlgeschlagener Pflichtgate verhindert den Meilenstein auch bei vollständig belegten technischen Ergebnisverträgen. H02 ist die nicht ausgelöste Grenze für gesonderte Produktivhandlungen.

CI testete den Merge-Commit `7d7a7d6efb371195642add6c2973c27c797ee380`; der bewertete Branch-HEAD ist `27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045`. Beide haben den nachgeprüften Quellbaum `0987bb6698c418f8cfff0c6fad242814425758bd`. Die Commit-Identitäten sind verschieden, die hier relevanten Source-/Test-/Konfigurationsbytes identisch. Jede wiederverwendete CI-Aussage behält ihre konkrete Umgebung und Begrenzung.

Eine Testdefinition erhält Ausführungsbezug nur, wenn passende Discovery, erfüllte Skipbedingungen und der tatsächlich erfolgreiche aktuelle Lauf zusammenpassen. Das ist gegebenenfalls eine aus der erfolgreichen Suite hergeleitete Ausführung einzelner enthaltenen Fälle; einzeln gelesene ausführliche Testfalllogs werden nicht pauschal behauptet. Gesamtzahlen wie 1.257 oder 711 sind keine Goal-Abnahme.

Historische installierte Mac-/DOCX-/Lifecycle-Nachweise sind als historische Quellen erhalten. Ohne genaue Bindung von Payload, Abhängigkeiten, Code und Umgebung werden sie nicht als aktuelle Paketqualifikation gezählt. Ein fehlender aktueller DOCX-Lauf bedeutet nicht, dass der vorhandene Renderer fehlt.

## 4. Vollständige Ergebnisübersicht

| ID | Ergebnisvertrag | Lokal | Voll | Wichtigster Befund / nächste Schließung |
| --- | --- | --- | --- | --- |
| AX21-O01 | Anbieterneutralen Kern über ausdrückliche Fähigkeiten erweitern | Belegt | Belegt | Dritter Testadapter, getrennte Git-/SCM-/CI-Verträge und vertrauenswürdige Auswahl belegt. |
| AX21-O02 | Änderungsvorschlag am exakten Git-/SCM-Gegenstand kontrolliert liefern | Belegt | Belegt | Exakte Draftlieferung, unabhängiger Readback, Drift-/Widerrufs-/Unklarheitsfälle im kontrollierten Profil belegt. |
| AX21-O03 | CI-Lauf-, Job- und Versuchskontext korrekt beobachten | Belegt | Belegt | Gebundene Lauf-/Versuchsbeobachtung über echte CLI/API-/Workerpfade; unbekannte Providerfakten bleiben unbekannt. |
| AX21-O04 | CI-Artefakte begrenzt und sicher in die Evidenzaufnahme überführen | Belegt | Belegt | Begrenzte sichere Archiv-/Memberaufnahme; zusätzlich echte GitHub-Transportqualifikation im engen Scope. |
| AX21-O05 | Originale und Evidenz als geschützte unveränderliche Nachweise erhalten | Belegt | Belegt | Verschlüsselte Originale, Receipts und Integritätsverweigerungen mit dauerhaftem Wiederlesen belegt. |
| AX21-O06 | Dokumentquellen mit Identität, Version und Fundstellen aufnehmen | Belegt | Belegt | Erhaltene Text-/Markdown-/DOCX- und XLSX-Kandidatenwege mit Identität, Originalen und Formatgrenzen belegt. |
| AX21-O07 | Quellversionen vergleichen und gebundene Reviewempfehlung liefern | Belegt | Belegt | Gebundener Versionsvergleich und beratender Review belegt; formale Adoption gehört O08. |
| AX21-O08 | Berechtigte Quellenentscheidung bis zur wirksamen Bewertung durchführen | Teilbelegt / offen | Teilbelegt / offen | Ownerentscheidung → formaler Fall/Register → wirksame Policy → veränderte Bewertung samt Gegenfällen offen. |
| AX21-O09 | Freigegebene Modelle und Baselines mit unveränderter Semantik verwenden | Teilbelegt / offen | Teilbelegt / offen | 16/46-/Architekturmodellbindung und Guards belegt; tatsächlicher Schutz historischer Artefakte noch separat nachzuweisen. |
| AX21-O10 | Benötigte DevSecOps-Bewertungen über gemeinsame Dienste ausführen | Belegt | Belegt | 16 freigegebene / 46 Arbeitskontrollen mit tatsächlichem OPA- und V1-Vergleich belegt. |
| AX21-O11 | Architektur-Gates und Findings über den gemeinsamen Dienst bewerten | Belegt | Belegt | Vier Architektur-Gates mit Findings belegt; keine Einzelmarker-Compliance behauptet. |
| AX21-O12 | Scanner- und Messnachweise an Originalbelege binden und bewerten | Belegt | Belegt | Gemessene Bewertungsprofile mit Originalbindung und Negativfällen belegt; reale Producerherkunft separat. |
| AX21-O13 | Fachliche Ergebnisse konsolidieren und konsistente Berichte liefern | Belegt | Belegt | Vorhandene Konsolidierung und vollständige Reports belegt; Intake und reale Autorität bleiben separat. |
| AX21-O14 | Benötigte Ergebnistypen vollständig in Ergebnis- und Historienabläufe aufnehmen | Anschluss fehlt | Anschluss fehlt | Manuelle native Ergebnispfade belegt; erforderlicher Measured-/Consolidated-Intake fehlt im aktuellen Profilset. |
| AX21-O15 | Durchgängige Lineage und Auditbezüge erhalten | Teilbelegt / offen | Teilbelegt / offen | Einzelne Lineage-/Parent-/Historienbindungen belegt; vollständige wirksame Quellentscheidung bis Ergebnis offen. |
| AX21-O16 | Trust sowie unabhängigen Producer-/Checkout-Kontext korrekt bewerten | Teilbelegt / offen | Teilbelegt / offen | Konservative Trustgrenzen belegt; unabhängiger Producer-/Checkout-/Versuchskontext noch nicht vollständig verbunden. |
| AX21-O17 | Replay und Attestierungen im richtigen historischen Kontext prüfen | Teilbelegt / offen | Teilbelegt / offen | Vorhandene Replay-/Attestationkerne und Guards belegt; Anschluss der neuen Ergebnisprofile bleibt not_evaluated. |
| AX21-O18 | Collector- und Workerarbeit dauerhaft mit kontrollierten Fehlerpfaden ausführen | Belegt | Belegt | Collect-CI → dauerhafter Worker → EvidenceStore → OPA-Bewertung und kontrollierte Fehlerpfade belegt. |
| AX21-O19 | Findings, Maßnahmen und Ausnahmen kontrolliert schließen und wieder öffnen | Belegt | Teilbelegt / offen | Synthetischer bestehender Lifecycle inklusive Close/Reopen belegt; reale Autoritätsressourcen nur im Vollziel zusätzlich offen. |
| AX21-O20 | Erforderliche Bedienwege zeigen dieselben gespeicherten fachlichen Ergebnisse | Teilbelegt / offen | Teilbelegt / offen | Geschützte UI/API-Teilabläufe belegt; vollständiger Source→Review→Fachresultat-Pilot als zusammenhängender Lauf offen. |
| AX21-O21 | Gemeinsame Anmeldung, Rollen und Sitzungsgrenzen wirksam durchsetzen | Belegt | Belegt | Gemeinsame simulierte Anmeldung mit getrennten Rollen, Sitzungen und Negativfällen belegt; echter IdP kein lokaler Blocker. |
| AX21-O22 | Das aktuelle Runtimepaket signiert und integritätsgeprüft aufnehmen | Belegt | Belegt | Aktuelle signierte Testpaketaufnahme und Integritäts-/Signierer-/Pfadgegenproben belegt. |
| AX21-O23 | Aktuelles Paket isoliert auf macOS betreiben | Teilbelegt / offen | Teilbelegt / offen | Aktueller isolierter Mac-Paketlauf fehlt als gebundener Beleg; Source-Matrix und historische Pakete ersetzen ihn nicht. |
| AX21-O24 | Aktuelles Paket isoliert auf Linux betreiben | Teilbelegt / offen | Teilbelegt / offen | Native Ubuntu24.04 amd64/arm64-Installation belegt; konkrete Transportprofilpräzisierung und harte Drop-in-Gegenprobe noch offen. |
| AX21-O25 | Zustands- und Schemakompatibilität kontrolliert migrieren | Belegt | Belegt | Benannte native Paket-/Zustandsübergänge und Erhalt der Historie belegt; keine generische Schema1→2-Migration behauptet. |
| AX21-O26 | Kontrolliertes Backup in frische SQLite-/PostgreSQL-Ziele wiederherstellen | Belegt | Belegt | Eigenständiger quiescent Freshrestore auf SQLite und echtem PostgreSQL17 mit positiven/negativen Fällen belegt. |
| AX21-O27 | Paketwechsel, Zulassung und Wiederanlauf ohne Datenverlust durchführen | Prüflauf fehlgeschlagen | Prüflauf fehlgeschlagen | Vollständiger nativer A→B-Lauf scheitert nach 1800 s vor B-Zulassung; Ursache und spätere Gegenprobe offen. |
| AX21-O28 | Betriebsbereitschaft und Kapazitätsgrenzen nachvollziehbar feststellen | Teilbelegt / offen | Teilbelegt / offen | Readiness-/Onboarding-/Kapazitätsteilwirkungen belegt; vollständiges erforderliches Betriebsprofil noch nicht qualifiziert. |
| AX21-O29 | Erforderliche Dokumentation und Authoring-/Demoberichte konsistent ableiten | Teilbelegt / offen | Teilbelegt / offen | Dokument-/Demo-/Exportteilwirkungen belegt; vollständige Ausgabematrix und aktuelle DOCX-Anwendbarkeit offen. |
| AX21-O30 | Die benötigten realen SCM-Zielprofile qualifizieren | – | Teilbelegt / offen | Benötigte reale SCM-Zielmatrix und tatsächliche Draft-/Readbackqualifikation offen. |
| AX21-O31 | Die benötigten realen CI-Zielprofile und SCM/CI-Kombinationen qualifizieren | – | Teilbelegt / offen | Realer GitHub-Artefakttransport teilweise belegt; vollständige echte CI-/SCM-Kombinationen offen. |
| AX21-O32 | Echten Identity Provider und erforderliche Zieltransportgrenze qualifizieren | – | Teilbelegt / offen | Echter IdP und reales Transportziel gemäß Nutzerentscheidung später festzulegen und zu qualifizieren. |

## 5. Alle Pflichtkriterien mit Nachweiszuordnung

Die folgenden Kriterien bilden das Prüfsoll. „Unknown“ bezeichnet eine noch nicht vollständig nachgewiesene Pflicht; vorhandene Teilbelege bleiben zugeordnet. „Fail“ bezeichnet eine konkret nachgewiesene Nichterfüllung: bei O14-C1 durch Codeprüfung des fehlenden Intakeprofils, bei O27-C1 durch den fehlgeschlagenen nativen Lauf. O14 wird ausdrücklich nicht als roter CI-Test ausgegeben. Prüfungen können mehrere Verträge belegen, ohne deren Gewichte zu vervielfachen.

### AX21-O01 – Anbieterneutralen Kern über ausdrückliche Fähigkeiten erweitern

**Grenze:** Gemeinsame Fach-/Joblogik arbeitet über explizite Ports; die konfigurierten SCM- und CI-Achsen können verschieden sein. Konkrete reale Anbieterqualifikation gehört zu O30/O31.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L597-L605) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** Keine eigenständige Voraussetzung festgelegt. Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O01-C1 (local/full) — PASS**

Ein zusätzlicher Testadapter verwendet denselben Kern ohne Anbieterzweige in Fach-/Joblogik; Git-Transport, SCM und CI bleiben unterscheidbare Verträge.

**Bewertung:** Ein weiterer CI-Backendadapter führt über denselben Registry-/Application-/Worker-/EvidenceStore-Pfad aus; getrennte CIRegistry, SCM-API und GitWorkspace-Verträge sind vorhanden und werden verwendet.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L112) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L99) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L215) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_operations.py#L53) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_operations.py#L136) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/application.py) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/ci.py) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/portable_intake/operations.py)

**Noch erforderlich:** Reale neue Backend-/Zielqualifikation bleibt O30/O31; kein Produktivpass durch Testadapter.

**AX21-O01-C2 (local/full) — PASS**

Nur vertrauenswürdige Konfiguration wählt Module, Endpunkte und Credentials; fehlende oder nicht unterstützte Fähigkeiten werden ausdrücklich verweigert.

**Bewertung:** Module und Credentials werden aus vertrauenswürdiger Konfiguration gebunden; Payload kann Anbieter/Adapter/Endpunkt/Blockingmodus nicht beliebig auswählen. Fehlender oder unbekannter Provider wird ausdrücklich verweigert.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L99) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L125) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L214) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L297) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L97)

**Noch erforderlich:** Keine fehlende lokale Vertragswirkung identifiziert; reale Credentials/Targets bleiben getrennt.

### AX21-O02 – Änderungsvorschlag am exakten Git-/SCM-Gegenstand kontrolliert liefern

**Grenze:** Exakte Revision/Tree lesen und eine berechtigte Änderung als überprüfbaren Draft-PR/MR ausführen. Tatsächlicher Anbieterbetrieb ist O30; eigene V2.1-PR-Lieferung ist Gate G05.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L599-L600) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O01 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O02-C1 (local/full) — PASS**

Vorschlag, Basisrevision und freigegebener Inhalt bleiben identisch gebunden; Git-Transport und Repository-/Review-API werden getrennt verwendet.

**Bewertung:** Exakter Plan, Basisrevision und Kandidatenbytes werden an den gesondert freigegebenen Draft gebunden. Vorhandener GitWorkspace und SCM-API haben getrennte reale lokale beziehungsweise Provider-Double-Verträge.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_workflow.py#L144) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L220) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L266) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_operations.py#L136) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_operations.py#L162)

**Noch erforderlich:** Reale Remote-Git-/SCM-Zielabnahme nicht eingeschlossen; O30.

**AX21-O02-C2 (local/full) — PASS**

Ein erfolgreicher Draft wird unabhängig zurückgelesen; geänderter Plan, veraltete Basis, widerrufene Berechtigung und unklarer Schreibausgang führen zu definierter Verweigerung bzw. Aufklärung.

**Bewertung:** Draft wird rückgelesen; verlorene Antworten werden durch exakte Reconciliation aufgeklärt, nicht durch blinde Neuanlage. Baseline-/Parent-/Planänderung und Reviewerwiderruf verhindern Writes.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L308) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L322) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L335) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_providers.py#L250) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_workflow.py#L208) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_workflow.py#L218) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_workflow.py#L237)

**Noch erforderlich:** Reale Providerfehlerszenarien bleiben O30.

### AX21-O03 – CI-Lauf-, Job- und Versuchskontext korrekt beobachten

**Grenze:** Typisierte CI-Beobachtung mit expliziter Anbietersemantik; umfasst keine Behauptung über nicht vom Provider gelieferte Bindungen.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L601-L605) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O01 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O03-C1 (local/full) — PASS**

Repository/Projekt, Revision, Lauf und Versuch sind gemäß dokumentierter Providersemantik gebunden und erreichen den gemeinsamen Dienst über CLI/API/Worker.

**Bewertung:** Repository-/Run-/Revision-/Attemptkontext wird gemäß GitHub-/GitLab-Semantik beobachtet und über tatsächliche CLI/API-Submission und Worker an gemeinsame Dienste geliefert.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L82) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L281) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_profile_facts.py#L20) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_runtime_api.py#L111)

**Noch erforderlich:** Provider-Double-Vertrag; reale zusätzliche CI-Profile O31.

**AX21-O03-C2 (local/full) — PASS**

Falsche Subjekte, Drift, Zugriffsfehler und nicht unterstützte Fähigkeiten werden erkannt; unbekannte Job-/Versuchsbindungen bleiben unbekannt.

**Bewertung:** Falsche Repos, Revisionen, Runs und Attempts sowie fehlende Adapter/Zugriffe und Responses werden verweigert. GitLab-Snapshotsemantik und unbekannte GitHub-Artefaktattempts werden nicht ergänzt.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L134) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L142) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L154) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L229) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L306) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_profile_facts.py#L46) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_ci_artifact_https.py#L90)

**Noch erforderlich:** Kein unabhängiger Producer-/Checkout-Nachweis dadurch; O16.

### AX21-O04 – CI-Artefakte begrenzt und sicher in die Evidenzaufnahme überführen

**Grenze:** Katalogisieren und Herunterladen tatsächlicher Bytes mit Begrenzung/Archivprüfung bis zur Evidenzaufnahme; unabhängige Produzentenherkunft gehört zu O16.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L652-L652) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O03 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O04-C1 (local/full) — PASS**

Ein abgeschlossener passender Lauf/Job liefert ein tatsächlich aufgenommenes Archiv und dessen Mitglieder mit erhaltenem Subjekt-/Digestbezug.

**Bewertung:** Archiv und Mitglieder werden an den beobachteten Lauf gebunden, über den echten dauerhaften Worker aufgenommen und nach Reopen mit identischen Bytes gelesen. Zusätzlich reale GitHub-Artefaktaufnahme vorhanden.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Actual GitHub API and artifact storage with ephemeral GitHub Actions token; disposable runtime adapter/worker/EvidenceStore; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-012](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468384)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L87) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L149) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L179)

**Noch erforderlich:** GitHub liefert keine unabhängige Job-/Attemptbindung; dieser bekannte unknown-Zustand bleibt erhalten, statt als voller Provenienzbeleg zu zählen.

**AX21-O04-C2 (local/full) — PASS**

Größen-, Zeit-, Seiten- und Redirectgrenzen werden wirksam geprüft; manipulierte Digests, gefährliche Archive, Drift und Credentialweitergabe werden abgewiesen.

**Bewertung:** Provider- und Archivgrenzen sind mit Positiv-/Negativfällen für Seiten, Digests, Expansion, Pfade/Links, Redirectcredentials, Abbruch und echte HTTPS-Zeitgrenzen ausgeführt.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L104) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L117) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L125) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L235) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L249) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L266) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_ci_artifact_https.py#L101) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_ci_artifact_https.py#L144) · [Bezug 9](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_ci_artifact_https.py#L152)

**Noch erforderlich:** Keine zusätzliche lokale Vertragslücke identifiziert; sämtliche realen Provider bleiben O31.

### AX21-O05 – Originale und Evidenz als geschützte unveränderliche Nachweise erhalten

**Grenze:** Dauerhafte Original-/Member-Receipts mit Integritäts- und Verschlüsselungsbindung. Quellinterpretation ist O06; übergreifende Herkunftsprojektion O15.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L652-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** Keine eigenständige Voraussetzung festgelegt. Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O05-C1 (local/full) — PASS**

Originalbytes, Digest, Quelle/Subject und abgeleitete Mitglieder sind dauerhaft gebunden und kontrolliert wieder lesbar.

**Bewertung:** Originale/Archive/Mitglieder werden verschlüsselt, mit eigenem Receipt und Quell-/Subjectkontext dauerhaft behalten und über Reopen exakt wieder gelesen; identische Bytes übertragen keine fremde Custody.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence.py#L25) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence.py#L38) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_originals.py#L40) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_originals.py#L54) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_original_custody.py#L32) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_original_custody.py#L60) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L149)

**Noch erforderlich:** Keine unabhängige Producervertrauenswürdigkeit durch lokalen Receipt; O16.

**AX21-O05-C2 (local/full) — PASS**

Manipulation, falsche Subjects, unzulässige Schlüssel/Signaturen oder Referenzersetzung werden erkannt; eine importierte Behauptung erhält keine automatische Verifikation.

**Bewertung:** Manipulierte Chiffre, Receipt-, Digest-, Kontext- und Schlüsselbindungen werden verweigert; tatsächliche ML-DSA-65-Prüfung und konservative Trustgrenzen sind ausgeführt.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence.py#L54) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence.py#L64) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence.py#L155) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_crypto.py#L43) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_crypto.py#L52) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_crypto.py#L79) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_crypto.py#L111) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_originals.py#L304)

**Noch erforderlich:** Kein pauschaler Ganzdatenbank-Replayschutz; das bleibt in O17 ausdrücklich abgegrenzt.

### AX21-O06 – Dokumentquellen mit Identität, Version und Fundstellen aufnehmen

**Grenze:** Formatunabhängiger Intake einschließlich erhaltener Dokument-/Authoringwege; produktives OSCAL und Quellenablösung sind außerhalb dieses Goals.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L606-L609) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O05 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O06-C1 (local/full) — PASS**

Erforderliche bestehende Dokumentformate erzeugen nachvollziehbare Kandidaten mit Originalbytes, deklarierter Identität/Version, Herkunft und Fundstellen.

**Bewertung:** Markdown, Text und DOCX bewahren explizite Kennungen, Hierarchie/Fundstellen und Version-/Originalbindung. Bestehender XLSX-Operator erzeugt Kandidatenmapping mit Workbookdigest und kontrollierten externen Ausgaben.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L20) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L31) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L59) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L36) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L151) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L104) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_harmonized_requirements.py#L199)

**Noch erforderlich:** Produktions-OSCAL ist außerhalb Scope; kein normativer Quellenentscheid durch Import.

**AX21-O06-C2 (local/full) — PASS**

Ungültige Metadaten, fehlende Eingaben, fehlerhafte Formate/Aliase und Ressourcenüberschreitungen werden definiert verweigert; DSCB-Kennungen und Quellenautorität bleiben erhalten.

**Bewertung:** Ungültige Kodierung/Metadaten/Formate/Adapterdaten, DOCX-Expansion und unbekannte XLSX-Aliase werden vor unzulässigen Ausgaben verweigert; Autorität und DSCB-IDs werden nicht aus Metadaten erfunden.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L44) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L68) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L97) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_sources.py#L104) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L127) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L140) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_harmonized_requirements.py#L219)

**Noch erforderlich:** Keine weitere lokale Vertragslücke identifiziert.

### AX21-O07 – Quellversionen vergleichen und gebundene Reviewempfehlung liefern

**Grenze:** Versioniertes Delta und Reviewkandidat aus genau den gewählten Originalquellen; verbindliche Quellenentscheidung und deren Wirkung ist O08.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L654-L654) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O06 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O07-C1 (local/full) — PASS**

Vergleich und Empfehlung bleiben an die tatsächlichen Originalversionen und deren Fundstellen gebunden und sind über die erforderlichen Bedienwege nutzbar.

**Bewertung:** Exakter Versionsvergleich und getrennte Reviewempfehlung sind über echte HTTP- und CLI-Submission sowie dauerhafte gemeinsame Worker nutzbar und über Restart gebunden.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L53) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L211) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L104) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L180) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_case_api.py#L35)

**Noch erforderlich:** Empfehlung ist keine formale Adoption; O08 bleibt separat.

**AX21-O07-C2 (local/full) — PASS**

Falsche Versionspaare, überholte oder veränderte Bindungen werden abgewiesen; Prosa/SHALL/MUST ohne explizite Deklaration erzeugt keine normative Anforderung oder Quellenfreigabe.

**Bewertung:** Veränderte Originale/Projektionen/Comparisondigests, fremde Repos und unberechtigte Reviewer werden verweigert; freier SHALL/MUST-Text wird nicht automatisch normativ.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L198) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L223) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L134) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L172) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L143) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L151)

**Noch erforderlich:** Keine normative Übergangsbehauptung.

### AX21-O08 – Berechtigte Quellenentscheidung bis zur wirksamen Bewertung durchführen

**Grenze:** Vorhandene formale Operator-/Authoringwege dürfen die Entscheidung, Aktivierung und wirksame Ableitung tragen; keine Pflicht zu einem doppelten Runtimekern.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L654-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O07, AX21-O09, AX21-O10 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O08-C1 (local/full) — UNKNOWN**

Ein berechtigter Review-/Ownerentscheid führt über formalen Fall/Register und effektive Revision zum vorgesehenen Modell-/Policyzustand; die resultierende Bewertung zeigt die beabsichtigte Änderung.

**Bewertung:** Vorhandene Requirement-Lifecyclefunktionen aktivieren neue/änderte unveränderliche Revisionen; Source-Case liefert gebundene aktuelle Beratung.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_requirement_lifecycle.py#L96) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_requirement_lifecycle.py#L109) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_case_api.py#L35) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/source_case_support.py)

**Noch erforderlich:** Durchgehender berechtigter Ownerentscheid→formaler Fall/Register→wirksames Modell/Policy→sichtbar geänderte Bewertung ist für diesen Stand nicht belegt. Native Source-Case-Funktion meldet Adoption/Aktivierung ausdrücklich nicht ausgeführt.

**AX21-O08-C2 (local/full) — UNKNOWN**

Unberechtigte, fehlende, widersprüchliche oder veraltete Entscheidungen verändern keinen wirksamen normativen Zustand; Ablehnung und Rücknahme folgen dem bestehenden Vertrag.

**Bewertung:** Teilguards gegen fehlende Entscheidungen, ungelöste Konflikte, unzulässiges Blocking und unberechtigten Review bestehen.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_requirement_lifecycle.py#L92) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_requirement_lifecycle.py#L121) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_requirement_lifecycle.py#L85) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_requirement_lifecycle.py#L146) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L133) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L151)

**Noch erforderlich:** Für den vollständigen formalen Owner-/Register-/Policyübergang fehlen exakte Negative für fehlende/widerrufene/berechtigte Autorität, veraltete Bindungen und Rücknahme. Advisory-Verweigerung allein beweist diese formale Zustandsmaschine nicht.

### AX21-O09 – Freigegebene Modelle und Baselines mit unveränderter Semantik verwenden

**Grenze:** Kontroll-/Architekturmodell und zugelassene Baselinepakete laden/validieren; Runtimepaketaufnahme gehört zu O22 und Veröffentlichung bleibt gesonderte Autorität.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L597-L598) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** Keine eigenständige Voraussetzung festgelegt. Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O09-C1 (local/full) — PASS**

Freigegebene L1-Baseline, aktuelle Modellcontrols und Architekturmarker sind in ihren verschiedenen Autoritätsständen eindeutig geladen; Produktkennung V2.1 versioniert keine Baseline neu.

**Bewertung:** Freigegebenes L1, Working46 und Architekturprofile werden in unterschiedlichem Autoritätsstand gebunden; tatsächliche aktuelle OPA-Entscheidungen erhalten die ursprünglichen Baselinekennungen.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L53) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L67) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L106) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_native_manual_domain_result.py#L41)

**Noch erforderlich:** Kein Versionswechsel einer Baseline aus Produktbezeichnung V2.1.

**AX21-O09-C2 (local/full) — UNKNOWN**

Ungültige Modelle, unbekannte/gesperrte Baselines und Digest-/Kontextwidersprüche werden abgewiesen; historische Pakete werden durch diese Entwicklung nicht umgeschrieben.

**Bewertung:** Lokale Consumer verweigern ungültige Modelle/Profile sowie Digest-/OPA-/Release-Manifestdrift. Der vorhandene Integritätsalgorithmus erkennt manipulierte Pakete und Tags.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L146) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L159) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L169) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py#L126) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py#L132) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py#L140) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py#L146) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py#L156) · [Bezug 9](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py#L163)

**Noch erforderlich:** Die zusätzliche Kriteriumsaussage, dass diese Entwicklung keine historischen Pakete umgeschrieben hat, benötigt den konkreten aktuellen Fingerprint-/Tag-/Diffnachweis. Fixture-Tests allein tragen diese Aussage nicht.

### AX21-O10 – Benötigte DevSecOps-Bewertungen über gemeinsame Dienste ausführen

**Grenze:** Fachliche Entscheidungen/Findings/Coverage für die erforderlichen bisherigen Bewertungsmodi einschließlich kontrollierter erhaltener Pfade. Measured-Herkunftsjoin ist O12/O16.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L653-L653) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O09 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O10-C1 (local/full) — PASS**

Die benötigten freigegebenen L1-/aktuellen Modellcontrols verwenden die gebundenen Regeln und Werkzeuge; positive und negative Referenzfälle stimmen fachlich mit den vereinbarten V1-/Consumer-Verträgen überein.

**Bewertung:** 16 freigegebene und 46 aktuelle Kontrollen werden mit gepinntem OPA ausgeführt; native Entscheidungen/Controls/Summary/Policyresults entsprechen dem im selben Test tatsächlich ausgeführten V1-Referenzkern. HTTP plus separater Worker sind geprüft.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L53) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L67) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_domain_assessment_api.py#L111)

**Noch erforderlich:** Synthetische deklarierte Inputs; echte Producervertrauenswürdigkeit und Betriebsabnahme separat.

**AX21-O10-C2 (local/full) — PASS**

Fehlerhafte Inputs, falscher Kontext, geänderte Baseline/Runtime und kritische Findings werden richtig behandelt; nicht geprüfte und nicht anwendbare Controls sind ausdrücklich erkennbar.

**Bewertung:** Fehlende Traceability/Operations und kritische Findings schlagen die richtigen Controls fehl; Nonrelease bleibt NA; Identitäts-/Input-/Modell-/OPA-Drift wird verweigert.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L83) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L97) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L135) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L178) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_domain_assessment_api.py#L168) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_domain_assessment_api.py#L182)

**Noch erforderlich:** Kein vollständiger Baseline-/Governanceakzeptanzanspruch aus fachlichem Testpass.

### AX21-O11 – Architektur-Gates und Findings über den gemeinsamen Dienst bewerten

**Grenze:** Architekturentscheidungen einschließlich erforderlicher Gates; Ausführung eines Gates begründet keine pauschale Erfüllung aller Architektur-Anforderungen.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L653-L653) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O09 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O11-C1 (local/full) — PASS**

Alle für das Goal erforderlichen Architektur-Gates liefern gebundene Entscheidungen/Findings über den gemeinsamen Ablauf mit fachlichem Vergleich zu geeigneten Referenzen.

**Bewertung:** Alle vier Gates werden in beiden Architekturprofilen tatsächlich ausgewertet; Findings, Details, Advice und Summary entsprechen dem eigens ausgeführten V1-Report, einschließlich Remediations.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L106) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L118) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_domain_assessment_api.py#L111)

**Noch erforderlich:** Vier beziehungsweise elf Marker bleiben ausdrücklich nicht einzeln bewertet.

**AX21-O11-C2 (local/full) — PASS**

Fehlende/ungültige Marker, nicht erfüllte Gates und Kontextwidersprüche erzeugen die vorgesehenen Fehler-/Unassessed-Ergebnisse.

**Bewertung:** Ungültige/doppelte Marker, Kontextwidersprüche und Gate-Findings werden erkannt; fehlende individuelle Architekturprüfung wird als solche erhalten.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L146) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L135) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_assessments.py#L118) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_domain_reports.py#L63)

**Noch erforderlich:** Keine Einzelmarker-Compliance wird aus Gatepass abgeleitet.

### AX21-O12 – Scanner- und Messnachweise an Originalbelege binden und bewerten

**Grenze:** Vorhandene Scanner-Normalisierung, Receiptprüfung und benötigte Measured-Assurance-Wirkung; übergreifende Trust-/Producer-Verifikation verbleibt O16/O17.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L878-L883) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O04, AX21-O05, AX21-O10 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O12-C1 (local/full) — PASS**

Normalisierte Scanner-/Messinputs sind mit Originalbelegen und dem passenden Gegenstand verbunden; die erforderlichen gemessenen Kontrollergebnisse werden nachvollziehbar erzeugt.

**Bewertung:** Scanner-/Messnormalisierung liest und prüft tatsächliche lokale Originalbytes; ausgewähltes94- und Full105-Profil bewahren V1-Fachwirkung mit jeweils 16 technischen plus 16 Assurancezeilen.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L87) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L160) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L128) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L146)

**Noch erforderlich:** Synthetische Fixtureoriginale, kein tatsächlicher produktiver Scanner-/Deploymentpass. Unabhängige Provenienz O16 und erforderliche reale CI-Ziele O31 bleiben separat.

**AX21-O12-C2 (local/full) — PASS**

Falsche Originale, Subjekte, Zeiten, Digests, Format-/Kapazitätsgrenzen und fehlende Messnachweise führen zu Verweigerung oder explizit nicht bewertetem Ergebnis ohne Governancefreigabe.

**Bewertung:** Falsche Originale/Subjects/Attempts, fehlende Rollen, veränderte Receipts/Registry/Schema/Time und Bytes-/Streambudgets werden verweigert oder bleiben ausdrücklich nicht bewertet; zusätzliche Autorität wird nicht akzeptiert.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L172) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L188) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L172) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L186) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L196) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L347)

**Noch erforderlich:** Weitere Typed-Profile beziehungsweise native Ergebniseinbindung werden nicht hiermit als erledigt gewertet.

### AX21-O13 – Fachliche Ergebnisse konsolidieren und konsistente Berichte liefern

**Grenze:** Gemeinsame konsolidierte Projektion der erforderlichen Bewertungsarten; typisierte Aufnahme in offizielle Ergebnisabläufe ist O14, Präsentations-/Authoringexport ist O29.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L653-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O10, AX21-O11, AX21-O12 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O13-C1 (local/full) — PASS**

Die erforderlichen vorhandenen Fach-/Mess-/Architekturergebnisse werden mit Coverage, Findings, Herkunftsreferenzen und klaren Autoritätsgrenzen korrekt konsolidiert.

**Bewertung:** Exakt 14 Staging-/Composeoriginale werden mit gespeichertem Measured-Parent zu16+16-Zeilen konsolidiert; separate vollständige Reports bewahren16/46 Controls beziehungsweise4Gates. Geschützter HTTP-Export/Review erhält exakte Bytes.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py#L102) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_reports.py#L40) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_domain_reports.py#L33) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_native_report_api.py#L64) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_domain_report_api.py#L101)

**Noch erforderlich:** Vorhandener L1-/Domainreport-Vertrag mit synthetischen Inputs. Keine globale neue universelle Zusammenführung aller Domänen und keine operative Autorität behauptet.

**AX21-O13-C2 (local/full) — PASS**

Unpassende, fehlende, widersprüchliche oder veraltete Eingaben werden sichtbar; Konsolidierung erfindet keine Prüfung, Zustimmung oder Freigabe.

**Bewertung:** Falsche Attempts/Targets, fehlende oder doppelte Rollen, unpassende Parents, Stale-Time, manipulierte Digests und zusätzliche Freigabeclaims scheitern; synthetische Zustimmung verleiht keine Autorität.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py#L117) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py#L128) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py#L171) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py#L191) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_reports.py#L83) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_domain_reports.py#L63)

**Noch erforderlich:** Ergebnisintake/Historie und echte Zielausführung bleiben gesonderte Outcomes.

### AX21-O14 – Benötigte Ergebnistypen vollständig in Ergebnis- und Historienabläufe aufnehmen

**Grenze:** Gebundene manuelle, Measured- und Consolidated-Ergebnisse in die benötigte typisierte Ergebnisverarbeitung integrieren; vorhandene normative Annahme-/Publikationswege bleiben zulässig.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L655-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O05, AX21-O12, AX21-O13 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O14-C1 (local/full) — FAIL**

Erforderliche Ergebnistypen erhalten Original-/Parentbindung, Datensatz, Versuche, Konfliktbehandlung und lesbare Historie; die vorgesehene Ergebnisprojektion ist durchgängig nachgewiesen.

**Bewertung:** Manuelle16-/46-/Arch4/11-Profile besitzen ausgeführte native Record-/Attempt-/Conflict-/History-Verträge einschließlich HTTP-Lesen. Das erforderliche zusätzliche Measured-/Consolidated-Profil ist im aktuellen Intake nicht zugelassen; damit ist das positive Pflichtkriterium im Code nachweislich noch nicht erfüllt.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Statische Prüfung des aktuellen erlaubten native_result_intake-Profilsets und Abgleich mit erforderlicher Measured-/Consolidated-Wirkung; keine Behauptung eines roten Testlaufs.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L73) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py#L58) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py#L73) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_native_manual_result_api.py#L55) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_native_manual_result_api.py#L133) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/native_result_intake.py) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/config/axiom-v2.1-functional-coverage.json)

**Noch erforderlich:** Erforderliche Measured-/Consolidated-Aufnahme in denselben fachlichen native Ergebnis-/Historypfad fehlt im aktuellen Profilset. _profile_core/_request erlauben nur die manuellen Profile; Coverage beschreibt die Lücke ausdrücklich. Kein gegenwärtiger Testfehlschlag, sondern beobachtete Nichterfüllung des benötigten positiven Profils.

**AX21-O14-C2 (local/full) — PASS**

Wiederholung, falsche Zuordnung, Konflikte, unzulässige Promotion und unvollständige Historie werden korrekt behandelt; technische Aufnahme verleiht keine offizielle Freigabe.

**Bewertung:** Für die unterstützten manuellen Profile sind Redelivery, identitätsgebundene Konflikte, Cross-Repo-/Extraauthority-Verweigerung, FINISHED-Ownership und fehlende frühere Historie mit echten Daten-/Receiptpfaden geprüft.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L89) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L166) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L103) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L140) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L187) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py#L120) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py#L183)

**Noch erforderlich:** Positiver Zusatzprofilanschluss bleibt C1 offen; dieser Pass bedeutet nicht, dass die fehlenden Profile aufgenommen werden.

### AX21-O15 – Durchgängige Lineage und Auditbezüge erhalten

**Grenze:** Navigierbare und konsistente Referenzkette von Quelle über Evidenz/Bewertung bis Ergebnis; Datensicherung und Wiederherstellung sind O26.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L655-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O06, AX21-O14 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O15-C1 (local/full) — UNKNOWN**

Quellenversionen, Fundstellen, Originale, Bewertungsinputs und Ergebnisversionen sind über erhaltene Referenzen gemeinsam nachvollziehbar.

**Bewertung:** Original-/Versions-/Reviewgraph sowie Assessment-/Report-/Intakeparentbindungen sind einzeln belegt; vorhandener Lineagegenerator prüft den registrierten Quellenbestand.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py#L36) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_source_lineage_report.py#L21) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_source_lineage_report.py#L30) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_case_api.py#L35) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L73)

**Noch erforderlich:** Ein gemeinsamer auditierbarer Pfad von formaler Quellenversion/Entscheidung über wirksame Policy bis zu sämtlichen benötigten Ergebnisversionen fehlt als durchgehender Nachweis; O08/O14 begrenzen den Durchstich.

**AX21-O15-C2 (local/full) — PASS**

Gebrochene, ersetzte, fremde oder fehlende Referenzen sowie manipulierte Historien werden erkannt; unbekannte Vollständigkeit wird nicht als vollständiger Auditpfad ausgegeben.

**Bewertung:** Source- und Resultatleser verweigern manipulierte Graphen/Receipts, fehlende Parents und fremde Kontexte ohne leeren oder Legacy-Fallback. Historienprojektion darf weder spätere Daten verbergen noch vollständige History erfinden.

**Umgebung / Methode:** Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; GitHub-hosted application job; frontend Node test runner and API fixture environment; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-005](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468178)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_case_api.py#L61) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_reads.py#L102) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_intake.py#L140) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_kernel.py#L273) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/native-result.test.ts#L60)

**Noch erforderlich:** Positiver vollständiger Auditpfad bleibt C1 unbekannt.

### AX21-O16 – Trust sowie unabhängigen Producer-/Checkout-Kontext korrekt bewerten

**Grenze:** Erforderliche Herkunfts-/Kontextprüfung mit vorhandenen Trustregeln; Providerstatus alleine genügt nicht. Replay/Attestierungsoperationen sind O17.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L652-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O03, AX21-O05 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O16-C1 (local/full) — UNKNOWN**

Deklarierte, beobachtete und unabhängig verifizierte Evidenz werden unterschieden; erforderliche Producer-, SCM-/Checkout- und Subjektbindung wird aus vertrauenswürdigen Quellen geprüft.

**Bewertung:** Bestehender Trustverifier kann lokale vollständige Modellchecks auswerten; aktuelle native Services unterscheiden deklarierte, beobachtete und verifizierte Tatsachen.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Actual GitHub API and artifact storage with ephemeral GitHub Actions token; disposable runtime adapter/worker/EvidenceStore; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-012](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468384)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_evidence_trust_capture.py#L115) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L87) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L217) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/measured_assurance.py) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/consolidated_assurance.py)

**Noch erforderlich:** Vollständiger unabhängiger Producer-/Checkout-/Artifact-Attemptkontext ist für erforderliche native Measured-/Consolidated-Profile nicht belegt. Code hält diese Prüfungen ausdrücklich nicht bewertet; reale GitHub-Aufnahme meldet dieselbe Grenze.

**AX21-O16-C2 (local/full) — PASS**

Fehlende, widersprüchliche, widerrufene oder nicht unabhängige Herkunftsnachweise bleiben unverified/unavailable; weder grüne CI noch Nutzerangaben erzeugen Trust- oder Blockingautorität.

**Bewertung:** Source-head ist nicht tested checkout; getrennte Receipts ergeben keine gemeinsame Acquisition; optimistische Scans oder gültige lokale Receipt-Signaturen erteilen keine Producer-/Freigabeautorität. Fehlende Bindungen bleiben unknown.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L121) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L134) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py#L145) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_measured_assurance.py#L217) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py#L117)

**Noch erforderlich:** Positiver unabhängiger Herkunftsnachweis bleibt C1 offen.

### AX21-O17 – Replay und Attestierungen im richtigen historischen Kontext prüfen

**Grenze:** Bestehende Replay-/Attestierungsfunktionen mit dem benötigten gemeinsamen Kontext/Historienanschluss; historische Vertrauensstände bleiben unverändert.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L655-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O15, AX21-O16 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O17-C1 (local/full) — UNKNOWN**

Replay-Eindeutigkeit und erforderliche Attestierungs-Signatur/Issuer/Subject-Prüfungen laufen mit erhaltenem tatsächlichem Kontext und referenzierbaren Ergebnissen.

**Bewertung:** Vorhandene Attestation-/Replay-Algorithmen werden aktuell ausgeführt: tatsächliche Ed25519-Prüfung, gebundene Kontext-/Subjectchecks und historische Replayprojektion. Keine Neuimplementierung dieser Kerne erforderlich.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_evidence_attestation.py#L29) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_legacy_attestation.py#L22) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_evidence_trust_capture.py#L217) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_kernel.py#L249) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/measured_assurance.py) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/axiom_runtime/consolidated_assurance.py)

**Noch erforderlich:** Erforderlicher gemeinsamer positiver Replay-/Attestationkontext der neuen Measured-/Consolidated-Historie ist nicht angeschlossen. Entsprechende native Checks werden ausdrücklich auf not_evaluated gesetzt. Einzelalgorithmen ergeben diesen fehlenden Join nicht.

**AX21-O17-C2 (local/full) — PASS**

Wiederholungen, geänderte Signaturen, falsche/widerrufene Schlüssel oder Subjects und unvollständiger Kontext werden korrekt erkannt; Datenbanklokale Siegel werden nicht als unabhängiger Ganzdatenbank-Replayschutz ausgegeben.

**Bewertung:** Signatur-/Subject-/Trust-rootfehler und Schlüsselwiderruf/-Ablauf werden erkannt; gleiche fachliche Identität mit veränderten Bytes sowie manipulierter historischer Ledger werden sichtbar. Lokale Siegel werden nicht zu unabhängiger Provenienz hochgestuft.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_evidence_attestation.py#L38) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_evidence_attestation.py#L47) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_evidence_attestation.py#L53) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_crypto.py#L71) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_crypto.py#L111) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_replay_triage_report.py#L170) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_replay_triage_report.py#L104) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_kernel.py#L237)

**Noch erforderlich:** Kein Schutz gegen Austausch eines vollständigen Datenbank-Snapshots behauptet; positiver Join bleibt C1 offen.

### AX21-O18 – Collector- und Workerarbeit dauerhaft mit kontrollierten Fehlerpfaden ausführen

**Grenze:** Normalbetrieb von Jobs/Collector einschließlich Idempotenz, Leases, Retry und Cancellation; vollständiger Paketwechsel ist O27.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L655-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O03, AX21-O05 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O18-C1 (local/full) — PASS**

Auftrag, Zustand, Credentialsbereich und Effekte bleiben über getrennte API-/Workerprozesse und Neustarts erhalten; Collector liefert beobachtete Daten in die gemeinsame Evidenz-/Ergebnisverarbeitung.

**Bewertung:** Collect-CI über tatsächliche dauerhafte Jobs/Worker behält Archive und Mitglieder über Reopen; gesammelte Evidenz wird mit realem OPA durch den gemeinsamen Report-only-Bewertungspfad verarbeitet. Bestehender Collector erhält Queue/Profile/Retryzustand.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Hosted Linux/Python 3.13, source-defined controlled capacity fixture for six repositories; Actual systemd credentials and isolated UIDs on hosted Linux; portable production CLI fixture; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-014](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363296/job/150358468664) · [EV-CI-016](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358467863)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L149) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L192) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci.py#L281) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_controller.py#L94) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_controller.py#L103)

**Noch erforderlich:** Kompletter Measured-/Consolidated-native-Historyanschluss ist O14, nicht durch diesen Nachweis erfüllt. Reale zusätzliche Provider O31.

**AX21-O18-C2 (local/full) — PASS**

Providerfehler, Timeout, Abbruch, verlorene Leases und unklare Schreibeffekte führen zu dauerhaften nachvollziehbaren Zuständen sowie kontrollierter Wiederholung statt blindem Replay.

**Bewertung:** Provider-/Parsefehler, Cancellation, Leaseverlust, unbestätigter Cleanup und unbekannte Remoteeffekte werden dauerhaft mit richtigen Wiederholungsgrenzen behandelt; unbekannte Writes werden nicht blind wiederholt.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py#L127) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py#L156) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py#L184) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py#L218) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py#L247) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py#L169) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_controller.py#L153) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_controller.py#L159)

**Noch erforderlich:** Keine Produktivkapazitätsgarantie.

### AX21-O19 – Findings, Maßnahmen und Ausnahmen kontrolliert schließen und wieder öffnen

**Grenze:** Vorhandener Governance-Lifecycle einschließlich Review, Maßnahmenbeleg, Waiver/Abschluss und Wiederöffnung; kein neuer Kern allein wegen fehlender Fassade nötig. Ein neuer Runtime-Endpunkt oder Bridge-Implementierung ist nicht allein durch diese Messbaseline vorgeschrieben.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L655-L655) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O14, AX21-O15, AX21-O17 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O19-C1 (local/full) — PASS**

Ein geeignetes, exakt gebundenes Ergebnis wird über die vorhandenen berechtigten Operator-/Servicewege zu Finding/Maßnahme, Beleg, zulässigem Abschluss und gegebenenfalls Wiederöffnung verarbeitet; im lokalen technischen Nachweis dürfen explizite synthetische Ergebnisse verwendet werden.

**Bewertung:** Vorhandene Operator-/Servicewege verarbeiten explizit synthetisch gebundene Beobachtung, Zustimmung, Aktionen und Closure; neue Failure öffnet dasselbe Finding wieder, alte verspätete Failure nicht. Aktueller CLI-Test führt echten bestehenden Closureoperator aus.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_kernel.py#L87) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_decisions.py#L76) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_decisions.py#L304) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L84) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L94) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L233) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L290)

**Noch erforderlich:** Lokaler TEST-ONLY-Scope. Echte menschliche-/Producerautorität und offizielle Betriebsabnahme bleiben eigene Gates/Full-Goal-Voraussetzungen; kein neuer Kern/Bridge erforderlich.

**AX21-O19-C2 (local/full) — PASS**

Selbstfreigabe, fehlende/widerrufene Autorität, unzureichende Aktionsbelege, falsche Subjects und unerlaubte Ausnahme-/Trustpromotion werden verweigert; History/Replay bleibt nachvollziehbar.

**Bewertung:** Gebundene Rollen-/Scope-/Content-/Revision-/Consent-/Aktionsbelege sind erforderlich; menschliche Behauptung, veraltete/entzogene Autorität, falsche Subjects und alte/nicht freigegebene Verträge können Closure nicht erzwingen. Historie/Replay bleiben geprüft.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_decisions.py#L104) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_decisions.py#L240) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_decisions.py#L166) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L134) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L148) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L157) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_closure.py#L199) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_governance_lifecycle_kernel.py#L237)

**Noch erforderlich:** Pass der synthetischen technischen Guardrails, keine reale menschliche Zustimmung.

**AX21-O19-C3-FULL (full) — UNKNOWN**

Für das benannte erforderliche Governance-Zielprofil sind reale Consumer-/Produceridentitäten, Repository/Workflow, Version/Revision, zuständige Rollen und tatsächlich gebundene Consent-/Action-Ressourcen festgelegt und qualifiziert. Die vorhandenen autorisierten Operator-/Servicewege verarbeiten im zulässigen isolierten Prüfscope eine korrekt authentifizierte Beobachtung mit gültiger Zustimmung und Aktionsbeleg bis zur berechtigten Closure beziehungsweise Wiederöffnung; official/latest-Eignung und History bleiben korrekt. Fehlende, fremde, veraltete, widerrufene oder nicht exakt gebundene Producer-/Consent-/Action-Autorität wird abgewiesen. TEST-ONLY-Zustimmung oder manuelle Kandidatenrecords liefern keine reale Autorität.

**Bewertung:** Bestehende technische TEST-ONLY-Operatorverträge sind C1/C2 zugeordnet.

**Umgebung / Methode:** Erforderliches reales Zielprofil nicht ausgewählt/qualifiziert.; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Authentische benannte reale Consumer-/Producer-/Consent-/Action-Ressourcen sowie positive und negative Qualifikation des Zielprofils sind nicht aus den synthetischen Testressourcen ableitbar.

### AX21-O20 – Erforderliche Bedienwege zeigen dieselben gespeicherten fachlichen Ergebnisse

**Grenze:** Nutzbare CLI/API/Control-Center- bzw. kontrollierte Operatorwege mit lesbaren Ergebnissen; Autorisierung/Sitzung ist O21, Berichtsformate O29.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L660-L661) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O06, AX21-O10, AX21-O14, AX21-O18, AX21-O21 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O20-C1 (local/full) — UNKNOWN**

Ein Pilotablauf vom Quellenimport bis zum sichtbaren Ergebnis nutzt den tatsächlichen gemeinsamen Dienst und dauerhafte Workerarbeit; gespeicherte Ergebnisse/Findings sind konsistent lesbar.

**Bewertung:** Echte Browserjourney erreicht nach gemeinsamem Login einen dauerhaften Evidence-Worker. Source-Case-, native Fachresultat-HTTP- und React-Ansichten sind getrennt qualifiziert.

**Umgebung / Methode:** Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Browser automation with controlled test OIDC identity and local HTTPS; no enterprise IdP; GitHub-hosted application job; frontend Node test runner and API fixture environment; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-006](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358467681) · [EV-CI-005](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468178)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_source_lifecycle_api.py#L104) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_native_result_api.py#L64) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/browser/shared-runtime.spec.ts#L3) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/native-result.test.ts#L108)

**Noch erforderlich:** Browserjourney importiert ein kleines Evidence-JSON und prüft Job-Erfolg, keine vollständige Quellenänderung/Review/Policy-/Fachbewertungs-/Intake-Kette. Ein zusammenhängender Source→sichtbares-Fachergebnis-Pilot fehlt als Ausführungsbeleg.

**AX21-O20-C2 (local/full) — PASS**

Unbekannte, fremde oder nicht vorhandene Gegenstände und fachliche Fehler erscheinen verständlich und konsistent; nicht verfügbare Fähigkeiten werden nicht als erfolgreiche Bedienaktion dargestellt.

**Bewertung:** API und UI behandeln fremde/fehlende Resultate, unbekannte Ausgänge, nicht ausgeführte Handler und private Serverdetails begrenzt; erforderliche vollständige Kandidaten-/Repo-/Parentbindungen werden auf Leserseite geprüft.

**Umgebung / Methode:** Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted application job; frontend Node test runner and API fixture environment; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-005](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468178)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_runtime_api.py#L195) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py#L322) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/runtime.test.ts#L13) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/runtime.test.ts#L43) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/native-result.test.ts#L60) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/native-result.test.ts#L89)

**Noch erforderlich:** Keine vollständige visuelle/Usabilityabnahme, kein Pilotpass aus diesen UI-/API-Verträgen.

### AX21-O21 – Gemeinsame Anmeldung, Rollen und Sitzungsgrenzen wirksam durchsetzen

**Grenze:** Gemeinsame OIDC-/Sitzungslogik, Snapshot- und Runtime-Rollen, lokales internes HTTPS. Für das lokale Profil ist simulierter/Test-IdP ausdrücklich erlaubt; echte Zielqualifikation O32.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L767-L777) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** Keine eigenständige Voraussetzung festgelegt. Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O21-C1 (local/full) — PASS**

Eine gebundene Anmeldung erschließt gemäß getrennten Rollen die zulässigen Snapshot-/Runtime-Funktionen; dauerhafte verschlüsselte Sitzungen/Flows und Logout wirken wie dokumentiert.

**Bewertung:** Eine signierte Code/PKCE-Anmeldung trägt getrennte Snapshot-/Runtimegrants; gemeinsame verschlüsselte Sitzungs-/Flowzustände bestehen über Recomposition und Logout/Expiry schließen beide Workspaces.

**Umgebung / Methode:** Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Browser automation with controlled test OIDC identity and local HTTPS; no enterprise IdP; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-006](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358467681)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_identity.py#L112) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_identity.py#L310) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_shared_identity.py#L90) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_shared_identity.py#L158) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_shared_identity.py#L135) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/apps/control-center/tests/browser/shared-runtime.spec.ts#L3)

**Noch erforderlich:** Simulierter lokaler IdP gemäß Nutzerfreigabe. Echter gewählter IdP ist O32, keine lokale Voraussetzung.

**AX21-O21-C2 (local/full) — PASS**

Callback-Replay, falscher State/PKCE-Kontext, CSRF, fehlende Grants, fremde Repositories, widerrufene Rechte und ungültige TLS-/CA-Konfiguration werden abgewiesen; der erlaubte Snapshot-Einzelprozessscope bleibt ausdrücklich.

**Bewertung:** Callback-/State-/PKCE-/CSRFgrenzen, exakte Repositorygrants, aktuelle Widerrufe und reale TLS-/CA-/Hostname-/Redirectfehler werden verweigert. Test-IdP prüft PKCE tatsächlich.

**Umgebung / Methode:** Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_identity.py#L171) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_identity.py#L190) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_identity.py#L202) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_identity.py#L138) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_shared_identity.py#L128) · [Bezug 6](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_shared_identity.py#L150) · [Bezug 7](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_runtime_jwks_tls.py#L130) · [Bezug 8](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_runtime_jwks_tls.py#L140) · [Bezug 9](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/services/control-center-api/tests/test_runtime_jwks_tls.py#L146)

**Noch erforderlich:** Snapshot-Einzelprozessscope nicht zu allgemeinem Multiworkerbetrieb erweitert; Enterprise-IdP-/Transportanforderungen separat O32.

### AX21-O22 – Das aktuelle Runtimepaket signiert und integritätsgeprüft aufnehmen

**Grenze:** Aktueller tatsächlicher Payload mit Quellen-/Webasset-/Manifestbindung und externer Vertrauenskonfiguration; bestehende historische Releases werden nicht neu etikettiert.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L656-L656) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O09 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O22-C1 (local/full) — PASS**

Aktuelle Paketbytes, Metadaten, Revision und erlaubte Baselines sind verifiziert; Aufnahme erfolgt vor Ausführung des erhaltenen Runtimecodes gegen die konfigurierte Signieridentität.

**Bewertung:** Das tatsächliche aktuelle Paket wird mit gebautem Web-Dist aus dem ausgecheckten Stand erzeugt, gegen eine extern konfigurierte Testvertrauenswurzel geprüft und im nativen Ubuntu-Test vor Inbetriebnahme installiert. Die Paketunitfälle prüfen Bytes, Metadaten, Modus, explizite Webauswahl und zulässige Baseline-Aufnahme.

**Umgebung / Methode:** Fresh hosted Ubuntu 24.04 amd64 and Ubuntu 24.04 arm64 native-installation jobs; disposable service accounts/systemd; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-008](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468816) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/native_linux/qualify.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_packaging.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_runtime_package.py)

**Noch erforderlich:** Testsignatur und test_only_signer sind ausdrücklich keine Publisher-/Produktionsprovenienz. Eine Revision ist nicht automatisch Inhaltsnachweis; aktuelle CI-Anwendbarkeit kommt aus exakter Merge-/Head-Treegleichheit und tatsächlich gebauten/geprüften Bytes. Keine Aussage über abgeschlossene Mac- oder vollständige A→B-Betriebsqualifikation.

**AX21-O22-C2 (local/full) — PASS**

Manipulierte/fehlende/zusätzliche Payloads, falsche Signierer, unsichere Pfade/Links/Rechte und unzulässige Baselines werden verweigert; Testsignatur wird nicht als produktive Provenienz dargestellt.

**Bewertung:** Die aktuelle Runtime-Suite führt die Paketgrenzen ohne modulbezogene Skip-Bedingung aus. Reale Paketmanipulation, fehlende/extra/duplizierte Dateien, Modi, Links, Traversal, ungültige Vertrauenskonfiguration und nicht zugelassene Baselines werden ausdrücklich negativ geprüft; native Integration bestätigt Digest- und Tamperverweigerung.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Fresh hosted Ubuntu 24.04 amd64 and Ubuntu 24.04 arm64 native-installation jobs; disposable service accounts/systemd; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-008](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468816)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_packaging.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/native_linux/qualify.py)

**Noch erforderlich:** Signiererprüfung belegt die konfigurierte Trust-Mechanik; eine produktive Signierstelle wurde nicht qualifiziert. Pass dieses Paketvertrags hebt den CodeQL-Befund und offene Betriebsqualifikationen nicht auf.

### AX21-O23 – Aktuelles Paket isoliert auf macOS betreiben

**Grenze:** Native Mac-Installation und Grundbetrieb des aktuellen Pakets auf dem benannten unterstützten Entwicklungsprofil; vollständiges Update separat O27.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L656-L656) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O22 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O23-C1 (local/full) — UNKNOWN**

Verifiziertes aktuelles Paket startet aus einer isolierten Installation mit privatem Zustand und tatsächlicher API-/Workerarbeit; unterstützte Runtime-/Webbestandteile sind korrekt gebunden.

**Bewertung:** Die Mac-Matrix führt Source-Tests mit Python 3.12/3.13 aus. Ein aktueller isolierter Mac-Installationslauf des signierten Pakets mit gebundenem Web-/Runtime-Payload und tatsächlicher installierter API-/Workerarbeit ist in der aktuellen Nachweismenge nicht vorhanden.

**Umgebung / Methode:** Aktuelle isolierte Mac-Paketumgebung nicht nachgewiesen; Mac-Source-Matrix bleibt separater Teilbeleg.; Konkreter Lauf-/Quellablauf und vorgeschriebene Umgebung gegen Pflichtkriterium geprüft; Grenzen und nicht erreichte Schritte erhalten.

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/.github/workflows/axiom-runtime.yml)

**Noch erforderlich:** Aktuelles signiertes Paket auf explizit benanntem isoliertem Mac-Profil aufnehmen, starten und echte API-/Workerarbeit plus private Zustandsbindung nachweisen.

**AX21-O23-C2 (local/full) — UNKNOWN**

Neustart und private Konfiguration funktionieren; Paketmanipulation, unsichere Pfade oder konfliktbehaftete Installationen werden abgewiesen und bestehende Nutzerinstallationen bleiben unberührt.

**Bewertung:** Paket-/Private-Config-Einzeltests und erfolgreiche Linux-Neustarts existieren. Es fehlt die aktuelle isolierte Mac-Paketfolge für Neustart, private Konfiguration, Installationskonflikt/Manipulation und Schutz vorhandener Installationen.

**Umgebung / Methode:** Aktuelle isolierte Mac-Paketumgebung nicht nachgewiesen; Mac-Source-Matrix bleibt separater Teilbeleg.; Konkreter Lauf-/Quellablauf und vorgeschriebene Umgebung gegen Pflichtkriterium geprüft; Grenzen und nicht erreichte Schritte erhalten.

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/native_linux/qualify.py)

**Noch erforderlich:** Dieselben passenden Grundbetriebs- und Negativkriterien an der isolierten aktuellen Mac-Installation ausführen.

### AX21-O24 – Aktuelles Paket isoliert auf Linux betreiben

**Grenze:** Native unterstützte Linux-Profile mit expliziter Version/Architektur, Dienstidentität und Härtung; vorhandener Deployment-/Collector-VM-Test ersetzt diese Qualifikation nicht.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L656-L656) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O22 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O24-C1 (local/full) — UNKNOWN**

Benannte Linux-Versionen/Architekturen qualifizieren tatsächliche signierte Aufnahme, isolierte Dienstidentität, private Konfiguration, HTTPS/API-/Workerarbeit, Idempotenz und Neustart.

**Bewertung:** Ubuntu 24.04 amd64 und arm64: signierter Preflight/Installation, eigener Serviceaccount, private root-eigene Runtimekonfiguration via systemd Credentials, aktive API/Worker, authentifizierte Workerarbeit, Idempotenz, Neustart und dauerhafter Job-/Evidenzzustand. Tatsächliche HTTPS-JWKS-Kommunikation mit lokaler Test-CA und Test-IdP, einschließlich Authentisierungs-/Autorisierungsgrenzen.

**Umgebung / Methode:** Fresh hosted Ubuntu 24.04 amd64 and Ubuntu 24.04 arm64 native-installation jobs; disposable service accounts/systemd; Konkreter Lauf-/Quellablauf und vorgeschriebene Umgebung gegen Pflichtkriterium geprüft; Grenzen und nicht erreichte Schritte erhalten.

**Ausführungs-/Teilbelege:** [EV-CI-008](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468816)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/native_linux/qualify.py)

**Noch erforderlich:** C1 formuliert 'HTTPS/API-/Workerarbeit'. qualify.py spricht die native API tatsächlich über http://127.0.0.1:18768 an; HTTPS betrifft den JWKS-Server. Falls C1 native API-TLS verlangt, ist dieser Teil unknown. Falls der verbindliche Linux-Grundbetrieb ausdrücklich Loopback-HTTP plus HTTPS-IdP zulässt, ist der verbleibende beschriebene C1-Vertrag bereits pass; diese Anforderungspräzisierung muss transparent erfolgen und darf kein neues, unbelegtes Testergebnis erzeugen.

**AX21-O24-C2 (local/full) — UNKNOWN**

Unsichere effektive ACLs/Credentials/Härtungs-Drop-ins, Dienstkonflikte und manipulierte Pakete werden vor bzw. im vorgesehenen Betriebsablauf verweigert.

**Bewertung:** Echte Linux-Kernel-ACLs werden im Deskriptor geprüft; fremde User-/Group-/Other-Zugriffe werden verworfen. Private Konfigurationsdateien, falsche Besitz-/Modus-/Linkfälle werden negativ geprüft. Native Installer verweigert falschen Archivdigest, Paketmanipulation und fremde Installationsbasis mit bereits vorhandenen eigenen Dienstnamen; bestehende Unitbytes bleiben unverändert. Aktive Native-Dienste haben erwartete effektive Härtungseinstellungen User/ProtectSystem/ProtectHome/PrivateTmp/NoNewPrivileges/LoadCredential.

**Umgebung / Methode:** Fresh hosted Ubuntu 24.04 amd64 and Ubuntu 24.04 arm64 native-installation jobs; disposable service accounts/systemd; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Konkreter Lauf-/Quellablauf und vorgeschriebene Umgebung gegen Pflichtkriterium geprüft; Grenzen und nicht erreichte Schritte erhalten.

**Ausführungs-/Teilbelege:** [EV-CI-008](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468816) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_permissions.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_bootstrap.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/native_linux/qualify.py)

**Noch erforderlich:** Ein vorhandenes passend gebundenes Drop-in-Negativergebnis auffinden oder die benannte isolierte Plattform gezielt mit absichtlich unsicherer effektiver Härtung qualifizieren. Kein gesamter Plattform-Neulauf allein wegen bereits belegter Paket-/ACL-Teile nötig.

### AX21-O25 – Zustands- und Schemakompatibilität kontrolliert migrieren

**Grenze:** Explizite Migration und Versionseignung von persistentem Zustand; kein stilles Umschreiben historischer Ergebnisse oder unkontrolliertes Requeue.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L656-L656) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O18 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O25-C1 (local/full) — PASS**

Zulässige Schema-/Paketübergänge behalten korrekte Subjekt-, Entscheidungs-, Job- und Historienbindung; Migration ist explizit und nachvollziehbar.

**Bewertung:** Für die derzeit konkret qualifizierten nativen Paket-/Zustandsübergänge sind echte signierte alte A- und aktuelle B-Codewurzeln sowie byteverschiedenes C geprüft: explizite plan/capture/verify_restore/activate/admit/reprepare-Schritte, erhaltene alte Jobs/Payloads/Eventpräfixe und neue reale Handlerarbeit. Der reale PG17-Job führt die PostgreSQL-Kette ohne Skip aus. Dies ist ein eigenständiger Zustands-/Kompatibilitätsvertrag unterhalb der gescheiterten vollständigen systemd-Updatequalifikation.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux with isolated real PostgreSQL service, source/target restore databases; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-004](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468903)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_package_updates.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_package_update_restore.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_package_update_postgresql.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_snapshots.py)

**Noch erforderlich:** Pass ist auf die benannten zulässigen Vertragsübergänge begrenzt, keine generische Zusage für beliebige Schema-/Datenmigrationen. Ein tatsächlicher nativer Schema-1→2-Migrationslauf wurde nicht belegt; der vorhandene Test verweigert Schema 1 ausdrücklich und erhält dessen Daten. Sollte eine solche Migration im verbindlichen Ziel zusätzlich verlangt werden, muss C1 dafür erweitert bzw. in dieser Lesart unknown bleiben. Retained portable schema1→schema2 aus EV-CI-009 wird ausdrücklich nicht als nativer Runtime-Schemaübergang verwendet. Keine Aussage, dass der gesamte installierte A→B-Dienstablauf O27 abgeschlossen ist.

**AX21-O25-C2 (local/full) — PASS**

Unbekannte, inkompatible, teilweise ersetzte oder manipulierte Zustände werden verweigert; nicht ausgeführte Migration wird nicht als betriebsfähig dargestellt.

**Bewertung:** Die nativen Tests verweigern unbekannte/inadmissible Schemaversionen und erhalten Altzustand; Teilpublikation, entfernte DB/fehlende Anker und semantisch/manipulierte Zustände werden geschlossen behandelt. Der reale PG-Test prüft die leere falsche DB bei erhaltenem kanonischem Fußabdruck ohne Neuinitialisierung.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux with isolated real PostgreSQL service, source/target restore databases; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-004](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468903)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_jobs.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_package_updates.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_package_update_postgresql.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_snapshots.py)

**Noch erforderlich:** Fail-closed bei nicht unterstützter Migration wird als korrektes Negativverhalten gewertet, nicht als erfolgreiche Migration. O27-Timeout ist kein automatischer Widerruf dieser separat bestandenen Grenzen.

### AX21-O26 – Kontrolliertes Backup in frische SQLite-/PostgreSQL-Ziele wiederherstellen

**Grenze:** Quiescent Single-Host-Backup, gebundene verschlüsselte/signierte Sicherung und tatsächlicher Freshrestore; In-place-Paketumschaltung ist O27.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L656-L656) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O05, AX21-O15, AX21-O18, AX21-O25 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O26-C1 (local/full) — PASS**

Vollständiger zulässiger Zustand einschließlich Evidenz-/Quell-/Ergebnisreferenzen wird quiescent aufgenommen und in frischen SQLite- und PostgreSQL-Profilen funktionsfähig wiederhergestellt.

**Bewertung:** Native SQLite- und echte PostgreSQL-Tests führen gebundene signierte Freshrestores mit realem Job-/Event-/Evidenzzustand und Quell-/Fachresultatreferenzen aus. Quieszenz wird über Runtime-/DB-Lease und Ablehnung aktiver/ungelöster Arbeit erzwungen. Eigene Result-/Domain-Profile werden ausdrücklich getestet; damit ist der Nachweis unabhängig vom retained VM-Backup und vom vollständigen O27-Systemupdate.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux with isolated real PostgreSQL service, source/target restore databases; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-004](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468903)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_snapshots.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_streaming_snapshots.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_restore.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py)

**Noch erforderlich:** Freshrestore-Vertrag, nicht vollständige in-place Dienstmigration oder produktives Restore auf einer benannten Enterprise-Infrastruktur. Testschlüssel/-konfiguration; keine Produktion-Freigabe. EV-CI-009 retained portable VM-Pfad wird nicht als nativer Ersatzbeleg benötigt.

**AX21-O26-C2 (local/full) — PASS**

Signierer-/Kontextfehler, unvollständige Referenzen, Manipulation, Kapazitätsüberschreitung und bestehende Zielzustände werden korrekt verweigert; externe Schlüssel/Konfiguration und erneute Anmeldung bleiben explizit.

**Bewertung:** Reale Signatur-/Verschlüsselungs-, Kontext-/Signierer-, Referenz-/Semantik-, Kapazitäts- und Zielschutz-Gegenproben sind in den gebundenen Runtime-/PG-Suiten ausgeführt. Konfiguration/Schlüssel werden getrennt geliefert, native Sessions werden bewusst nicht reaktiviert.

**Umgebung / Methode:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; GitHub-hosted Linux with isolated real PostgreSQL service, source/target restore databases; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-004](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468903)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_backups.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_snapshots.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_streaming_snapshots.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_result_restore.py) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py)

**Noch erforderlich:** Kein vollständiger Beleg für beliebige Volumina; nur explizite implementierte/bemessene Kapazitätsgrenzen. Die fachlichen positiven/negativen Verträge erhalten technische Bewertung; damit wird kein menschliches Restore-Acceptance-Signoff erfunden.

### AX21-O27 – Paketwechsel, Zulassung und Wiederanlauf ohne Datenverlust durchführen

**Grenze:** Kontrollierter nativer A→B-Ablauf einschließlich Capture, Restoreprüfung, Aktivierung, Zulassung/Neuvorbereitung und erforderlicher Rückfallfälle.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L656-L656) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O22, AX21-O25, AX21-O26 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O27-C1 (local/full) — FAIL**

Identifiziertes kompatibles Paketpaar erreicht den vollständigen Ablauf bis zur neuen Workerarbeit; alte Arbeit und Daten bleiben gebunden erhalten.

**Bewertung:** Der aktuell passende vollständige native Systemd-/PostgreSQL-A→B-Qualifikationslauf scheitert mit TimeoutExpired nach 1800 s an B-retained-before-admit. Explizite aktuelle B-Zulassung, Neuvorbereitung und neue managed B-Workerarbeit wurden nicht erreicht. Der erforderliche gesamte Ablauf ist daher fehlgeschlagen.

**Umgebung / Methode:** Hosted Ubuntu controlled installed-A/installed-B native service scenario with PostgreSQL; Konkreter Lauf-/Quellablauf und vorgeschriebene Umgebung gegen Pflichtkriterium geprüft; Grenzen und nicht erreichte Schritte erhalten.

**Ausführungs-/Teilbelege:** [EV-CI-010](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358468332)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/integration/run_package_update.py)

**Noch erforderlich:** Die Ursache ist nicht diagnostiziert; kein erfundener Produktfehlermechanismus. Positive isolierte signed-package SQLite-/PG-Vertragsketten bleiben gültige Teilbelege für O25/O26; sie überstimmen diesen vollständigen Betriebsfail nicht. Retained VM-update-pass EV-CI-009 betrifft einen anderen Installationspfad und darf den native-package-update-Fail nicht ersetzen.

**AX21-O27-C2 (local/full) — UNKNOWN**

Gescheiterte Aktivierung, Health-Verweigerung, inkompatibler Rückfall und Prozessunterbrechung werden definiert sicher behandelt; die gesamte notwendige Gegenprobe wird tatsächlich beendet.

**Bewertung:** Aus dem erreichten Quellablauf folgt, dass vorherige require-Prüfungen für A-unknown-gate-refusal, tatsächliche PG-Freshrestoreprüfung, erzwungene Health-Verweigerung mit erhaltenem B-Gate, gestoppte/fehlgeschlagene eigene Units und retry-actual-B-activation erreicht/erfüllt wurden. Separate aktuelle Kindprozess-Gegenproben beenden sich tatsächlich an Publikationsnähten und prüfen idempotente Wiederaufnahme.

**Umgebung / Methode:** Hosted Ubuntu controlled installed-A/installed-B native service scenario with PostgreSQL; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Konkreter Lauf-/Quellablauf und vorgeschriebene Umgebung gegen Pflichtkriterium geprüft; Grenzen und nicht erreichte Schritte erhalten.

**Ausführungs-/Teilbelege:** [EV-CI-010](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358468332) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/integration/run_package_update.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py)

**Noch erforderlich:** Die spätere native Gegenprobe explicit-incompatible-A-rollback-refused und anschließende Recovery wurden wegen des vorangehenden B-inspect-Timeouts nicht erreicht. Die gesamte notwendige native Gegenprobenfolge ist nicht abgeschlossen.

### AX21-O28 – Betriebsbereitschaft und Kapazitätsgrenzen nachvollziehbar feststellen

**Grenze:** Erforderliche retained Readiness-/Onboarding-/Kapazitätswirkung und benannte Betriebsprofile mit Grenz-, Gesundheits- und Fehlerzuständen; keine neue Blockingautorität und keine beliebige Enterprise-Skalierung außerhalb des vereinbarten Profils.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L662-L665) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O18, AX21-O21, AX21-O23, AX21-O24 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O28-C1 (local/full) — UNKNOWN**

Die erforderlichen Readiness-/Onboarding-/Kapazitätsberichte bilden den gebundenen Produkt- und Consumerzustand, die unterstützten Zielversionen/Fähigkeiten und die geltenden Grenzen korrekt ab. Betriebsgrenzen für Jobs, Sitzungen, Dateien und Datenbank sowie erlaubte Modi sind dokumentiert und mit passenden Grenz-/Lastfällen geprüft.

**Bewertung:** Readiness-/Portfolio-/Mehrverbraucherberichte und das kontrollierte Sechs-Repositories-Kapazitätsszenario sind geprüft; technische Bereitschaft erzeugt keine Durchsetzungsfreigabe.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Hosted Linux/Python 3.13, source-defined controlled capacity fixture for six repositories; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-014](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363296/job/150358468664)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_blocking_readiness.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portfolio_onboarding_status.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_consumer_scale_simulation.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_multi_consumer_readiness.py) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_capacity.py)

**Noch erforderlich:** Vollständiges erforderliches Betriebs-/Consumerprofil, Zielversionen/Fähigkeiten und alle benötigten Job-/Sitzungs-/Datei-/Datenbankgrenzen gemeinsam qualifizieren.

**AX21-O28-C2 (local/full) — UNKNOWN**

Fehlende, veraltete, widersprüchliche oder falschem Subject zugeordnete required-status-/Readinessnachweise und nicht unterstützte Profile/Fähigkeiten werden korrekt als fehlend oder unzulässig behandelt; keine neue Blockingautorität entsteht. Überschrittene Grenzen oder fehlerhafte Dienste liefern begrenzte nachvollziehbare Diagnosen ohne private Credentials/Inhalte.

**Bewertung:** Konflikte, Findings, fehlende oder fremde Consumerresultate, Staleness, falsche Kapazitätsentscheidungen und fehlende Receipts werden in konkreten Teilverträgen erkannt.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; Hosted Linux/Python 3.13, source-defined controlled capacity fixture for six repositories; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-014](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363296/job/150358468664)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_blocking_readiness.py) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portfolio_onboarding_status.py) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_consumer_scale_simulation.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_multi_consumer_readiness.py) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portable_capacity.py)

**Noch erforderlich:** Die übrigen benötigten Versions-/Fähigkeits-/Betriebsgrenzen samt Diagnosen und Redaktion dem erforderlichen Gesamtprofil zuordnen und gezielt nachweisen.

### AX21-O29 – Erforderliche Dokumentation und Authoring-/Demoberichte konsistent ableiten

**Grenze:** Erhaltene erforderliche Dokument-/Workbook-/Report-/Demo-Ausgaben mit richtiger fachlicher Wirkung; historische Darstellungbytes nur bei konkretem Integritäts-/Consumervertrag.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L587-L593) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O06, AX21-O09, AX21-O10 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O29-C1 (local/full) — UNKNOWN**

Erforderliche vorhandene Authoring-/Dokument-/Demo-Ausgaben werden aus den passenden Quellen/Modellen konsistent erzeugt, einschließlich des vereinbarten Umgangs mit externen Ausgabepfaden und Referenzen.

**Bewertung:** Dokumentationsabgleich, Portfolioausgaben, aktueller XLSX-Kandidatenexport und vollständige Fachreports besitzen aktuelle Teilbelege. Der DOCX-Renderer ist vorhanden.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_harmonized_requirements.py#L199) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_domain_reports.py#L33) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portfolio_onboarding_status.py) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_reconcile_documentation_after_merge.py)

**Noch erforderlich:** Erforderliche Dokument-/Demo-/Authoring-Ausgabematrix benennen und vollständig belegen. Aktueller DOCX-Export ist wegen fehlendem Pandoc übersprungen; historische Qualifikation nur nach genauer Anwendbarkeitsprüfung übernehmen.

**AX21-O29-C2 (local/full) — UNKNOWN**

Fehlende/ungültige Eingaben, stale Projektionen, unbekannte Zuordnungen und erforderliche Format-/Readbackfehler werden erkannt; strukturierte Ausgabe behauptet keine visuelle oder menschliche Freigabe.

**Bewertung:** Linkaudit, konsistente Änderungszusammenfassungen, Staleness, unbekannte XLSX-Aliase und Report-Shape-/Größengrenzen sind für konkrete Pfade geprüft.

**Umgebung / Methode:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations; macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs; Inspektierte Testverträge + passende tatsächlich erfolgreiche aktuelle Discovery-Suite; Skipvoraussetzungen und identischer Quellbaum geprüft. Keine Behauptung einzeln gelesener Verboselogs für jeden Fall.

**Ausführungs-/Teilbelege:** [EV-CI-001](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_harmonized_requirements.py#L219) · [Bezug 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_domain_reports.py#L63) · [Bezug 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/axiom_runtime/test_axiom_runtime_domain_reports.py#L91) · [Bezug 4](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_portfolio_onboarding_status.py) · [Bezug 5](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_reconcile_documentation_after_merge.py)

**Noch erforderlich:** Fehlende/ungültige Eingaben, Zuordnungen und Format-/Readback-Gegenfälle der vollständigen erforderlichen Ausgabematrix nachweisen; strukturelle Prüfung nicht als visuelle/menschliche Annahme ausgeben.

### AX21-O30 – Die benötigten realen SCM-Zielprofile qualifizieren

**Grenze:** Vollständige benannte SCM-Zielmatrix mit konkreten Versionen und tatsächlichem Runtimezugriff; bloßer Connector-Lesezugriff genügt nicht.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L657-L657) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O01, AX21-O02 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O30-C1 (full) — UNKNOWN**

Erforderliche SCM-Ziele/Versionen, Repositoryidentitäten, Zugänge und Git-/SCM-Fähigkeiten sind benannt und tatsächlich im Runtimepfad geprüft.

**Bewertung:** Kontrakt- und Provider-Double-Tests sind vorhanden. Eine vollständige benannte reale SCM-Ziel-/Versionsmatrix mit qualifiziertem Runtimezugriff liegt nicht vor.

**Umgebung / Methode:** Reale erforderliche Zielmatrix noch nicht vollständig spezifiziert; vorhandene Teilbelege behalten ihre registrierten Umgebungsgrenzen.; Abgleich aktueller qualifizierter Teilprofile mit dem vollständigen Zielkriterium.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Benötigte SCM-Profile/Versionen bestimmen und den tatsächlichen Zugriff über denselben Runtimepfad qualifizieren.

**AX21-O30-C2 (full) — UNKNOWN**

Berechtigter Draft-/Review-/Readbackpfad sowie erforderliche Zugriffs-, Drift- und Fehlerszenarien sind für jedes benötigte Profil nachgewiesen; Anbietergrenzen bleiben explizit.

**Bewertung:** Exakter Draft-/Readback- und Fehlervertrag ist technisch im kontrollierten Profil geprüft; nicht alle erforderlichen realen SCM-Ziele sind damit abgenommen.

**Umgebung / Methode:** Reale erforderliche Zielmatrix noch nicht vollständig spezifiziert; vorhandene Teilbelege behalten ihre registrierten Umgebungsgrenzen.; Abgleich aktueller qualifizierter Teilprofile mit dem vollständigen Zielkriterium.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Für jedes tatsächlich benötigte SCM-Profil berechtigten Draft/Readback sowie Rechte-/Drift-/Fehlerfälle belegen.

### AX21-O31 – Die benötigten realen CI-Zielprofile und SCM/CI-Kombinationen qualifizieren

**Grenze:** Vollständige benannte CI-Zielmatrix einschließlich erforderlicher Kombinationen verschiedener SCM-/CI-Anbieter; enger Artefaktnachweis alleine ist ein Teilnachweis.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L657-L657) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O01, AX21-O03, AX21-O04, AX21-O05 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O31-C1 (full) — UNKNOWN**

Erforderliche CI-Ziele/Versionen und tatsächliche Runtimecredentials sind benannt; Lauf/Job/Artefakt/Evidenzverarbeitung werden für jedes benötigte Profil ausgeführt.

**Bewertung:** Echter authentifizierter GitHub-Artefaktabruf über Adapter, Worker und EvidenceStore ist belegt. Er deckt weder die vollständige reale CI-Matrix noch unabhängige Job-/Versuchs-/Producerbindung ab.

**Umgebung / Methode:** Reale erforderliche Zielmatrix noch nicht vollständig spezifiziert; vorhandene Teilbelege behalten ihre registrierten Umgebungsgrenzen.; Abgleich aktueller qualifizierter Teilprofile mit dem vollständigen Zielkriterium.

**Ausführungs-/Teilbelege:** [EV-CI-012](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468384) · [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Benötigte reale CI-Ziele/Versionen/Runtimecredentials festlegen und tatsächliche Lauf-/Job-/Artefakt-/Evidenzwirkungen je Profil qualifizieren.

**AX21-O31-C2 (full) — UNKNOWN**

Benötigte Kombinationen verschiedener SCM-/CI-Systeme sowie fehlerhafte Zugriffe/Zuordnungen werden tatsächlich geprüft; fehlende Job-/Versuchs-/Producerfakten bleiben unbekannt.

**Bewertung:** SCM-/CI-Achsen sind im Kern unabhängig und technisch getestet. Erforderliche reale Kreuzkombinationen und ihre Zugriffs-/Kontextfehler sind nicht vollständig qualifiziert.

**Umgebung / Methode:** Reale erforderliche Zielmatrix noch nicht vollständig spezifiziert; vorhandene Teilbelege behalten ihre registrierten Umgebungsgrenzen.; Abgleich aktueller qualifizierter Teilprofile mit dem vollständigen Zielkriterium.

**Ausführungs-/Teilbelege:** [EV-CI-002](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-012](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468384)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Benannte Kombinationen tatsächlich ausführen; unbekannte Providerfelder nicht nachträglich als verifiziert ausgeben.

### AX21-O32 – Echten Identity Provider und erforderliche Zieltransportgrenze qualifizieren

**Grenze:** Später ausgewählter echter IdP plus konkrete interne HTTPS-/CA-/gegebenenfalls erforderliche PQ-Transportgrenze des Zielprofils; lokale Testanmeldung bleibt separat zulässig.

**Normativer Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md#L657-L777) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2-functional-architecture-acceptance.md#capability-to-service-map)

**Planungsvoraussetzungen:** AX21-O21, AX21-O23, AX21-O24, AX21-O28 Diese Liste ist keine automatische Credit-Kaskade.

**AX21-O32-C1 (full) — UNKNOWN**

Benannte reale IdP-/Zielversionen, tatsächliche Rollen/Grants, Callback-/Logout- und Sitzungswirkung sind mit echter Zielkonfiguration geprüft.

**Bewertung:** Gemeinsame Anmeldung, Rollen und Sitzungsgrenzen sind mit Test-IdP geprüft. Der echte Identity Provider darf gemäß Nutzerentscheidung später gewählt werden.

**Umgebung / Methode:** Reale erforderliche Zielmatrix noch nicht vollständig spezifiziert; vorhandene Teilbelege behalten ihre registrierten Umgebungsgrenzen.; Abgleich aktueller qualifizierter Teilprofile mit dem vollständigen Zielkriterium.

**Ausführungs-/Teilbelege:** [EV-CI-003](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [EV-CI-006](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358467681)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Nach späterer Auswahl echte Konfiguration, Callback/Logout, Rollen/Grants und Sitzungswirkung am erforderlichen Ziel qualifizieren.

**AX21-O32-C2 (full) — UNKNOWN**

Das erforderliche Zieltransportprofil einschließlich CA-/Zertifikats- und gegebenenfalls verbindlicher PQ-Anforderung ist festgelegt und tatsächlich geprüft; unzulässige Identitäten/Trust-/Transportzustände werden abgewiesen.

**Bewertung:** Lokales internes HTTPS/CA-Verhalten ist abgegrenzt belegt. Die vollständige reale Transport-/IdP-Zielkonfiguration einschließlich gegebenenfalls verbindlicher besonderer Transportanforderungen ist offen.

**Umgebung / Methode:** Reale erforderliche Zielmatrix noch nicht vollständig spezifiziert; vorhandene Teilbelege behalten ihre registrierten Umgebungsgrenzen.; Abgleich aktueller qualifizierter Teilprofile mit dem vollständigen Zielkriterium.

**Ausführungs-/Teilbelege:** [EV-CI-007](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468088)

**Genaue Quellen / Testdefinitionen:** [Bezug 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Noch erforderlich:** Erforderliches reales Transportprofil festlegen und positive/negative CA-/Identitäts-/Transportfälle dort nachweisen.

## 6. Pflichtgates und getrennte Annahme

Auch technische Querschnittspflichten bleiben vollständig im Scope. Besonders G03 und G04 sind keine optionalen Verwaltungsaufgaben. Ein Securitybefund, der einen bereits gezählten Vertrag tatsächlich widerlegt, muss diesen Vertrag zusätzlich invalidieren; ein pauschaler Scanstatus erlaubt weder allgemeine Unbedenklichkeit noch eine pauschale Behauptung, alle Komponenten seien falsch.

### G01 – Ein verbindlicher Quell- und Orientierungsstand

**G01-C1 (local/full) — UNKNOWN**

Ein Integrationsbranch, exakte Revision/offene lokale Abweichungen, aktuelle V2.1-Kennung und zentrale Statusführung sind nachvollziehbar.

**Beobachtung:** Remote-Branch, exakter HEAD, V2.1-Goal und Draft-PR sind belegt. Persönlicher Mac-Checkout und offene lokale Nutzeränderungen wurden nicht gelesen.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/pull/450)

**Nächster Nachweis:** Für eine lokale Abschlussentscheidung den tatsächlichen Checkout/Dirty-State als Zusatzbeleg binden.

**G01-C2 (local/full) — UNKNOWN**

Bestehende Maintainerarbeit und technische Schema-/Baselineversionen bleiben ohne beauftragten Vertragsgrund unverändert.

**Beobachtung:** Baselinekennungen bleiben in den geprüften Bewertungsverträgen getrennt. Unveränderte private Maintainerarbeit ist hier keine direkt gelesene Quelle.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Nächster Nachweis:** Vor Abschluss den erforderlichen geschützten Ist-Abgleich ohne Änderungen an Nutzerarbeit nachweisen.

### G02 – Alle Inventargegenstände nachvollziehbar zuordnen

**G02-C1 (local/full) — UNKNOWN**

Alle 22 Bereiche, 135 Einstiegspunkte, 37 CI-Definitionen und 16 Betriebsabläufe sind zu Outcome/Dienst/Adapter und Positiv-/Negativnachweis oder einer autorisierten Scopegrenze zugeordnet.

**Beobachtung:** Alle 210 ursprünglichen Subjects sind exakt auf Dienste/Outcomes und vorhandene positive/negative Testdefinitionen abgebildet. Vollständige aktuelle fachliche Ausführung je Pflicht ist noch nicht überall nachgewiesen.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/config/axiom-v2.1-functional-coverage.json) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/generated/reports/axiom-v2.1-functional-coverage.json)

**Nächster Nachweis:** Offene Pflichtkriterien mit tatsächlichen passenden Positiv-/Negativresultaten schließen; vorhandene Definition nicht als Pass ersetzen.

**G02-C2 (local/full) — PASS**

Zuordnungen unterscheiden Definitionen von tatsächlicher Ausführung und fachlicher Abnahme; veraltete historische Statusangaben werden nicht als aktuelle Nachweise verwendet.

**Beobachtung:** Der vorliegende Crosswalk erhält Originalstatus und Definitionen, trennt heutige Ausführung, historische Angaben und fachliche Annahme. Keine pauschale Promotion des bisherigen partial/pending-Ledgers.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/generated/reports/axiom-v2.1-functional-coverage.json)

### G03 – Aktuelle Pflichtvalidierung und Security-Disposition

**G03-C1 (local/full) — PASS**

Das aktuelle vorgeschriebene Prüfsoll und die passenden separaten Runtime/API/Frontend-Prüfungen sind an den geprüften Quellstand gebunden; tatsächliche Ergebnisse und Skips bleiben pro erforderlichem Prüfumfang sichtbar.

**Beobachtung:** Aktuelle Pflicht-/Runtime-/API-/UI-Prüfungen sind mit getesteter Revision, gleicher Treebindung, Ergebnis und Skipumfang einzeln im CI-Register dokumentiert. Das schließt keinen fehlgeschlagenen Lauf.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [Quelle 3](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [Quelle 4](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468178) · [Quelle 5](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358468332)

**G03-C2 (local/full) — FAIL**

Aktuelle relevante Fehler und Security-Befunde sind einzeln behoben oder mit zuständiger dokumentierter Disposition behandelt. Eine Disposition ist kein bestandener Test und erledigt keine fortbestehende funktionale Goalpflicht. Relevante Vertragsbrüche invalidieren betroffene technische Kriterien bis zur Behebung; ein gestarteter Scan gilt nicht als bestandener Befundcheck.

**Beobachtung:** Aktueller nativer Paket-Update-Lauf schlägt fehl. Separater CodeQL-Befundcheck meldet acht Alerts (7 high/1 medium); Einzeltriage/Disposition ist nicht nachgewiesen. Die erfolgreiche Analyseausführung ersetzt den Befundcheck nicht.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358468332) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/runs/150360034228)

**Nächster Nachweis:** Updateursache eingrenzen und korrigierten vollständigen Ablauf belegen; CodeQL-Alerts einzeln auf Herkunft, Betroffenheit und erforderliche Behebung/Behandlung prüfen.

**G03-C3 (local/full) — UNKNOWN**

Die vorhandenen modellneutralen Review-/Routing-/Receiptwege bilden verlangte Rollen und exakte Revisionen korrekt ab; veraltete, unvollständige oder unberechtigt gebundene Reviewpakete werden abgewiesen. Ausgeführte Agentenrollen, Koordinatorsynthese und menschliche Entscheidungen bleiben getrennt.

**Beobachtung:** Vorhandene Review-/Routing-/Receiptimplementierung und ihre Tests sind inventarisiert. Die vollständigen positiven/negativen Mechanismen dieses Querschnittskriteriums wurden hier nicht einzeln qualifiziert.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/agent_review.py) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/agent_routing.py) · [Quelle 3](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/agent_receipts.py)

**Nächster Nachweis:** Passende aktuelle Rollen-/Revisions-/Receipt-Nachweise und Gegenfälle anhand bestehender Wege zuordnen; keine Neuimplementierung allein aus fehlender Zuordnung.

### G04 – Geschützte Referenzen und Autoritätsgrenzen erhalten

**G04-C1 (local/full) — UNKNOWN**

Die tatsächlichen 24 geschützten Pilotdateien werden am geprüften Quellstand gegen die maßgebliche Fingerprintreferenz verglichen; Anzahl/Identität und alle 24 Digests stimmen. Zusätzlich bleiben veröffentlichte Pakete/Tags, historische Signaturen/Ergebnisse und Quellenentscheidungen in ihrem Originalscope unverändert.

**Beobachtung:** Integritätsalgorithmen werden an isolierten Testrepositories geprüft. Ein aktueller vollständiger Istvergleich der tatsächlichen 24 Fingerprints und maßgeblichen historischen Artefakte ist in dieser Prüfung nicht hergestellt.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/tests/test_release_integrity.py)

**Nächster Nachweis:** 24 tatsächliche IDs/Digests gegen verbindliche Referenz prüfen und historischen Tag-/Paket-/Ergebnisbestand passend binden.

**G04-C2 (local/full) — PASS**

Neue Consumer bleiben report-only; Providerstatus und technische Prüfung erteilen keine Trust-/Governance-/Release-/Blockingautorität; reale Nutzerinstallationen sind keine Testfixture.

**Beobachtung:** Inspektierte gemeinsame Dienste und Tests erhalten report-only-/Kandidaten-/TEST-ONLY-Grenzen, verweigern zusätzliche Autoritätsclaims und arbeiten mit isolierten CI-Fixtures. Providererfolg erzeugt keine Governance-/Release-/Blockingfreigabe.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661) · [Quelle 3](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849) · [Quelle 4](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Nächster Nachweis:** Fortlaufende Invariante; neue Auswirkungen oder tatsächliche Gegenbelege erfordern Neubewertung.

**G04-C3 (local/full) — UNKNOWN**

Private Prüf-/Reviewdaten bleiben außerhalb des Checkouts und werden nicht als menschliche Freigabe ausgegeben.

**Beobachtung:** Der Auftrag und die gelesenen Reviewverträge verlangen getrennte private Prüf-/Reviewdaten. Eine vollständige aktuelle Prüfung aller privaten Liefer-/Reviewartefakte liegt hier nicht vor.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/agent_execution.py)

**Nächster Nachweis:** Gültige finale Reviewlieferung mit Speicher-/Scopebindung und getrenntem menschlichem Entscheid verknüpfen.

### G05 – Revisiongebundene Reviews und reviewbare Gesamtlieferung

**G05-C1 (local/full) — UNKNOWN**

Erforderliche Spezialistenreviews und getrennte Steward-Synthese sind tatsächlich ausgeführt, an den stabilen Quellstand gebunden und unterscheiden Implementierung, Agentenreview und menschliche Entscheidung.

**Beobachtung:** Historische Rollenreviews und PR-Receipts sind vorhanden; eine vollständig auf den aktuellen stabilen Zielumfang bezogene Spezialisten-/Steward-Gesamtsynthese wurde nicht als Abschlussbeleg qualifiziert.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/pull/450)

**Nächster Nachweis:** Nach geschlossenen Pflichtkriterien aktuelle gebundene Rollenreviews und getrennte Steward-Synthese nachweisen.

**G05-C2 (local/full) — UNKNOWN**

Die konsolidierte Änderung ist signiert und mit nachvollziehbarem Prüfumfang und offenen Grenzen als reviewbarer Integrations-PR nach main geliefert. Ein ausgeführter Merge ist keine zusätzliche Fertigstellungspflicht.

**Beobachtung:** Draft-PR #450 nach main und deklarierter Prüfumfang sind vorhanden. Der Commit trägt eine Signatur; GitHub verifiziert sie mit no_user nicht als zugeordnet. Die vollständige geforderte Liefer-/Signierbindung ist hier nicht unabhängig abgeschlossen.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/pull/450) · [Quelle 2](https://api.github.com/repos/joku-dev/devsecops-governance-framework/commits/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045)

**Nächster Nachweis:** Signier-/Reviewlieferung mit der im Projekt maßgeblichen Vertrauenskonfiguration binden. Keine Pflicht zu Merge oder Produktivaktivierung hinzufügen.

### G06 – Konkrete erforderliche Betriebs-/Anbietermatrix festlegen

**G06-C1 (local/full) — UNKNOWN**

Das jeweilige lokale beziehungsweise vollständige isolierte Betriebsprofil benennt unterstützte OS-/Runtime-/Datenbank-/Bedienprofile. Im lokalen Profil ist simulierte Anmeldung ausdrücklich erlaubt; eine reale IdP-Auswahl ist dafür nicht erforderlich.

**Beobachtung:** Konkrete geprüfte Profile sind dokumentiert, darunter Ubuntu24.04 amd64/arm64, SQLite, PostgreSQL17, Mac-/Linux-Source-Matrix und Test-IdP. Die gesamte erforderliche lokale Mac-/Datenbank-/Authoring-Matrix ist noch nicht als abschließende Zielauswahl gebunden.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/guides/axiom-v2-runtime-platforms.md)

**Nächster Nachweis:** Erforderliche lokale Varianten aus dem bestehenden Plattformvertrag konkret benennen; simulierte Anmeldung ist bereits erlaubt und verlangt keine erneute IdP-Entscheidung.

**G06-C2 (full) — UNKNOWN**

Nur für das Vollziel: Die tatsächlich benötigten realen SCM-/CI-/IdP-/Transportkombinationen und Versionen sind benannt; bis zur späteren IdP-Entscheidung bleibt der betreffende Vollzielnachweis offen.

**Beobachtung:** Reale erforderliche SCM-/CI-/IdP-/Transportmatrix und Versionen sind noch nicht vollständig festgelegt; IdP-Auswahl ist bewusst vertagt.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Nächster Nachweis:** Später benötigte echte Ziele auswählen und auf O30/O31/O32 sowie reale Autoritätsqualifikation abbilden.

### H01 – Menschliche fachliche und betriebliche Gesamtannahme

**H01-C1 (full) — UNKNOWN**

Die tatsächlich erforderlichen menschlichen fachlichen und betrieblichen Annahmen sind für den konkreten Scope, die geprüfte Revision und die zuständige entscheidungsberechtigte Rolle dokumentiert. Sie bleiben getrennt von technischem Verifikationsgrad und Agentensynthese; reale technische Autoritätsqualifikation wird dadurch nicht ersetzt.

**Beobachtung:** Keine auf den vollständig erfüllten aktuellen V2.1-Scope gebundene fachliche/betriebliche menschliche Schlussannahme festgestellt.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md) · [Quelle 2](https://github.com/joku-dev/devsecops-governance-framework/pull/450)

**Nächster Nachweis:** Nach technischer Zielqualifikation zuständige rollen- und revisionsgebundene Annahmen dokumentieren.

### H02 – Produktive Aktivierung und neue Durchsetzung bleiben gesondert autorisiert

**H02-C1 (full) — NOT_TRIGGERED**

Falls produktive Aktivierung, Veröffentlichung oder neue Durchsetzung tatsächlich beauftragt wird, ist die gesonderte zuständige Entscheidung erforderlich. Solange diese Folgehandlung nicht Bestandteil des Auftrags ist, gilt die Grenze als nicht ausgelöst und blockiert die Fertigstellung des Entwicklungsgoals nicht. Daraus folgen keine Aktivierung und keine positive Releaseautorität.

**Beobachtung:** Die aktuelle Aufgabe umfasst Messung und Entwicklungsbewertung. Produktive Aktivierung oder neue Durchsetzung wurde nicht beauftragt und ist kein Abschlusskriterium dieses Entwicklungsgoals.

**Bezug:** [Quelle 1](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/planning/axiom-v2.1-goal-and-status.md)

**Nächster Nachweis:** Bei einem späteren entsprechenden Auftrag die gesonderte zuständige Entscheidung anwenden; derzeit keine Aktivierung und keine positive Releaseautorität.

## 7. Register der aktuellen CI-Nachweise

Aktueller Bestand: 14 PR-Workflowläufe, davon 13 erfolgreich und einer fehlgeschlagen. Die 27 Checks umfassen 24 success, zwei failure und einen skip. Das sind Ausführungszähler, keine unabhängigen Produktpunkte. Der separate CodeQL-Befundcheck kann fehlschlagen, obwohl der Analyseworkflow erfolgreich lief.

### EV-CI-001 – Mandatory governance validation and reports

**Resultat:** pass · **Umgebung:** GitHub-hosted Linux; pinned validation environment; independent Governance CI and CI v2 invocations

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363218/job/150358468661)

**Belegt:**

- Both actual unittest executions ended OK: each 1257 tests with two skips.
- The required validate-and-report jobs completed successfully on the same inspected source tree.

**Grenzen:**

- Passing whole-suite counts do not by themselves establish every functional-parity criterion; use exact suite/test inclusion with source inspection.
- DOCX policy/directive export was skipped because Pandoc was unavailable; does not prove current DOCX rendering.
- Two suites are repeated execution evidence, not 2514 independent capabilities.

### EV-CI-002 – Native runtime core portability matrix

**Resultat:** pass · **Umgebung:** macOS-latest and Ubuntu-latest, Python 3.12 and 3.13; four hosted matrix jobs

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Belegt:**

- Each OS/Python configuration ran 711 runtime tests and ended OK.
- Observed counts are 48 skips on each macOS configuration and 47 on each Linux configuration.

**Grenzen:**

- Skipped platform/environment cases are not passing evidence.
- Source-tree tests on macOS do not qualify a freshly signed installable Mac package or the user workstation.
- Mapping a specific goal criterion still requires confirming its test is included and not skipped.

### EV-CI-003 – Shared API suite in runtime environments

**Resultat:** pass · **Umgebung:** Same four macOS/Ubuntu and Python 3.12/3.13 jobs; runtime environment with pinned OPA available

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468849)

**Belegt:**

- Each matrix job subsequently ran all 168 API tests with an OK result and no reported skips.

**Grenzen:**

- The separate Control Center application job skipped 20 API cases; use these four full runtime invocations for those included cases.
- Does not establish every real SCM/CI/IdP environment or formal governance acceptance.

### EV-CI-004 – Actual PostgreSQL persistence and recovery cases

**Resultat:** pass · **Umgebung:** GitHub-hosted Linux with isolated real PostgreSQL service, source/target restore databases

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468903)

**Belegt:**

- 15 unittest invocations totaling 173 test cases completed OK with no skips.
- The selected source-defined PostgreSQL transaction, database boundary, restore and package-compatibility scenarios were executed against PostgreSQL rather than a stub.

**Grenzen:**

- Individual test scenarios have their own bounded scopes; these 173 cases overlap other suites.
- Does not prove the failed installed controlled-package A-to-B sequence or unrestricted migration correctness.

### EV-CI-005 – Control Center frontend and application integration

**Resultat:** pass · **Umgebung:** GitHub-hosted application job; frontend Node test runner and API fixture environment

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468178)

**Belegt:**

- 53 frontend cases passed with zero failures and zero skips.
- App API suite ran 168 cases and reported OK with 20 skips.

**Grenzen:**

- The 20 app API skips reflect unavailable pinned OPA configuration here; corresponding all-168/no-skip executions are EV-CI-003.
- This evidence is UI/application test behavior, not independent human visual or usability acceptance.

### EV-CI-006 – Local identity and shared HTTPS browser flow

**Resultat:** pass · **Umgebung:** Browser automation with controlled test OIDC identity and local HTTPS; no enterprise IdP

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358467681)

**Belegt:**

- Login preserves deep link, scopes data and closes the local session.
- A valid login without repository grants produces the distinct empty state.
- An unbound callback remains closed with a safe login error.
- One HTTPS login reaches durable worker processing; logout closes both workspaces.

**Grenzen:**

- Test name "real OIDC login" denotes the exercised protocol/fixture, not a selected enterprise identity service.
- No claim that the user personal computer is configured or a real enterprise IdP is qualified.

### EV-CI-007 – Container access and internal HTTPS boundaries

**Resultat:** pass · **Umgebung:** Containerized Control Center/internal proxy using prepared local CA and test OIDC

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363053/job/150358468088)

**Belegt:**

- Anonymous reads denied; health metadata and callback logs redacted.
- Internal HTTPS passed; untrusted CA rejected and hostname verified.
- Root export and CA persistence passed; proxy error logs redacted.
- Missing OIDC overlay remained closed.

**Grenzen:**

- Job explicitly reports enterprise_idp=not_connected and real_network_and_enterprise_idp=not_accepted.
- Provides local simulation and transport boundary evidence, not customer-network/enterprise IdP qualification.

### EV-CI-008 – Signed native Linux installation and tamper boundaries

**Resultat:** pass · **Umgebung:** Fresh hosted Ubuntu 24.04 amd64 and Ubuntu 24.04 arm64 native-installation jobs; disposable service accounts/systemd

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468816)

**Belegt:**

- Both qualification summaries passed signed preflight, installation, private configuration boundary and active services.
- Authenticated worker evidence, idempotent reapply, restart and durable state/idempotency checks passed.
- Wrong archive digest and conflicting installation returned expected refusal code 2; tampering was rejected.
- Service journal check and controlled service shutdown passed.

**Grenzen:**

- Trust/package profile remains the disposable test profile; no enterprise signing authority or production acceptance inferred.
- Does not cover macOS installation of the current signed package.
- Installation/restart success does not close the failed controlled-package update outcome EV-CI-010.

### EV-CI-009 – Disposable VM retained operator install, migration and restore

**Resultat:** pass · **Umgebung:** Disposable Ubuntu VM/systemd with isolated users, retained portable intake/operator workflows

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358468279)

**Belegt:**

- Install, idempotence, update, rollback, failed activation recovery, draft preservation, import/collision, blocked backup recovery, backup restore, restart and loopback boundary passed.
- Portable schema2 migration retained legacy bytes/IDs/batches; explicit engine activation, restart, schema-aware backup, incompatible downgrade halt and compatible legacy restore passed.
- Actual intake-user migration and schema2 backup/restore retained raw data, jobs, batches and watermark.

**Grenzen:**

- This is the retained operator/portable installation path; it is not the same scenario as the failing native controlled A-to-B package update.
- A retained path may satisfy a goal criterion only if the goal permits that path and the required effect is matched.

### EV-CI-010 – Controlled native package update fails before admission

**Resultat:** fail · **Umgebung:** Hosted Ubuntu controlled installed-A/installed-B native service scenario with PostgreSQL

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358468332)

**Belegt:**

- Current job terminates with TimeoutExpired after 1800 seconds during the installed-B inspect operation labelled B-retained-before-admit.
- Source sequencing and reached trace place capture, fresh PostgreSQL restore and retry-B activation before this inspection.

**Grenzen:**

- Inner cause of the timeout is not established by this audit.
- Explicit admission, reprepare, new B work and later downgrade/rollback cases were not reached and cannot be credited.
- Successful older Mac/user-VM artifact results are not relabeled as this revision.

### EV-CI-011 – CodeQL findings check requires triage

**Resultat:** fail · **Umgebung:** GitHub CodeQL Python analysis and pull-request findings check

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/runs/150360034228)

**Belegt:**

- Eight alerts reported, seven high and one medium.
- Separate CodeQL result check failed although analysis workflow succeeded.

**Grenzen:**

- Individual alert details, introducedness and exploitability were not triaged here.
- Summary warns some alerts may not have been introduced by this large pull request.
- No automatic vulnerability acceptance or release decision.

### EV-CI-012 – Real authenticated GitHub Actions artifact acquisition

**Resultat:** pass · **Umgebung:** Actual GitHub API and artifact storage with ephemeral GitHub Actions token; disposable runtime adapter/worker/EvidenceStore

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363110/job/150358468384)

**Belegt:**

- Actual source run 48891363056 attempt 1, source revision 27569d58…, artifact 16579000412 with two members acquired.
- Provider digest was checked. Actual queued runtime worker and EvidenceStore round trip were used.

**Grenzen:**

- artifact_job_binding=unavailable; artifact_attempt_binding=unavailable; producer_provenance=unverified.
- governance_assessment=false: this artifact proves transport/intake scope, not a substantive governance decision.
- Does not prove persistent user-operated credentials, GitLab access or all required SCM/CI profiles.

### EV-CI-013 – Prepared offline core matches positive and negative reference cases

**Resultat:** pass · **Umgebung:** Linux x86_64, Python 3.13.18, prepared wheelhouse and OPA; Linux unshare network namespace with no external interfaces

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363093/job/150358467735)

**Belegt:**

- Network control probe was denied.
- Prepared-package positive case produced expected pass and exact reference match.
- Prepared-package negative case produced expected fail and exact reference match.
- Output binds source tree 0987bb66… and source commit 7d7a7d6e…; package SHA256 ce176a9081ab69b59c1f044cb23c23b3a01161c841a28ea02040dd4a7600b72d.

**Grenzen:**

- Dependencies were prepared before network isolation.
- actual_vm_updated=false; scanner_databases_prepared=false; ambient_provider_environment=false.
- Does not qualify all scanners, real external providers or a completely offline installation from an unprepared machine.

### EV-CI-014 – Portable intake six-repository restart scenario

**Resultat:** pass · **Umgebung:** Hosted Linux/Python 3.13, source-defined controlled capacity fixture for six repositories

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363296/job/150358468664)

**Belegt:**

- run_portable_intake.py --repositories 6 and its summarizer completed successfully.
- First worker start reported zero recovered tasks; second start recovered one task.
- Scenario completed six executions over six repositories with 56 API calls.

**Grenzen:**

- Controlled six-repository fixture is not a production throughput or arbitrary-scale guarantee.
- No development ETA or token forecast follows from runtime processing speed.

### EV-CI-015 – Retained viewer navigation and escaped-content DOM behavior

**Resultat:** pass · **Umgebung:** Node DOM regression tests for retained viewer, current merge checkout

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363673/job/150358470906)

**Belegt:**

- All six encoded direct links rendered five phases and text without script execution.
- Selection/history back-forward/keyboard targets preserved the selected case.
- Unknown/malicious identifiers produced escaped errors and a working return path.
- Old version-1 data opened overview/unavailable-pilot states; invalid evidence URLs did not execute.

**Grenzen:**

- Four DOM tests are specific viewer behavior evidence, not a full frontend usability/visual or enterprise browser qualification.

### EV-CI-016 – Portable consumer systemd privilege and queue boundary

**Resultat:** pass · **Umgebung:** Actual systemd credentials and isolated UIDs on hosted Linux; portable production CLI fixture

**Quelle:** [aktueller Lauf / Check](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/48891363092/job/150358467863)

**Belegt:**

- Real systemd credentials, isolated UIDs, queue persistence, read-only projection and both timers passed.
- Actual intake UID migration, schema2 backup and compatible legacy restore retained raw/jobs/batches/watermark.
- Reader/publisher isolation, private v2 queue and public projection passed.

**Grenzen:**

- Retained portable CLI scope; complete native result/replay/attestation/finding integration is not inferred.

## 8. Zusätzliche Erfassung für Termine und Token

Die Baseline erlaubt heute die Aussage, welche Verträge technisch belegt sind. Für Termin- und Tokenprognosen fehlen andere Daten. Ein früherer Skill-Aufruf wäre für den Ausgangsstand nützlich gewesen; fortlaufende Daten entstehen erst durch einen Recorder an den tatsächlichen Arbeits- und Modellaufrufen.

### Vorhandener Ansatzpunkt im Repository

Der optionale Review-Runner schreibt bereits einen privaten Eventstream. In agent_execution.py wird dessen Usage aber erst nach Exitcode-/Timeout-, Größen-, JSON-/Schema- und vollständiger Scopeprüfung übernommen. Ein vorheriger Fehler kann empfangene Tokeninformationen aus dem abschließenden Trace auslassen. Fehlende Usage ist deshalb kein belegter Nullverbrauch. agent_codex.py summiert gültige turn.completed-Ereignisse; das sind Turn-Aggregate und keine nachgewiesenen einzelnen Modellaufrufe.

Quellen: [agent_execution.py](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/agent_execution.py) · [agent_codex.py](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/scripts/lib/agent_codex.py) · [bestehende Usage-Dokumentation](https://github.com/joku-dev/devsecops-governance-framework/blob/27569d5835129a7ca3b6ea1aa41f4b7b0ecf0045/docs/operations/agents/agent-usage-tracking.md).

### Vier verbundene Datensätze

| Datensatz | Zweck | Gemeinsame Bindung |
| --- | --- | --- |
| baseline | Versionierter vollständiger Outcome-Scope mit Original-/Aktuell-Sicht, Kriterien, festen Gewichten, Profilen, Abhängigkeiten und normativen Quellen. | outcome_id |
| evidence | Prüfbare Resultate pro Kriterium, Profil und tatsächlichem Teststand, einschließlich fail/skip/unknown und begrenzter Nachweiswirkung. | ['outcome_id', 'criterion_id', 'evidence_id'] |
| work | Beobachtete Work-Lifecycle- und Warteereignisse, erste technische Verifikation, Rework, Scope- und Regimewechsel; offene Arbeit bleibt sichtbar. | ['outcome_id', 'work_episode_id', 'execution_id'] |
| usage | Call- oder Capture-/Turn-Beobachtungen mit klarer Aggregationsebene, Zuordnung, Modellkonfiguration, Prozess- und Validierungsstatus sowie unbekannten Zählern. | ['outcome_id_or_overhead', 'execution_id', 'capture_id_or_leaf_call_id'] |

### Sieben konkrete Einrichtungsarbeiten

Die nachfolgende Arbeit ist hergeleitet und überprüfbar beschrieben. Die Messartefakte dieses Auftrags sind erstellt; Projektintegration, Recorder und automatische CI-Erfassung sind damit noch nicht installiert.

#### MC-01 – Baseline und gemeinsame Identitäten versionieren

Die technisch überprüfte Baseline mit vollständigem Original-/Aktuell-Scope übernehmen. AX21-Oxx und AX21-Oxx-Cx unverändert als Schlüssel verwenden; lokale und vollständige Auswertung aus derselben Outcome-Menge und den Profilpflichten ableiten. Kriterien-/Gewichts-/Scope-Änderungen in neuer Version dokumentieren.

**Zu erfassen:** project_id, goal_id/source_ref, baseline_id/version, scope original/current, outcome_id, criterion_id/version, profile local/full, boundary, fixed_weight_and_basis, unit_class_or_unknown, dependencies, source_revision, cutoff_at/timezone, scope_change_reason/source_ref

**Prüfbarer Abschluss:**

- Jedes der vier Records kann über dasselbe outcome_id auf eine existierende Baselinezeile auflösen; keine verwaisten IDs oder doppelte Outcome-Gewichte.
- Normierte Eingaben für lokalen und vollständigen Endpunkt bestehen die Skill-Konsistenzprüfung und erhalten getrennte snapshot_id/end_point.
- Der vollständige Scope enthält die späteren realen Provider-/Zielqualifikationen weiterhin; lokale Simulation verändert ausschließlich die hierfür dokumentierte lokale Kriteriumsanforderung.
- Unterschiedlich große Ergebnisverträge werden für Prognosen nicht allein wegen Gewicht 1 als vergleichbar deklariert.

**Ansatzpunkte:** {'existing': ['/workspace/scratch/456e33d226ec/axiom_v21_baseline/goal_decomposition.json', '/workspace/scratch/456e33d226ec/axiom_v21_baseline/evidence_registry_ci.json'], 'proposed': ['measurements/axiom-v2.1/baseline/', 'measurements/axiom-v2.1/scope-changes/']}

**Grenzen:** Eine formal gültige Datei authentifiziert weder Belege noch Freigaben. Die retrospektive Baseline liefert keine vergangenen Start-, Aufwands- oder Tokenwerte.

#### MC-02 – CI- und manuelle Belege pro Kriterium exportieren

Einen Collector für bereits ausgeführte CI-Ergebnisse und manuelle Qualification-Receipts ergänzen. Pro Nachweis tatsächlichen getesteten Commit/Artefaktdigest, Umgebung und überprüftes Verhalten sichern; latest-run/attempt-Prüfung und Auswirkung älterer Belege auf den neuen Stand getrennt führen.

**Zu erfassen:** evidence_id, outcome_id, criterion_id/version, profile, run_id, run_attempt, job_id/test_case_id, source_url/artifact_digest, observed_at, meaningful_result pass/fail/skip/unknown, environment/runtime/platform/provider/auth-mode, actual_tested_sha, requested_head_sha, tested_tree_or_artifact_digest, applies_to_sha, applicability_basis/impact_assessment_ref, newer_results_checked_at, skip/mock_limitations

**Prüfbarer Abschluss:**

- Die bestehende CI-Referenz lässt sich reproduzieren: 14 Workflows, 13 success/1 failure und 27 Checks, 24 success/2 failure/1 skipped, ohne damit dieselben Zähler in technische Fortschrittsprozente umzuwandeln.
- Head 27569d58… und getesteter Merge 7d7a7d6e… werden über den nachgewiesen gleichen Tree 0987bb66… verbunden; bei künftigen abweichenden Trees wird die Gleichheit nicht angenommen.
- Ein synthetischer Rerun mit gleicher run_id und neuer run_attempt ersetzt keine Historie und wird als neueste relevante Ausführung erkannt.
- Ein skip, ein grüner Container-Test und ein lokaler Test-IdP werden nicht in einen erfolgreichen echten IdP-, nativen Mac-Package- oder vollständigen Provider-Matrix-Nachweis umgedeutet.
- Ein neu ermittelter alter Pass wird als verbesserte Evidenzlage und nicht als neu implementiertes Outcome ausgewiesen.

**Ansatzpunkte:** {'existing': ['GitHub Actions Run-/Job-/Artifact-APIs', '/workspace/scratch/456e33d226ec/axiom_v21_baseline/evidence_registry_ci.json', '/workspace/scratch/456e33d226ec/axiom_v21_baseline/current_audit_refresh.json'], 'proposed': ['measurements/axiom-v2.1/evidence-index.json', 'existing durable artifact store: evidence/<run_id>/<run_attempt>/']}

**Grenzen:** Ein Exporter prüft nicht automatisch die Semantik jedes Tests; anfängliche fachliche Zuordnung und Änderungen brauchen Review. CI-Buildzeit ist keine Entwicklungsdauer; ein erfolgreicher Job mit übersprungenen Zielprüfungen schließt diese Kriterien nicht. Lokale simulierte Anmeldung und vollständige reale Zielqualifikation bleiben getrennt.

#### MC-03 – Arbeitsereignisse und offene Arbeit erfassen

Einmalig Start-/Endegrenzen definieren. Für jedes neue oder bereits laufende Outcome Ereignisse ready, started, blocked, unblocked, candidate, technically_verified, reopened, invalidated sowie Scope-/Entscheidungswechsel erfassen. Bereits laufende Arbeit mit unbekanntem Start ausdrücklich als unbekannt bzw. erstbeobachtet markieren.

**Zu erfassen:** event_id, outcome_id, work_episode_id, event_kind, occurred_at_with_timezone, recorded_at, source_ref, actor_kind, state_from/to, started_at_or_null, first_observed_at, age_basis, blocking_reason_and_dependency, unblocked_at_or_null, execution_id, regime_id, evidence_refs_for_verification, active_agent_seconds_or_null, human_effort_or_null, CI_execution_seconds_or_null, queue_or_human_wait_intervals

**Prüfbarer Abschluss:**

- Ein kleiner synthetischer Lifecycle start→block→unblock→candidate→verify→reopen ist vollständig rekonstruierbar; Verify verweist auf inspizierbare Kriterienbelege.
- Offene Outcomes erscheinen bis zum Stichtag mit aktuellem WIP-Alter; bei unbekanntem Start erscheint keine erfundene Dauer.
- Derselbe Outcome-Reopen bleibt mit dem ursprünglichen Outcome verbunden und erhält eine neue Episode, ohne frühere Arbeit zurückzusetzen.
- Überlappende Agentenintervalle werden als parallele Arbeit behandelt; ihre aufsummierte Laufzeit wird nicht als Kalenderzeit ausgegeben.
- Fehlende Zeiterfassung bleibt null; Startzeiten werden nicht rückwirkend aus Commit-/PR-Daten erfunden.

**Ansatzpunkte:** {'existing': ['Bestehender Aufgaben-/Review-Workflow; optionaler Review-Runner scripts/lib/agent_execution.py'], 'proposed': ['work event store: AXIOM/outcomes/<outcome_id>/episodes/', 'measurements/axiom-v2.1/work-boundaries.json']}

**Grenzen:** Bestehende CI-/Commit-Zeitpunkte können Nachweiszeitpunkte stützen, aber keine unbeobachteten Arbeitsstarts oder menschlichen Stunden ersetzen. Ein Work-Event allein vergibt kein technisches Abschlussgewicht.

#### MC-04 – Usage unabhängig von Antwortvalidierung sichern

Bei einer künftigen Implementierung execution_id/capture_id und Launch-Metadaten vor Prozessstart anlegen, Usage-Metadaten beim Empfang dauerhaft sichern und auch auf jedem Fehler-/Cancel-Pfad auswerten. Prozessstatus, Turn-Status und Antwortvalidierung getrennt speichern. Der vorhandene prepare_only- und explizite Execute-Vertrag bleibt maßgeblich; die Messung selbst startet keine Providerarbeit.

**Zu erfassen:** execution_id, capture_id, parent_execution_id_or_null, outcome_id_or_unallocated_overhead_reason, source_revision, adapter/normalization/client_version, requested_model/observed_model_or_null, model_config_ref, started_at, finished_at_or_null, launch_attempted/process_started, exit_code_or_null, timed_out, process_status succeeded/failed/cancelled/unknown, result_validation_status, aggregation_level, event_or_turn_identity, input/output/cache/reasoning counters with observed_or_unknown basis, usage_gap_reason

**Prüfbarer Abschluss:**

- Bounded synthetische Tests für Erfolg, nonzero exit, Timeout, manuelle Cancellation, ungültiges JSON, Schemafehler und unvollständigen reviewed_paths-Scope erhalten bereits empfangene gültige Usage unverändert.
- Ein abgebrochener Turn ohne Usage bleibt als fehlender Zähler sichtbar; er wird weder gelöscht noch als nullverbrauchend gezählt.
- Ein Prozess, der gar nicht startet, ist von einem gestarteten Prozess mit unbekanntem Ergebnis unterscheidbar.
- Nach erzwungenem Recorder-/Prozessabbruch bleiben bereits bestätigte Metadaten lesbar; die Start-/Terminal-Inventur zeigt noch offene oder verlorene Runs.
- Die Messausgabe enthält keine Prompt-, Reasoning-, Tool-Output-, Credential- oder Antworttexte und benötigt für diese Tests keinen realen Modellaufruf.

**Ansatzpunkte:** {'existing': ['scripts/lib/agent_execution.py:_execute_command/invoke', 'scripts/lib/agent_codex.py:observations', 'private review execution directories'], 'proposed': ['one metadata sidecar per execution/capture', 'review-run manifest with launch and terminal inventory']}

**Grenzen:** Ein Client kann Usage beim Abbruch überhaupt nicht liefern; ein zuverlässiger Recorder macht diese Lücke sichtbar, beseitigt sie jedoch nicht. Die bereits existierende private Rohstream-Aufzeichnung bedeutet nicht, dass historische vollständige Usage-Bestände vorliegen. Keine stillschweigende Aktivierung live ausgeführter Providerreviews oder Einbau von Modellaufrufen in CI.

#### MC-05 – Usage-Bestand, Aggregation und Zuordnung abstimmen

Jeden Erfassungseinstieg und das Messfenster inventarisieren. Echtes Provider-Leaf-Call-Ledger und Codex-Turn-Aggregate getrennt normalisieren. Capture-ID bei Reimport unverändert lassen; eindeutig zuordnen oder als unallocated overhead behalten. Gemeinsame Planung/Reviews/Subagenten/Fehlversuche/Rework nicht weglassen.

**Zu erfassen:** inventory_id/version/window_start/window_end, entry_points_and_exclusions, expected_launch_or_capture_roster, capture_id/source_digest, leaf_call_id_only_if_actual_leaf, aggregation_level leaf/turn/cumulative, provider/model/config_regime, normalization_version/semantics_ref, outcome_id_or_unallocated_overhead_reason, parent_child_relationship_without_double_count, attempt_status, input_tokens/output_tokens with basis, cache/reasoning subset semantics, missing_usage_reason, inventory_completeness, allocation_method/version

**Prüfbarer Abschluss:**

- Zwei Importe derselben Capture ergeben dieselben IDs und Zähler; widersprüchliche Wiederholungen und überlappende Aggregationsebenen werden abgewiesen.
- Codex-Importer-Ausgabe codex-turn-usage/0.2 bleibt außerhalb des Leaf-only usage.calls-Vertrags von measure.py.
- Empfangene Failed-/Cancelled-Usage bleibt im Bestand; ungemessene IDE-/Web-/andere Sessions werden als Abdeckungslücke ausgewiesen.
- Cache wird nicht zusätzlich zum Input und Reasoning nicht zusätzlich zum Output addiert; fehlende Werte bleiben unknown/null.
- Shared Review/Planung erscheint einmal als unallocated overhead, bis eine dokumentierte einmalige Allokation vorgenommen wurde; die gleiche Capture wird nicht mehreren Outcomes vollständig zugeschlagen.
- Erfasste-Turn-Zählerabdeckung und Vollständigkeit des gesamten Aufrufbestands werden separat berichtet.

**Ansatzpunkte:** {'existing': ['Skill scripts/import_codex_usage.py', 'Skill scripts/measure.py', 'docs/operations/agents/agent-usage-tracking.md'], 'proposed': ['usage inventory manifest', 'durable usage/<capture_id>/ metadata', 'measurements/axiom-v2.1/usage-boundary-and-normalization.json']}

**Grenzen:** Der Codex-Importer liest eine bestehende einzelne geordnete Capture; er startet oder überwacht keine IDE-/Websitzungen. Codex-Teilzähler und eine Turn-Anzahl belegen weder ein vollständiges Leaf-Call-Inventar noch den vollständigen Outcome-Verbrauch. Tokenzählung ist keine Auskunft zu Rechnung, Abo-Limit, Kontoguthaben oder noch verfügbaren Tokens.

#### MC-06 – Feste Messperioden und Kapazitätsregime aufbauen

Ein konkretes Messfenster beginnen und feste Perioden von period_days × 24 Stunden gemäß measure.py wählen, beispielsweise 7 × 24 Stunden mit Grenzen in UTC; Europe/Berlin dient der Anzeige. Bürgerliche Wochen in Europe/Berlin über eine Zeitumstellung werden nicht ungeprüft als feste 168-Stunden-Perioden übernommen. Jeden Periodenabschluss einschließlich null Erstverifikationen speichern. Baseline/Evidence/Work/Usage am gleichen Stichtag verbinden und Unterschiede als Lieferung, Regression, Scope-Änderung oder neu gefundene Evidenz erklären.

**Zu erfassen:** period_start/end in UTC; duration = period_days × 24h; display_timezone, snapshot_id/input_ref/report_ref, method_version, scope_id/version/end_point, first_technical_verification_ids/count, zero_period_included, outcome_unit_class/weight, open_outcome_ids/WIP_age/age_basis, blocked_intervals, available_human_capacity, allowed_agent_parallelism, effective_observed_parallelism, model/context/reasoning/review/tool regime, CI/human_wait_time, capacity_regime_id, regime_change_time/reason, exclusions_and_unknowns

**Prüfbarer Abschluss:**

- Eine absichtlich leere Periode erscheint mit completed_count=0; sie fehlt nicht in der Reihe.
- Ein geändertes Modell, Reviewverfahren, Parallelitätslimit oder verfügbare Kapazität erzeugt ein neues dokumentiertes Regime und wird nicht still mit älteren Beobachtungen gepoolt.
- history.py compare liest die normierten Input-Snapshots; Quellenauffindung und Scopeänderung werden nicht als neue Implementation ausgegeben.
- Die Summe täglicher/periodischer Erstverifikationen lässt sich auf Outcome-Kriterienbelege zurückführen; Reopen/Rework und noch offene Arbeit bleiben daneben sichtbar.
- Ein historisch bereits parallel gemessener Durchsatz wird nicht erneut mit der Agentenzahl multipliziert.
- Jede an measure.py übergebene Periode hat exakt period_days × 24 Stunden; anders lange zivile Kalenderwochen werden vor Eingabe neu gebinnt oder explizit als nicht unterstützte Periodisierung ausgewiesen.

**Ansatzpunkte:** {'existing': ['Skill scripts/measure.py', 'Skill scripts/history.py'], 'proposed': ['measurements/axiom-v2.1/snapshots/', 'measurements/axiom-v2.1/regimes/', 'calendar-period history store']}

**Grenzen:** Wöchentliches Ausführen des Skills erzeugt keine fehlenden Beobachtungen. Eine Zahl an Wochen oder Outcomes garantiert keine Prognosequalität; Vergleichbarkeit, Kapazität und Alter offener Arbeit müssen inhaltlich geprüft werden. Die vielen unterschiedlichen AXIOM-Ergebnisverträge sind nicht automatisch gleichartige Durchsatzeinheiten.

#### MC-07 – Prognosefreigabe und spätere Prüfung einrichten

Drei getrennte Readiness-Felder führen: technischer Scope, Kalenderprognose, Tokenprognose. Vor jeder Zahl Bedingungen, Datenstichtag, vollständigen Restscope, Kohorte, Regime, WIP/Blocker und Ausschlüsse prüfen. Jede Prognose vor dem Ergebnis unveränderlich speichern und später mit completed/open/scope_changed abgleichen.

**Zu erfassen:** forecast_id/target_episode_id, project_id/end_point, scope_id/version, issued_at, data_cutoff_at, method_version/seed, cohort_id/complete_eligible_roster, regime_id, source_refs, remaining_outcome_ids, conditions/unknowns/exclusions, p50/p85_or_null_and_blocked_reason, observed_status completed/open/scope_changed, observation_at/completed_at/scope_changed_at, calibration_claim

**Prüfbarer Abschluss:**

- Eine Prognose wird mit allen Quellen und ihrem Datenstand gespeichert, bevor das Zielergebnis bekannt ist; spätere Rekonstruktion überschreibt sie nicht.
- history.py calibrate behält offene, späte und scope-geänderte Fälle; Ziel-/Scope-/Regime-Kohorten bleiben getrennt. Ergebnis bleibt calibration_claim=not_established, solange eine belastbare Kalibrierung nicht zusätzlich nachgewiesen wurde.
- Ein validierter Testdatensatz mit bereits begonnenem, blockiertem, candidate/reopened/invalidated Outcome oder vorhandener Kriteriumsevidenz verhindert eine v0.2-Tokenzahl.
- Ein vollständiger Startkohortenbestand umfasst auch nicht abgeschlossene/fehlgeschlagene Fälle; es werden nicht nur billige erfolgreiche Outcomes ausgewählt.
- Für AXIOM wird bei derzeit laufendem Restumfang ausdrücklich keine empirische v0.2-Gesamt-Tokenrestprognose ausgegeben; alternative Restarbeitsszenarien werden als Annahmenmodell gekennzeichnet.
- Keine Prognoseausgabe interpretiert Token als Abo-Guthaben oder garantiert aus einem Budget eine Fertigstellung.

**Ansatzpunkte:** {'existing': ['Skill scripts/measure.py', 'Skill scripts/forecast_tokens.py', 'Skill scripts/history.py'], 'proposed': ['immutable forecast registry', 'forecast observation records', 'measurement-readiness report for local/full']}

**Grenzen:** Das v0.2-Tokenmodell unterstützt ausschließlich den gesamten noch nicht begonnenen Rest eines etablierten Endpunkts. Auch ein Label open reicht bei vorhandener Evidenz/Usage nicht; bereits geleistete Tokens dürfen nicht von einer Neutask-Verteilung abgezogen werden. Die laufende AXIOM-Entwicklung benötigt für Residual-Token eine ausdrücklich begründete Szenarioschätzung oder eine künftige Erweiterung für bereits begonnene Arbeit; mehr Daten allein hebt diese Modellgrenze nicht auf. Der einfache Kalender-Bootstrap ist kein Ressourcen-/Abhängigkeitsplaner. Wesentliche unaufgelöste Diagnose-, Providerentscheidungs- oder Betriebsblocker können weiterhin Zahlen sperren. P50/P85 sind Modellquantile, keine nachgewiesenen Lieferwahrscheinlichkeiten; viele Simulationen ersetzen keine Beobachtungshistorie.

### Wann welche Aussage möglich wird

| Fragestellung | Erforderliche zusätzliche Grundlage | Aktuell zulässige Aussage |
| --- | --- | --- |
| Was ist technisch belegt? | Aktuelle vollständige Baseline, passende Kriterienbelege und Gatebewertung | Ergebniszählungen und konkrete offene Pflichten liegen vor |
| Was bewegt sich seit dem letzten Bericht? | Gleichbleibende oder versioniert überleitete Baseline, echte Status-/Nachweisereignisse | Ab dieser Baseline systematisch messbar; frühere Bewertung nicht rückwirkend umrechnen |
| Wann werden wir fertig? | Geeignete vergleichbare Durchsatz-/Dauerhistorie, Nullperioden, WIP-Alter, Rework, Abhängigkeiten, Blockerdiagnose, echte Kapazität und Reviewwartezeiten | Noch keine belastbare Kalenderzahl; Paket-Update-Diagnose und Zielentscheidungen zuerst begrenzen |
| Wie viele Token wurden verbraucht? | Definiertes Fenster, vollständiger Aufruf-/Turnbestand, Aggregationsebene und Zähler inkl. Fehlversuche/Overhead | Keine vollständige heutige oder historische AXIOM-Tokenzahl belegt |
| Wie viele Token fehlen noch? | Vollständige vergleichbare Outcomehistorien und ein für begonnene Restarbeit geeignetes Modell | v0.2-Tokenhelper unterstützt nur gänzlich unbegonnene Restoutcomes; laufendes AXIOM-Goal ist damit nicht direkt prognostizierbar |
| Wie zuverlässig ist die Prognose? | Vorab gespeicherte Prognosen gegen spätere Resultate prüfen, inklusive offener/später/geänderter Fälle | Noch keine nachgewiesene Kalibrierung |

Es gibt keine allgemeine Zahl an Wochen oder Aufgaben, ab der eine Prognose automatisch belastbar wird. Gewicht 1 macht unterschiedlich große Verträge nicht zu vergleichbaren Zeiteinheiten. Mehr Historie allein behebt weder ungeklärte Restarbeit noch ein ungeeignetes Modell. Für bereits laufende Arbeit braucht es ein ausdrücklich bezeichnetes Restarbeitsszenario oder später ein dafür geeignetes Modell.

Feste Kalenderperioden werden als period_days × 24 Stunden in UTC erfasst und in Europe/Berlin angezeigt; Nullperioden bleiben enthalten. Bürgerliche Wochen an einer Zeitumstellung dürfen nicht still als gleich lange Modellperioden gelten. Summierte Agentenlaufzeit ist wegen Parallelität keine Kalenderdauer. Beobachtete Tokens sind kein Abo-Guthaben und kein Fertigstellungsversprechen.

## 9. Vollständiger Inventar-Crosswalk

Die folgende Liste enthält alle 210 ursprünglichen Gegenstände. Mehrfachzuordnungen sind Beziehungen, keine zusätzlichen Gewichte. Konkrete Service-Routen, alle 425 Testdefinitionen, positive/negative IDs und die Zuordnung zu inspizierten Testdateien stehen vollständig in der begleitenden JSON-Baseline.

| Gegenstand | Typ | Originaltitel | Zugeordnete Ergebnisverträge |
| --- | --- | --- | --- |
| FP-01 | areas | Governance-Quellen verwalten | AX21-O06, AX21-O07, AX21-O08 |
| FP-02 | areas | Änderungen an Vorgaben vorbereiten | AX21-O07, AX21-O08, AX21-O15 |
| FP-03 | areas | Herkunft und Zusammenhänge nachweisen | AX21-O09, AX21-O15 |
| FP-04 | areas | DevSecOps-Kontrollen modellieren | AX21-O09, AX21-O10, AX21-O15 |
| FP-05 | areas | DevSecOps-Kontrollen auswerten | AX21-O10, AX21-O12, AX21-O13, AX21-O14 |
| FP-06 | areas | OPA-Prüfregeln ausführen | AX21-O09, AX21-O10, AX21-O11 |
| FP-07 | areas | Architektur-Governance modellieren | AX21-O09, AX21-O11, AX21-O15 |
| FP-08 | areas | Architektur-Bereitschaft bewerten | AX21-O11 |
| FP-09 | areas | Nachweise sammeln und vereinheitlichen | AX21-O03, AX21-O04, AX21-O05, AX21-O12, AX21-O13, AX21-O14 |
| FP-10 | areas | Baselines veröffentlichen und konsumieren | AX21-O22, AX21-O23, AX21-O24 |
| FP-11 | areas | Ergebnisse zentral aufnehmen | AX21-O12, AX21-O13, AX21-O14, AX21-O20 |
| FP-12 | areas | Ergebnisgeschichte schützen | AX21-O14, AX21-O16, AX21-O17, AX21-O26 |
| FP-13 | areas | Vertrauen in Nachweise bewerten | AX21-O03, AX21-O04, AX21-O05, AX21-O16, AX21-O17 |
| FP-14 | areas | Replay und Attestierungen untersuchen | AX21-O16, AX21-O17 |
| FP-15 | areas | Sammlungsfehler behandeln | AX21-O18 |
| FP-16 | areas | Operative Änderungen über PRs veröffentlichen | AX21-O02, AX21-O20, AX21-O30 |
| FP-17 | areas | Status anzeigen und untersuchen | AX21-O14, AX21-O20 |
| FP-18 | areas | Einführung und Betriebsreife bewerten | AX21-O28 |
| FP-19 | areas | Betrieb und eigene Sicherheit überwachen | AX21-O21, AX21-O24, AX21-O25, AX21-O26, AX21-O27 |
| FP-20 | areas | Reviews, Validierung und Kommunikation unterstützen | AX21-O07, AX21-O08, AX21-O09, AX21-O10, AX21-O11, AX21-O29 |
| FP-21 | areas | Findings, Entscheidungen und Maßnahmen im Lifecycle verfolgen | AX21-O19 |
| FP-22 | areas | Dokumentation nach Implementierungs-Merges abgleichen | AX21-O29 |
| EP-001 | entrypoints | scripts/adapt_document_consistency_provider_response.py | AX21-O07, AX21-O08 |
| EP-002 | entrypoints | scripts/assess_governance_repository_security.py | AX21-O21, AX21-O24 |
| EP-003 | entrypoints | scripts/bootstrap_source_document_intake_env.sh | AX21-O15 |
| EP-004 | entrypoints | scripts/bootstrap_validation_env.sh | AX21-O09, AX21-O10, AX21-O11 |
| EP-005 | entrypoints | scripts/check_lifecycle_personal_channel.py | AX21-O19 |
| EP-006 | entrypoints | scripts/check_public_artifact_hygiene.py | AX21-O21, AX21-O24 |
| EP-007 | entrypoints | scripts/check_repo_governance_integration.py | AX21-O28 |
| EP-008 | entrypoints | scripts/check_repository_onboarding_readiness.py | AX21-O28 |
| EP-009 | entrypoints | scripts/collect_architecture_release_input.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-010 | entrypoints | scripts/collect_devsecops_release_input.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-011 | entrypoints | scripts/collect_vulnerability_scan_evidence.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-012 | entrypoints | scripts/consumer_intake.py | AX21-O18 |
| EP-013 | entrypoints | scripts/control_evaluation.py | AX21-O10 |
| EP-014 | entrypoints | scripts/deploy_vm.py | AX21-O25, AX21-O26, AX21-O27 |
| EP-015 | entrypoints | scripts/deploy_vm.sh | AX21-O25, AX21-O26, AX21-O27 |
| EP-016 | entrypoints | scripts/dispatch_governance_agents.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-017 | entrypoints | scripts/evaluate_agent_reviews.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-018 | entrypoints | scripts/evaluate_document_consistency_semantic_report.py | AX21-O07, AX21-O08 |
| EP-019 | entrypoints | scripts/export_repository_sbom.py | AX21-O21, AX21-O24 |
| EP-020 | entrypoints | scripts/generate_agent_usage_snapshot.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-021 | entrypoints | scripts/generate_architecture_governance_report.py | AX21-O11 |
| EP-022 | entrypoints | scripts/generate_architecture_results_index.py | AX21-O14, AX21-O20 |
| EP-023 | entrypoints | scripts/generate_architecture_source_replacement_assessment.py | AX21-O15 |
| EP-024 | entrypoints | scripts/generate_architecture_traceability_csv.py | AX21-O09, AX21-O15 |
| EP-025 | entrypoints | scripts/generate_automation_report.py | AX21-O09, AX21-O15 |
| EP-026 | entrypoints | scripts/generate_blocking_mode_alignment.py | AX21-O28 |
| EP-027 | entrypoints | scripts/generate_blocking_readiness.py | AX21-O28 |
| EP-028 | entrypoints | scripts/generate_control_coverage_report.py | AX21-O09, AX21-O15 |
| EP-029 | entrypoints | scripts/generate_control_evaluation_report.py | AX21-O10 |
| EP-030 | entrypoints | scripts/generate_devsecops_governance_report.py | AX21-O10 |
| EP-031 | entrypoints | scripts/generate_document_consistency_review_manifest.py | AX21-O07, AX21-O08 |
| EP-032 | entrypoints | scripts/generate_document_consistency_review_model.py | AX21-O07, AX21-O08 |
| EP-033 | entrypoints | scripts/generate_document_control_matrix.py | AX21-O09, AX21-O15 |
| EP-034 | entrypoints | scripts/generate_end_to_end_governance_report.py | AX21-O10 |
| EP-035 | entrypoints | scripts/generate_evidence_agent_provenance_index.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-036 | entrypoints | scripts/generate_governance_change_impact_report.py | AX21-O15 |
| EP-037 | entrypoints | scripts/generate_governance_compliance_result.py | AX21-O10 |
| EP-038 | entrypoints | scripts/generate_governance_graph.py | AX21-O09, AX21-O15 |
| EP-039 | entrypoints | scripts/generate_governance_lifecycle_exceptions.py | AX21-O19 |
| EP-040 | entrypoints | scripts/generate_governance_lifecycle_index.py | AX21-O19 |
| EP-041 | entrypoints | scripts/generate_governance_lifecycle_overview.py | AX21-O19 |
| EP-042 | entrypoints | scripts/generate_governance_lifecycle_pilot.py | AX21-O19 |
| EP-043 | entrypoints | scripts/generate_governance_lifecycle_viewer.py | AX21-O19 |
| EP-044 | entrypoints | scripts/generate_governance_traceability_csv.py | AX21-O09, AX21-O15 |
| EP-045 | entrypoints | scripts/generate_harmonized_requirements_maturity_report.py | AX21-O09, AX21-O15 |
| EP-046 | entrypoints | scripts/generate_implemented_requirement_migration.py | AX21-O07, AX21-O08 |
| EP-047 | entrypoints | scripts/generate_intake_health.py | AX21-O18 |
| EP-048 | entrypoints | scripts/generate_lifecycle_pilot_actions.py | AX21-O19 |
| EP-049 | entrypoints | scripts/generate_lifecycle_pilot_validation.py | AX21-O19 |
| EP-050 | entrypoints | scripts/generate_multi_consumer_readiness.py | AX21-O28 |
| EP-051 | entrypoints | scripts/generate_open_gap_report.py | AX21-O09, AX21-O15 |
| EP-052 | entrypoints | scripts/generate_operations_report.py | AX21-O21, AX21-O24 |
| EP-053 | entrypoints | scripts/generate_personal_channel_evidence.py | AX21-O19 |
| EP-054 | entrypoints | scripts/generate_personal_channel_probe.py | AX21-O19 |
| EP-055 | entrypoints | scripts/generate_pipeline_baseline_report.py | AX21-O09, AX21-O15 |
| EP-056 | entrypoints | scripts/generate_pipeline_evidence.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-057 | entrypoints | scripts/generate_platform_context.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-058 | entrypoints | scripts/generate_portable_candidate_index.py | AX21-O14, AX21-O20 |
| EP-059 | entrypoints | scripts/generate_portfolio_onboarding_status.py | AX21-O28 |
| EP-060 | entrypoints | scripts/generate_pra_requirement_platform_review.py | AX21-O07, AX21-O08 |
| EP-061 | entrypoints | scripts/generate_replay_triage_report.py | AX21-O16, AX21-O17 |
| EP-062 | entrypoints | scripts/generate_repository_results_index.py | AX21-O14, AX21-O20 |
| EP-063 | entrypoints | scripts/generate_source_document_intake_review_briefs.py | AX21-O15 |
| EP-064 | entrypoints | scripts/generate_source_document_intake_status.py | AX21-O15 |
| EP-065 | entrypoints | scripts/generate_source_document_process_status.py | AX21-O15 |
| EP-066 | entrypoints | scripts/generate_source_document_requirement_delta.py | AX21-O15 |
| EP-067 | entrypoints | scripts/generate_source_lineage_report.py | AX21-O15 |
| EP-068 | entrypoints | scripts/generate_status_viewer.py | AX21-O20 |
| EP-069 | entrypoints | scripts/generate_traceability_csv.py | AX21-O09, AX21-O15 |
| EP-070 | entrypoints | scripts/generate_typed_evidence_results_index.py | AX21-O14, AX21-O20 |
| EP-071 | entrypoints | scripts/governance_runtime.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-072 | entrypoints | scripts/import_harmonized_requirements_workbook.py | AX21-O07, AX21-O08 |
| EP-073 | entrypoints | scripts/install_validation_opa.py | AX21-O09, AX21-O10, AX21-O11 |
| EP-074 | entrypoints | scripts/intake_architecture_github_actions_run.py | AX21-O14, AX21-O20 |
| EP-075 | entrypoints | scripts/intake_ci_artifact_bundle.py | AX21-O14, AX21-O20 |
| EP-076 | entrypoints | scripts/intake_evidence_trust_github_actions_run.py | AX21-O12, AX21-O13, AX21-O14 |
| EP-077 | entrypoints | scripts/intake_github_actions_run.py | AX21-O14, AX21-O20 |
| EP-078 | entrypoints | scripts/intake_governance_lifecycle_action.py | AX21-O19 |
| EP-079 | entrypoints | scripts/intake_governance_lifecycle_observation.py | AX21-O19 |
| EP-080 | entrypoints | scripts/intake_governance_result.py | AX21-O14, AX21-O20 |
| EP-081 | entrypoints | scripts/intake_ha_container_trust.py | AX21-O12, AX21-O13, AX21-O14 |
| EP-082 | entrypoints | scripts/intake_lifecycle_pilot_action.py | AX21-O19 |
| EP-083 | entrypoints | scripts/intake_lifecycle_pilot_run.py | AX21-O19 |
| EP-084 | entrypoints | scripts/intake_measured_l1.py | AX21-O12, AX21-O13, AX21-O14 |
| EP-085 | entrypoints | scripts/intake_measured_security.py | AX21-O12, AX21-O13, AX21-O14 |
| EP-086 | entrypoints | scripts/intake_portable_evidence.py | AX21-O03, AX21-O04, AX21-O05 |
| EP-087 | entrypoints | scripts/intake_staging_deployment_evidence.py | AX21-O12, AX21-O13, AX21-O14 |
| EP-088 | entrypoints | scripts/manage_requirement_lifecycle.py | AX21-O07, AX21-O08 |
| EP-089 | entrypoints | scripts/observe_provider_assurance.py | AX21-O16, AX21-O17 |
| EP-090 | entrypoints | scripts/package_governance_runtime.py | AX21-O22, AX21-O23, AX21-O24 |
| EP-091 | entrypoints | scripts/portable_consumer_intake.py | AX21-O18 |
| EP-092 | entrypoints | scripts/preflight_lifecycle_live_evidence.py | AX21-O19 |
| EP-093 | entrypoints | scripts/prepare_collection_attempt_retry.py | AX21-O18 |
| EP-094 | entrypoints | scripts/prepare_document_consistency_semantic_catalog_run.py | AX21-O07, AX21-O08 |
| EP-095 | entrypoints | scripts/prepare_lifecycle_architecture_candidates.py | AX21-O19 |
| EP-096 | entrypoints | scripts/prepare_lifecycle_devsecops_candidates.py | AX21-O19 |
| EP-097 | entrypoints | scripts/prepare_lifecycle_pilot_action.py | AX21-O19 |
| EP-098 | entrypoints | scripts/publish_consumer_lifecycle.py | AX21-O02, AX21-O20, AX21-O30 |
| EP-099 | entrypoints | scripts/publish_document_consistency_projection.py | AX21-O02, AX21-O20, AX21-O30 |
| EP-100 | entrypoints | scripts/publish_operational_update.py | AX21-O02, AX21-O20, AX21-O30 |
| EP-101 | entrypoints | scripts/publish_self_security_refresh.py | AX21-O02, AX21-O20, AX21-O30 |
| EP-102 | entrypoints | scripts/publish_typed_evidence_assurance_update.py | AX21-O02, AX21-O20, AX21-O30 |
| EP-103 | entrypoints | scripts/publishing/build_executive_presentation.mjs | AX21-O29 |
| EP-104 | entrypoints | scripts/publishing/build_executive_whitepaper.py | AX21-O29 |
| EP-105 | entrypoints | scripts/publishing/build_repository_presentation.mjs | AX21-O29 |
| EP-106 | entrypoints | scripts/reconcile_documentation_after_merge.py | AX21-O29 |
| EP-107 | entrypoints | scripts/record_agent_review.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-108 | entrypoints | scripts/record_collection_attempt.py | AX21-O18 |
| EP-109 | entrypoints | scripts/record_evidence_agent_provenance.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-110 | entrypoints | scripts/record_intake_event.py | AX21-O18 |
| EP-111 | entrypoints | scripts/render_governance_documents.py | AX21-O29 |
| EP-112 | entrypoints | scripts/report_agent_review_status.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-113 | entrypoints | scripts/run_agent_reviews.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-114 | entrypoints | scripts/run_consumer_lifecycle.py | AX21-O19 |
| EP-115 | entrypoints | scripts/run_demo.py | AX21-O29 |
| EP-116 | entrypoints | scripts/run_governance_lifecycle_action_demo.py | AX21-O19 |
| EP-117 | entrypoints | scripts/run_governance_lifecycle_closure_demo.py | AX21-O19 |
| EP-118 | entrypoints | scripts/run_governance_lifecycle_exception_demo.py | AX21-O19 |
| EP-119 | entrypoints | scripts/run_governance_lifecycle_synthetic_demo.py | AX21-O19 |
| EP-120 | entrypoints | scripts/run_lifecycle_pilot_update.py | AX21-O19 |
| EP-121 | entrypoints | scripts/serve_governance_workbench.py | AX21-O06, AX21-O07 |
| EP-122 | entrypoints | scripts/simulate_consumer_scale.py | AX21-O28 |
| EP-123 | entrypoints | scripts/start_governance_workbench.sh | AX21-O06, AX21-O07 |
| EP-124 | entrypoints | scripts/validate_all.sh | AX21-O09, AX21-O10, AX21-O11 |
| EP-125 | entrypoints | scripts/validate_ci_artifact_bundle.py | AX21-O14, AX21-O20 |
| EP-126 | entrypoints | scripts/validate_document_consistency_review.py | AX21-O07, AX21-O08 |
| EP-127 | entrypoints | scripts/validate_document_consistency_review_operations.py | AX21-O07, AX21-O08 |
| EP-128 | entrypoints | scripts/validate_document_consistency_semantic_review.py | AX21-O07, AX21-O08 |
| EP-129 | entrypoints | scripts/validate_evidence_agent_provenance.py | AX21-O07, AX21-O08, AX21-O29 |
| EP-130 | entrypoints | scripts/validate_governance_lifecycle_contracts.py | AX21-O19 |
| EP-131 | entrypoints | scripts/validate_governance_lifecycle_ledger.py | AX21-O19 |
| EP-132 | entrypoints | scripts/validate_governance_repo.py | AX21-O09, AX21-O10, AX21-O11 |
| EP-133 | entrypoints | scripts/validate_requirement_lifecycle.py | AX21-O07, AX21-O08 |
| EP-134 | entrypoints | scripts/validate_runtime_governance.py | AX21-O09, AX21-O10, AX21-O11 |
| EP-135 | entrypoints | scripts/verify_evidence_attestation.py | AX21-O16, AX21-O17 |
| CI-001 | ci_workflows | .github/workflows/agent-review-status.yml | AX21-O07, AX21-O08, AX21-O29 |
| CI-002 | ci_workflows | .github/workflows/architecture-baseline-l1-v0.1.0.yml | AX21-O11 |
| CI-003 | ci_workflows | .github/workflows/codeql.yml | AX21-O21, AX21-O24 |
| CI-004 | ci_workflows | .github/workflows/consumer-lifecycle-guard.yml | AX21-O19 |
| CI-005 | ci_workflows | .github/workflows/consumer-lifecycle-update.yml | AX21-O19 |
| CI-006 | ci_workflows | .github/workflows/dependency-review.yml | AX21-O21, AX21-O24 |
| CI-007 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.0.0.yml | AX21-O10 |
| CI-008 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.1.0.yml | AX21-O10 |
| CI-009 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.1.1.yml | AX21-O10 |
| CI-010 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.1.2.yml | AX21-O10 |
| CI-011 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.1.3.yml | AX21-O10 |
| CI-012 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.2.0.yml | AX21-O10 |
| CI-013 | ci_workflows | .github/workflows/devsecops-baseline-l1-v1.2.1.yml | AX21-O10 |
| CI-014 | ci_workflows | .github/workflows/devsecops-baseline-reusable.yml | AX21-O10 |
| CI-015 | ci_workflows | .github/workflows/devsecops-portable-v1.yml | AX21-O10 |
| CI-016 | ci_workflows | .github/workflows/doc-as-code-preview.yml | AX21-O29 |
| CI-017 | ci_workflows | .github/workflows/documentation-refresh.yml | AX21-O29 |
| CI-018 | ci_workflows | .github/workflows/governance-ci-v2.yml | AX21-O09, AX21-O10, AX21-O11 |
| CI-019 | ci_workflows | .github/workflows/governance-ci.yml | AX21-O09, AX21-O10, AX21-O11 |
| CI-020 | ci_workflows | .github/workflows/governance-operations.yml | AX21-O21, AX21-O24 |
| CI-021 | ci_workflows | .github/workflows/governance-repository-security.yml | AX21-O21, AX21-O24 |
| CI-022 | ci_workflows | .github/workflows/intake-architecture-result.yml | AX21-O14, AX21-O20 |
| CI-023 | ci_workflows | .github/workflows/intake-evidence-trust.yml | AX21-O12, AX21-O13, AX21-O14 |
| CI-024 | ci_workflows | .github/workflows/intake-governance-result.yml | AX21-O14, AX21-O20 |
| CI-025 | ci_workflows | .github/workflows/lifecycle-pilot-update.yml | AX21-O19 |
| CI-026 | ci_workflows | .github/workflows/portable-capacity.yml | AX21-O28 |
| CI-027 | ci_workflows | .github/workflows/portfolio-status.yml | AX21-O28 |
| CI-028 | ci_workflows | .github/workflows/publish-docs.yml | AX21-O29 |
| CI-029 | ci_workflows | .github/workflows/refresh-governance-repository-security.yml | AX21-O21, AX21-O24 |
| CI-030 | ci_workflows | .github/workflows/repository-sbom.yml | AX21-O21, AX21-O24 |
| CI-031 | ci_workflows | .github/workflows/requirement-lifecycle.yml | AX21-O19 |
| CI-032 | ci_workflows | .github/workflows/retry-collection-attempt.yml | AX21-O18 |
| CI-033 | ci_workflows | .github/workflows/runtime-package.yml | AX21-O22, AX21-O23, AX21-O24 |
| CI-034 | ci_workflows | .github/workflows/source-document-intake.yml | AX21-O06, AX21-O07 |
| CI-035 | ci_workflows | .github/workflows/viewer-ui.yml | AX21-O20 |
| CI-036 | ci_workflows | .github/workflows/vm-installation.yml | AX21-O22, AX21-O23, AX21-O24 |
| CI-037 | ci_workflows | .github/workflows/workbench-ui.yml | AX21-O06, AX21-O07 |
| OP-install | operating_workflows | install | AX21-O22, AX21-O23, AX21-O24 |
| OP-repeat-install | operating_workflows | repeat-install | AX21-O22, AX21-O23, AX21-O24 |
| OP-start-stop-restart | operating_workflows | start-stop-restart | AX21-O25, AX21-O26, AX21-O27 |
| OP-paused-shadow-collect | operating_workflows | paused-shadow-collect | AX21-O18 |
| OP-publication-reconcile | operating_workflows | publication-reconcile | AX21-O02, AX21-O20, AX21-O30 |
| OP-update | operating_workflows | update | AX21-O25, AX21-O26, AX21-O27 |
| OP-failed-activation-recover | operating_workflows | failed-activation-recover | AX21-O25, AX21-O26, AX21-O27 |
| OP-backup-verify | operating_workflows | backup-verify | AX21-O25, AX21-O26, AX21-O27 |
| OP-restore-inactive | operating_workflows | restore-inactive | AX21-O25, AX21-O26, AX21-O27 |
| OP-compatible-state-cutover | operating_workflows | compatible-state-cutover | AX21-O25, AX21-O26, AX21-O27 |
| OP-credential-isolation-rotation | operating_workflows | credential-isolation-rotation | AX21-O25, AX21-O26, AX21-O27 |
| OP-rollback | operating_workflows | rollback | AX21-O25, AX21-O26, AX21-O27 |
| OP-source-authoring-review | operating_workflows | source-authoring-review | AX21-O07, AX21-O08 |
| OP-release-candidate-publish | operating_workflows | release-candidate-publish | AX21-O22, AX21-O23, AX21-O24 |
| OP-accepted-result-intake | operating_workflows | accepted-result-intake | AX21-O14, AX21-O20 |
| OP-lifecycle-consent-action-close-reopen | operating_workflows | lifecycle-consent-action-close-reopen | AX21-O19 |

## 10. Offene Festlegungen und gezielte nächste Nachweise

Die genaue echte SCM-/CI-/IdP-/Transportmatrix bleibt bewusst offen und wird später beschlossen. Die Baseline enthält Auswahl und Qualifikation als Pflicht, ohne heute Anbieter oder Versionen zu erfinden. Auch das genaue erforderliche lokale Mac-/Datenbank-/Authoringprofil muss bei der praktischen Qualifikation benannt werden.

Der aktuelle native Paket-Update-Lauf endet nach 1.800 Sekunden bei B-retained-before-admit. Die innere Ursache ist noch nicht bestimmt. Ein gezielter Diagnoseauftrag muss die Stufe reproduzieren, die Ursache eingrenzen und eine Korrektur mit anschließendem vollständigem positiven/negativen Ablauf nachweisen. Eine Diagnose allein erfüllt den Elternvertrag O27 nicht.

Der CodeQL-Befundcheck meldet acht Alerts (sieben high, einen medium). Herkunft, Betroffenheit und Ausnutzbarkeit wurden hier nicht einzeln triagiert; aus der Checkzahl wird keine Zahl neu eingeführter Schwachstellen abgeleitet. Notwendig sind Einzelprüfung und nachvollziehbare Behebung oder zuständige Behandlung, ohne fortbestehende funktionale Anforderungen wegzuerklären.

Für Dokumentexport und Mac-Betrieb zunächst die genaue Wiederverwendbarkeit vorhandener Nachweise prüfen. Neue Tests sind nur für verbleibende Vertrags- oder Umgebungsrisiken nötig. Bestehende Lifecycle-, Collector- und Rendererfunktionen werden nicht allein wegen einer fehlenden neuen API-Fassade neu implementiert.

## 11. Dateien und Wiederholung der Messung

Die JSON-Baseline enthält den vollständigen Kriterien-/Gate-/Evidenz-/Inventar-/Erfassungsplan sowie beide unveränderten Rechnerausgaben. Die zwei separaten Snapshotdateien folgen exakt dem Skill-Schema 0.1 und lassen sich mit Methode 0.2.0 validieren und auswerten.

```bash
python3 scripts/measure.py validate AXIOM_V2_1_Lokal_Messsnapshot_2026-12-12.json
python3 scripts/measure.py report AXIOM_V2_1_Lokal_Messsnapshot_2026-12-12.json
python3 scripts/measure.py validate AXIOM_V2_1_Gesamt_Messsnapshot_2026-12-12.json
python3 scripts/measure.py report AXIOM_V2_1_Gesamt_Messsnapshot_2026-12-12.json
```

Die Befehle gelten aus dem installierten Skill-Verzeichnis mit entsprechendem Pfad zu den Snapshotdateien. Ein erfolgreicher Validator prüft Form, Referenzen und interne Regeln; er ersetzt die dokumentierte fachliche Quellenprüfung nicht.

Für Folgeerhebungen dieselben Outcome-/Kriteriums-IDs verwenden, Scope-/Gewichts-/Kriteriumsänderungen versionieren und vorherige Snapshots bewahren. Verbesserte Evidenz, neue Implementierung, Regression und geänderter Scope werden als unterschiedliche Ursachen ausgewiesen. Automatische Telemetrie oder eine regelmäßige Hintergrundmessung wurde durch diesen Auftrag nicht eingerichtet.
