import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import { nativeManualProfile } from './native-manual-result-types.ts';
import type { NativeManualEntry } from './native-manual-result-types.ts';
import { nativeManualDomainProfile } from './native-manual-domain-result-types.ts';
import type { NativeManualDomainEntry } from './native-manual-domain-result-types.ts';
import type { RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type Entry = NativeManualEntry | NativeManualDomainEntry;
type Props = { repository: string; session: RuntimeSession; scope?: SessionScope;
  profile?: typeof nativeManualProfile | typeof nativeManualDomainProfile };
const controlLabels = { pass: 'Bestanden', fail: 'Befund', not_tested: 'Ungeprüft', not_applicable: 'Nicht anwendbar' };
const gateLabels: Record<string, string> = { architecture_readiness: 'Architektur', integration_readiness: 'Integration',
  operation_readiness: 'Betrieb', release_readiness: 'Freigabe' };
const evidenceLabels: Record<string, string> = { threat_model: 'Bedrohungsmodell', interface_contract: 'Schnittstellenvertrag',
  deployment_manifest: 'Bereitstellungsnachweis', model_based_architecture: 'Architekturmodell' };
export function NativeManualResultView(props: Props) {
  return <Panel key={JSON.stringify([props.repository, props.session.subject, props.session.service_identity, props.session.csrf, props.profile || nativeManualProfile])} {...props} />;
}
function Panel({ repository, session, scope, profile = nativeManualProfile }: Props) {
  const [state, setState] = useState<{ rows: Entry[]; next: string | null; loading?: boolean; error?: boolean; pages: number } | null>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), [repository, session.subject, session.service_identity, session.csrf, profile]);
  const available = !!repository && (!scope || scope.isCurrent());
  async function load(cursor: string | null) {
    if (!available) return;
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setState(previous => ({ rows: cursor ? previous?.rows || [] : [], next: cursor, pages: cursor ? previous?.pages || 0 : 0, loading: true }));
    try {
      const value = profile === nativeManualDomainProfile
        ? await runtimeApi.nativeManualDomainResults(repository, cursor, controller.signal)
        : await runtimeApi.nativeManualResults(repository, cursor, controller.signal);
      if (controller.signal.aborted || request.current !== controller || scope && !scope.isCurrent()) return;
      setState(previous => {
        const rows = cursor ? previous?.rows || [] : [], ids = new Set(rows.map(row => row.intake_job_id));
        if (value.entries.some(row => ids.has(row.intake_job_id))) return { rows, next: cursor, pages: previous?.pages || 0, error: true };
        return { rows: [...rows, ...value.entries], next: value.next_cursor, pages: (cursor ? previous?.pages || 0 : 0)+1 };
      });
    } catch (error) {
      if (controller.signal.aborted || request.current !== controller || scope && !scope.isCurrent()) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState(previous => ({ rows: previous?.rows || [], next: cursor, pages: previous?.pages || 0, error: true }));
    }
  }
  return <section aria-label="Aufgenommene manuelle Bewertungen">
    <h3>Aufgenommene manuelle Bewertungen</h3>
    {profile === nativeManualProfile
      ? <p>Hier erscheinen dauerhaft aufgenommene L1-Bewertungen mit ihren ursprünglichen 16 Ergebnissen. Die Bezüge wurden bei der Aufnahme geprüft. Ein Eintrag bestätigt keine aktuelle Herkunft, Vollständigkeit des Verlaufs oder Governance-Freigabe.</p>
      : <p>Hier erscheinen aufgenommene Bewertungen des Arbeitsmodells mit 46 Kontrollen und Architekturberichte mit vier Gates. Anforderungsmarker bleiben ohne Einzelbewertung. Angezeigt werden die ursprünglichen Entscheidungen; eine Aufnahme bestätigt keine aktuelle Herkunft oder Governance-Freigabe.</p>}
    <Button kind="tertiary" size="sm" disabled={!available || state?.loading} onClick={() => void load(null)}>{state ? 'Bewertungen aktualisieren' : 'Aufgenommene Bewertungen laden'}</Button>
    {available && state?.loading && <p role="status">Aufgenommene Bewertungen werden geladen …</p>}
    {available && state?.error && <InlineNotification kind="warning" title="Bewertungen nicht verfügbar" subtitle="Die gespeicherten Ergebnisse konnten nicht vollständig geprüft werden. Bitte aktualisieren." hideCloseButton />}
    {available && state && !state.loading && !state.error && !state.rows.length && <p role="status">Keine aufgenommenen manuellen Bewertungen in dieser Suche.</p>}
    {available && state?.rows.map(row => <article key={row.intake_job_id}>
      <h4>{row.entry_kind === 'conflict' ? 'Abweichung bei erneuter Aufnahme' : 'Manuelle Bewertung aufgenommen'}</h4>
      <p>Ursprünglicher Bericht: <code>{row.source_report_job_id}</code> · {row.recorded_report_at}</p>
      <p>Ursprüngliches Gesamturteil: {row.decision === 'findings' ? 'Befunde' : 'Keine Befunde in deklarierter Eingabe'}</p>
      {row.domain === 'devsecops'
        ? <p>{row.baseline_id ? 'Baseline ' + row.baseline_id : 'Aufgezeichnetes Arbeitsmodell'} · {row.summary.pass} bestanden · {row.summary.fail} Befunde · {row.summary.not_tested} ungeprüft · {row.summary.not_applicable} nicht anwendbar</p>
        : <p>{row.baseline_id ? 'Baseline ' + row.baseline_id : 'Aufgezeichnetes Arbeitsmodell'} · {row.summary.passed} Gates bestanden · {row.summary.with_findings} mit Befunden · {row.summary.finding_count} Befunde</p>}
      {row.entry_kind === 'conflict' && <p>Die abweichende Variante wurde nicht als weiteres Bewertungsergebnis übernommen. Angezeigt wird der bewahrte ursprüngliche Datensatz.</p>}
      <details><summary>{row.domain === 'architecture' ? 'Vier Gates, Anforderungsmarker und Bezüge' : 'Alle ' + row.controls.length + ' Ergebnisse und Bezüge'}</summary>
        {row.domain === 'devsecops' ? <table aria-label="Kontrollergebnisse"><thead><tr><th>Kontrolle</th><th>Ergebnis</th></tr></thead><tbody>{row.controls.map(control => <tr key={control.control_id}><td>{control.control_id}</td><td>{controlLabels[control.status]}</td></tr>)}</tbody></table>
          : <>
            <table aria-label="Architekturgates"><thead><tr><th>Gate</th><th>Ergebnis</th><th>Befunde</th><th>Maßnahmen</th></tr></thead><tbody>{row.gates.map(gate => <tr key={gate.id}><td>{gateLabels[gate.id]}</td><td>{gate.status === 'pass' ? 'Bestanden' : 'Befunde'}</td><td>{gate.finding_count}</td><td>{gate.remediation_ids.join(', ') || '—'}</td></tr>)}</tbody></table>
            <table aria-label="Anforderungsmarker"><thead><tr><th>Anforderung</th><th>Prüfumfang</th></tr></thead><tbody>{row.requirements.map(requirement => <tr key={requirement.requirement_id}><td>{requirement.requirement_id}</td><td>Nicht einzeln bewertet</td></tr>)}</tbody></table>
            {!!row.advice.length && <ul aria-label="Hinweise zur Evidenz">{row.advice.map((advice, index) => <li key={index}>{evidenceLabels[advice.evidence_type]}</li>)}</ul>}
          </>}
        {'policies' in row && !!row.policies.length && <table aria-label="Zusätzliche Regelprüfungen"><thead><tr><th>Regel</th><th>Ergebnis</th><th>Befunde</th></tr></thead><tbody>{row.policies.map(policy => <tr key={policy.id}><td>{policy.id}</td><td>{policy.status === 'pass' ? 'Bestanden' : 'Befund'}</td><td>{policy.deny_count}</td></tr>)}</tbody></table>}
        {'release_gate' in row && row.release_gate && <p>Freigabegate: {row.release_gate.status === 'pass' ? 'Bestanden' : 'Befunde'} · {row.release_gate.finding_count} Befunde</p>}
        {'catalog' in row && <p>Aufgezeichnetes Modell SHA-512 <code>{row.catalog.model_source_digest}</code></p>}
        <p>Aufnahmeauftrag <code>{row.intake_job_id}</code></p><p>Datensatz SHA-512 <code>{row.record_reference.content_digest.value}</code></p>
      </details>
    </article>)}
    {available && state?.next && state.pages < 20 && <Button kind="tertiary" size="sm" disabled={state.loading} onClick={() => void load(state.next)}>Weitere Bewertungen laden</Button>}
    {available && state && state.pages >= 20 && state.next && <p>Die Ansicht ist auf 20 Seiten begrenzt. Aktualisieren beginnt eine neue Suche.</p>}
  </section>;
}
