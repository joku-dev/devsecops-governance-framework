# AXIOM Control Center: lesender API- und Identity-Pilot

Die lesenden Snapshotrouten und die geschützten V2.1-Runtimejobs sind getrennte
Verträge. Die aktuellen `/api/runtime/v1`-Aufnahme-/Bewertungsabläufe stehen im
[Streaming-/Measured-Leitfaden](../../docs/operations/guides/axiom-v2.1-streaming-measured.md);
die Gesamt- und Betriebsabnahme bleibt im
[V2.1-Goal](../../docs/operations/planning/axiom-v2.1-goal-and-status.md) offen.

Dieser Adapter liefert bereits veröffentlichte, versionierte AXIOM-Ergebnisse
für das Control Center. Er lädt beim Start einen konsistenten Snapshot. Er führt
keine Sammlung, OPA-Auswertung, neue Trust- oder Freshness-Bewertung aus und
schreibt weder Governance-Dateien noch Audit-Daten. Die bestehende Workbench
wird weder importiert noch als Remote-API veröffentlicht.

Der Pilot hat zwei ausdrücklich gewählte Profile: `public` für den bisherigen
lokalen Zugriff ohne Anmeldung und `oidc` für Anmeldung über einen Enterprise-IdP
mit serverseitigen Repository-Freigaben. Ein fehlendes oder ungültiges Profil
verhindert den Start. Fehler der OIDC-Konfiguration oder des Providers führen
niemals zum öffentlichen Profil.

In beiden Profilen bleiben die Daten die bereits veröffentlichten Snapshots.
Private Datenadapter, persistierte Audit-Fälle, schreibende Governance-Aktionen
und eine Freigabe des produktiven Remote-Betriebs sind separate Arbeitspakete.

## Start und Test

Vom Repository-Wurzelverzeichnis, mit Python 3.12:

```bash
python3.12 -m venv services/control-center-api/.venv
services/control-center-api/.venv/bin/python -m pip install --require-hashes -r services/control-center-api/requirements-dev.lock
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m unittest discover -s services/control-center-api/tests -v
AXIOM_AUTH_MODE=public PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m uvicorn axiom_control_center.app:create_app --factory --host 127.0.0.1 --port 8767 --workers 1 --no-access-log
```

Für die Laufzeit genügt `requirements.lock`. Die API-Tests sind vom bestehenden
Repository-Testlauf getrennt und fügen dessen Umgebung keine Web-Abhängigkeiten
hinzu. Die Lock-Dateien pinnen alle Abhängigkeiten und enthalten die SHA256-Hashes
der PyPI-Release-Artefakte. Regeneration erfolgt kontrolliert aus den jeweiligen
`requirements*.txt`, z. B. mit `pip-compile --generate-hashes`.

## HTTP-Vertrag v1

| Route | Inhalt |
| --- | --- |
| `GET /api/v1/health` | `200`, wenn der beim Start geladene Snapshot validiert wurde; andernfalls `503`. Im OIDC-Profil nur `{status:"ready"}` ohne Quellen-Metadaten. Kein Collector- oder IdP-Heartbeat. |
| `GET /api/v1/auth/session` | `{mode, authenticated, user, csrf_token, expires_at}`; anonym `user`, `csrf_token` und `expires_at` jeweils `null`. |
| `GET /api/v1/auth/login` | Im OIDC-Profil Redirect zum konfigurierten Provider mit Code, PKCE/S256, State und Nonce. |
| `GET /api/v1/auth/callback` | Einmaliger Code-Tausch; danach Redirect ausschließlich auf die konfigurierte Startseite. |
| `POST /api/v1/auth/logout` | Lokale Session löschen; exakter `Origin` und `X-CSRF-Token` erforderlich, Erfolg `204`. |
| `GET /api/v1/repositories` | `{meta, repositories}` mit getrennten offiziellen Domainresultaten und gemessener L1-Zusammenfassung. |
| `GET /api/v1/repositories/{owner}/{name}` | `{meta, repository}`; gemessene Controls, Verifikationsgrenzen und gegebenenfalls exakt gebundene Assurance. |
| `GET /api/v1/repositories/{owner}/{name}/controls/{control_id}` | `{meta, repository_id, assessment, control, evidence_sources, assurance, assurance_source, assurance_verified_at}`. |
| `GET /api/v1/openapi.json` | Maschinenlesbarer Pydantic-/OpenAPI-Vertrag. |

Swagger-/ReDoc-Seiten sind deaktiviert; der Dienst lädt keine UI-Skripte von
externen CDNs. Es gibt keine Datei-, URL-, Download-, Workbench- oder Governance-Schreib-API.
Unbekannte Repositories/Controls ergeben `404`, Schreibmethoden auf vorhandenen
Datenrouten `405`, ungültige oder inkonsistente Quelldaten `503`.

Im OIDC-Profil benötigen alle drei Repository-/Control-Routen eine gültige
lokale Session, sonst `401`. Die Liste wird serverseitig auf freigegebene
Repositories begrenzt; jede Detail- und Control-Route prüft dieselbe exakte
Repository-Freigabe selbst. Ein anderer oder nicht freigegebener Repository-Pfad
ergibt `404`, ohne dessen Existenz zu bestätigen. Ein gültig angemeldeter
Principal ohne passende lokale Grants erhält eine leere Liste. Browserseitig
gesendete Benutzer-, Gruppen-, Rollen- oder Bearer-Header schaffen keine Rechte.
Alle API-Antworten tragen `Cache-Control: no-store` und `Vary: Cookie`.

## Geschütztes OIDC-Profil

Der Dienst ist ein Backend-for-Frontend. Er verwendet Authlib für den
Authorization-Code-Flow mit PKCE/S256 und joserfc für die kryptografische
Tokenprüfung. Provider-Tokens werden nur auf dem Server verarbeitet und nach
der Anmeldung verworfen. Der Browser erhält einen zufälligen opaken Cookie;
Identität, CSRF-Token und Repository-Grants liegen im Arbeitsspeicher des Dienstes.
Eine Session ist kein JWT und enthält keine lesbaren Claims.

| Umgebungsvariable | Bedeutung |
| --- | --- |
| `AXIOM_AUTH_MODE` | Erforderlich: `public` oder `oidc`. |
| `AXIOM_PUBLIC_ORIGIN` | Im OIDC-Profil erforderlich: exakter HTTPS-Origin ohne abschließenden Slash oder Pfad, z. B. `https://control.example.org`. |
| `AXIOM_OIDC_ISSUER` | Erforderliche exakte HTTPS-Issuer-ID; ein Tenant-Pfad ist zulässig. |
| `AXIOM_OIDC_CLIENT_ID` | Erforderliche registrierte Client-ID. |
| `AXIOM_OIDC_CLIENT_SECRET_FILE` | Erforderlicher Pfad zu einer schreibgeschützt gemounteten Secret-Datei; kein Secret im Browser oder in einem Image. |
| `AXIOM_AUTHORIZATION_FILE` | Erforderlicher Pfad zur lokalen JSON-Grant-Policy. |
| `AXIOM_OIDC_CA_FILE` | Optional: PEM-CA-Bundle für den IdP. TLS-Verifikation bleibt immer aktiv. |
| `AXIOM_OIDC_GROUP_CLAIM` | Optional: einfacher oberster Claim-Name, Standard `groups`. |
| `AXIOM_SESSION_TTL_SECONDS` | Absolute Session-Laufzeit; Standard 900, zulässig 60 bis 3600 Sekunden, zusätzlich durch ID-Token-Ablauf begrenzt. |
| `AXIOM_OIDC_ALLOWED_ENDPOINT_ORIGINS` | Optional: zusätzliche explizit erlaubte HTTPS-Origins für Discovery-Endpunkte, kommagetrennt. Ohne Angabe ist ausschließlich der Issuer-Origin erlaubt. |

Beim IdP ist genau `AXIOM_PUBLIC_ORIGIN/api/v1/auth/callback` als Redirect-URI zu
registrieren. Origins müssen kanonisch geschrieben sein: Host in Kleinbuchstaben
beziehungsweise Punycode, ohne den Standardport `:443`; IPv4 nur in gewöhnlicher
Dezimalschreibweise mit vier Teilen. Nichtkanonische Origins
werden beim Start abgewiesen, damit der exakte Logout-Origin dem vom Browser
gesendeten Wert entspricht. Die Issuer-ID selbst wird nicht umgeschrieben.
Das derzeit unterstützte Profil verwendet einen vertraulichen
Client mit `client_secret_basic`, `response_type=code`, Scopes `openid profile`,
PKCE/S256 und RS256-signierte ID-Tokens. Die Discovery muss S256 ausdrücklich in
`code_challenge_methods_supported` nennen; ein fehlendes Feld gilt als nicht
unterstützt. `aud` muss genau die Client-ID oder
die einelementige Liste dieser Client-ID sein; `azp` muss, falls vorhanden,
dieselbe Client-ID enthalten. Anbieter mit anderen Algorithmen, mehreren
Audiences oder einer anderen Client-Authentifizierung benötigen eine explizite
Erweiterung mit eigenen Tests. Es gibt keinen automatischen Downgrade.

Issuer, Signatur, Audience, Subject, Nonce, Ausgabe-/Ablaufzeit und gegebenenfalls
`nbf` und `at_hash` werden geprüft. Claim-Typen werden zusätzlich explizit
validiert. `at_hash` ist im Code-Flow optional; ein vorhandener Wert wird geprüft.
Discovery-Issuer muss exakt passen; Authorization-, Token- und JWKS-Endpunkte
müssen HTTPS und einen konfigurierten Origin verwenden. Redirects, Proxy-Variablen
der Umgebung, komprimierte Antworten, Header-URLs wie `jku`/`x5u` und verteilte
Gruppen-/Userinfo-Nachladepfade werden nicht verwendet. Providerantworten und
JWKS-Mengen sind begrenzt; Discovery und Schlüssel werden kurz zwischengespeichert.

Eine minimale lokale Grant-Policy:

```json
{
  "version": 1,
  "grants": [
    {
      "issuer": "https://idp.example.org/tenant",
      "subject": "stable-idp-subject",
      "role": "reader",
      "repositories": ["joku-dev/ha-CPsWMS"]
    },
    {
      "issuer": "https://idp.example.org/tenant",
      "group": "axiom-readers",
      "role": "reader",
      "repositories": ["joku-dev/ha-CPsWMS"]
    }
  ]
}
```

Jeder Grant benennt genau `subject` oder `group`, den konfigurierten Issuer, die
Rolle `reader` und exakte `owner/name`-Repositories. Wildcards, ein Admin-Bypass,
E-Mail-basierte Freigaben und weitere Rollen sind nicht vorgesehen. Nur Gruppen
aus dem geprüften ID-Token zählen; fehlen Gruppen, entstehen daraus keine
Gruppenfreigaben. Anzeigenamen dienen allein der Anzeige. Policy und Secrets
werden beim Start gelesen; eine Änderung benötigt einen Neustart.

Login-Flows leben höchstens fünf Minuten und sind an einen separaten Browser-Cookie
gebunden. State, Nonce und PKCE-Verifier sind zufällig; der Flow wird vor dem
Code-Tausch atomar verbraucht. Beide `__Host-`-Cookies tragen `Secure`, `HttpOnly`,
`SameSite=Lax`, `Path=/` und kein `Domain`. Ein erfolgreicher Login ersetzt eine
vorhandene lokale Session-ID. Callback-Ziele sind fest; Fehler heißen ausschließlich
`login_failed` oder `login_unavailable`, ohne Providertexte oder Credentials.

Der Pilot benötigt **genau einen Worker/eine Instanz**. Er hält maximal 256
laufende Login-Flows und 2048 Sessions im Arbeitsspeicher; abgelaufene Einträge
werden entfernt und Überlastung erzeugt keine ungeschützte Ersatzantwort.
Ein Neustart meldet alle Benutzer ab. Sessions werden weder verlängert noch mit
Refresh-Tokens erneuert. IdP-Logout, Back-Channel-Logout, unmittelbare Gruppen-
oder Token-Revocation und eine gemeinsame Session-Datenbank gehören nicht zu
diesem Slice. Die maximale lokale Laufzeit begrenzt entsprechend die Gültigkeit
bereits erteilter Rechte. `POST /logout` beendet ausschließlich die lokale Session;
eine bestehende SSO-Sitzung beim IdP kann danach einen erneuten Login ermöglichen.

Für HTTPS benötigt der Dienst den vorgesehenen gleichnamigen Reverse-Proxy-
Origin. Accesslogs für API-/Callback-Requests müssen deaktiviert sein; auch
Proxy-Fehlerlogs dürfen keine Callback-Query mit Code/State enthalten.
Die Anwendung selbst protokolliert keine Codes, Tokens, State oder Secrets.

### Identity-Tests und Test-Provider

`tests/test_identity.py` führt tatsächliche Authorization-Code-/PKCE-Abläufe
gegen `tests/oidc_test_provider.py` durch. Der Test-Provider erzeugt pro Prozess
ein neues RSA-Schlüsselpaar, liefert Discovery/JWKS, bindet einmalige Codes an
Client/Redirect/Verifier und signiert ID-Tokens. Die Tests prüfen unter anderem
falsche Signaturen/Claims, Replay, fremde Browser, Ablauf, serverseitige Filter,
direkte Cross-Repository-Zugriffe, Session-Rotation, Neustart und Logout-CSRF.

Für den separaten HTTPS-Browsertest kann derselbe Provider über seine Factory
laufen; er erwartet `TEST_OIDC_ISSUER`, `TEST_OIDC_CLIENT_ID`,
`TEST_OIDC_CLIENT_SECRET_FILE` und `TEST_OIDC_REDIRECT_URI`. Die Issuer-Adresse
muss HTTPS auf Loopback verwenden. Die Auswahlbuttons `Reader` und `No access`
repräsentieren `test-reader` mit Gruppe `axiom-readers` beziehungsweise
`test-noaccess` ohne Gruppen. **Dieser passwortlose Test-Provider gehört nie in
ein Laufzeitimage oder eine echte IdP-Umgebung.**

Primäre Implementierungsreferenzen:
[Authlib OAuth-Client](https://docs.authlib.org/en/stable/oauth2/client/http/index.html),
[joserfc JWT](https://jose.authlib.org/en/guide/jwt/),
[OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html),
[OAuth Security BCP / RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html).

## Datenmetadaten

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
