# Control Center für AXIOM V2.1

**Beispielaufgabe** Eine Prüferin soll feststellen, warum ein Architekturgate einen Befund meldet und ob sich die Empfehlung auf genau die zur Prüfung vorgelegte Revision bezieht. Sie benötigt Leserechte für dieses Repository, den erwarteten Commit und die Kennung des Prüfauftrags.

## Die richtige Ansicht wählen

| Ich möchte … | Einstieg | Was die Ansicht belegt |
| --- | --- | --- |
| Ein veröffentlichtes Ergebnis nachlesen | [Viewer](governance-viewer-app.md) oder [Control Center mit öffentlicher Projektion](control-center.md) | Stand des veröffentlichten Datenbestands |
| Einen konkreten Lauf, seine Originale oder gespeicherte Bewertungen prüfen | Angemeldeter Arbeitsbereich **Runtime und Aufträge** der [nativen Installation](axiom-v2.1-betrieb.md) | Gespeicherte Daten im berechtigten Repository |
| Einen Übergang von Zustimmung bis Wiederöffnung nachvollziehen | [Lokales synthetisches Beispiel](control-center.md#synthetic-history) | Verhalten des ausgewählten Testfalls |

Eine gemeinsame Anmeldung kann Zugang zu mehreren Ansichten geben. Ihre Berechtigungen bleiben getrennt. Fehlt die Runtime, zuerst Betriebsprofil und Rollenzuordnung prüfen lassen.

### Vom veröffentlichten Ergebnis zum Beleg

Unter **Gespeicherte Ergebnisse** das Repository auswählen. Die Zeitangaben der offiziellen Ergebnisse und der L1-Messung getrennt prüfen. Über **L1-Controls öffnen** ein Control und seinen Beleg auswählen. Lauf, Versuch, Revision und Prüfsumme abgleichen. **Detail schließen** führt zum Control zurück.

## 1 · Vom Auftrag zum Befund

1. **Runtime und Aufträge** öffnen, das Repository auswählen und mit **Zum Auftragsbestand** zu **Letzte Aufträge** springen. Beim gesuchten Auftrag **Verlauf öffnen** wählen und die ID über der Ereignisliste vergleichen. Unter **Auftragsbezüge** die verfügbaren Referenzen prüfen.
2. Nach erfolgreicher Ausführung **Bewertung ansehen** wählen. Die gespeicherte Revision, das verwendete Modell und die Herkunft der Eingaben abgleichen. Ein erfolgreich ausgeführter Auftrag kann fachliche Befunde enthalten.
3. Bei einer Architekturbewertung **Architekturbefunde und Empfehlungen ansehen** öffnen. Gate aufklappen, zugehörige Empfehlung, vorgeschlagene Maßnahme und benötigte Belegarten lesen. **Keine Zuordnung** bedeutet, dass im gespeicherten Ergebnis eine Empfehlung fehlt.
4. Bei einer verknüpften Messbewertung mit **CI-Lauf und Checkout anzeigen** die Lauf- und Quellbezüge prüfen. Bei widersprüchlicher Revision die Klärung mit Repository, Job-ID und Revisionspaar an den Betreiber geben. Keinen neueren Lauf ersatzweise zuordnen.
5. Bei unterstützten Bewertungen **Einzelne Zuordnungen prüfen** öffnen und den gespeicherten Verweisen folgen. Fehlt ein Verweis, die Lücke mit der Auftrags-ID festhalten. **Esc** führt zum aufrufenden Element zurück.

### Auftragsverlauf lesen

Die Ereignisse stehen in Aufzeichnungsfolge. Einen Eintrag aufklappen, um Zeitpunkt in UTC, Akteur und Details einzusehen. **Tabellenansicht** und **Originaldaten (JSON)** zeigen dieselbe Aufzeichnung. Der Auftragsstatus kann sich unabhängig davon ändern. Für einen aktuellen Abruf **Verlauf schließen** und erneut öffnen. Dabei startet kein neuer Auftrag.

Erscheint „Der Verlauf passt nicht zum ausgewählten Auftrag“, die Zuordnung mit dem Betreiber klären. Aus fehlenden Ereignissen lässt sich kein erfolgreicher Abschluss ableiten.

**Ergebnis der Beispielaufgabe.** Die Prüferin hält Gate, Beobachtung, Revision und noch fehlende Belege fest. Die Empfehlung allein weist weder Ausführung noch Behebung nach. Der Modus bleibt report-only.

[Architekturdetails](axiom-v2.1-streaming-measured.md#inspect-architecture-findings-in-the-control-center) · [Messlauf](axiom-v2.1-streaming-measured.md#messlauf-einer-verknupften-bewertung-prufen)

## 2 · Zwei Quellversionen prüfen

Der berechtigte Operator erfasst beide Originale mit Quellenkennung, Dateiname und Version. Die zwei erfolgreichen Importaufträge liefern je eine Originalkennung. Für **Quellversionen vergleichen** die beiden Auftragskennungen verwenden. In **Quellenvergleich prüfen** Reihenfolge und Anforderungsdeltas kontrollieren.

Eine andere berechtigte Person prüft das Paar und begründet die Empfehlung. Wer importiert oder den Vergleich ausgelöst hat, ist für dieses Review ausgeschlossen. **Quellenprüfung ansehen** zeigt Zuordnung, GRQ-Vorschläge und strukturelle DCR-Prüfung oder den Grund für deren Fehlen. Vorschläge benötigen weiterhin eine Quellenentscheidung. [Details zum Review](axiom-v2.1-streaming-measured.md#quellenreview-mit-aktuellem-grq-dcr-kontext-prufen)

## 3 · Belege und Vorschläge wiederfinden

Unter **Prüfergebnisse zu den Originalen** die Bewertung des gewünschten Originals auswählen. Für ältere Vorschlagsbezüge **Weitere Vorschläge laden** verwenden. Bei einer geänderten Trefferlage **Vorschlagssuche aktualisieren** und die Zuordnung vor dem Öffnen erneut prüfen. Erst **Bewertung ansehen** liest den gespeicherten Bericht. Bei einem Scannerbefund den [Originalbeleg](axiom-v2-runtime-platforms.md#scanner-nachweise-uber-originalbelege-prufen) und den dazugehörigen Lauf abgleichen.

## 4 · Maßnahmen und Ausnahmen lesen

Nur im isolierten Browser-Test mit **History** den Arbeitsbereich **Runtime und Aufträge** und **Lifecycle Test** wählen. Unter **Befundverläufe** mit **Verlauf prüfen** genau eine Quittung auswählen. Bei gleicher Befund-ID unterscheiden die Quittungs-ID und der angezeigte UTC-Stichtag die Fälle. Im aufgeklappten Eintrag zeigt **Fachlicher Zeitpunkt**, ab wann das Ereignis gilt. **Erfasst** zeigt, wann es aufgezeichnet wurde.

- Bei Wiederöffnung zuerst den früheren Abschluss und anschließend den neueren Fehlschlag prüfen.
- Bei einer Ausnahme Gültigkeit, Rücknahme und offene Beobachtungen einzeln lesen. Der ursprüngliche Beschluss bleibt sichtbar.
- Fehlt bei einem echten Befund die bestätigte Verbindung zu einer Maßnahme, bleibt der Status offen. Das Beispiel erzeugt keine reale Zustimmung.

## 5 · Paketwechsel für Betreiber

Im [Paketwechsel](axiom-v2.1-controlled-package-updates.md#control-center) Update-ID, Ausgangs- und Zielpaket sowie zurückgehaltene Arbeit abgleichen. `retained_history` bleibt Historie. `held_unknown` erfordert Klärung. Bei `reprepare` ist ein neuer Auftrag mit aktuellen Bindungen nötig. Nur ein berechtigter Operator darf nach eigener Entscheidung die angezeigte Update-ID zur Ausführung bestätigen. Sicherungen, Schlüssel und Schemawechsel bleiben in der [lokalen Betriebsstrecke](axiom-v2.1-betrieb.md#paketwechsel).

## Sitzung beenden

Ein Repositorywechsel verwirft den angezeigten Verlauf, die Belegliste und ungesendete Eingaben. Vor einem Wechsel Kennungen und offene Fragen privat festhalten. Nach einer abgelaufenen Sitzung erneut anmelden und vor jeder Wiederholung den Auftragsverlauf auf bereits eingetretene Wirkungen prüfen. An gemeinsam genutzten Geräten abmelden.
