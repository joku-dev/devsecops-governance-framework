import { MeasuredEvidenceDetails } from './MeasuredEvidenceDetails.tsx';
import { useEffect, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import type { NativeResultCandidate, RuntimeJob, RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

const labels: Record<string, string> = {
  pass: 'Erfüllt', fail: 'Nicht erfüllt', not_tested: 'Nicht geprüft', not_applicable: 'Nicht anwendbar',
  measured: 'Technisch belegt', partial: 'Teilweise belegt', findings: 'Befunde', gap: 'Nachweis fehlt',
  not_evaluated: 'Nicht bewertet', unverified: 'Nicht verifiziert', integrity_verified: 'Integrität verifiziert',
  provenance_verified: 'Herkunft verifiziert', attested: 'Attestiert', not_individually_assessed: 'Nicht einzeln bewertet',
};
const label = (value: string) => labels[value] || value;

export function NativeResultView({ job, session, scope }: {
  job: RuntimeJob; session: RuntimeSession; scope?: SessionScope;
}) {
  const binding = JSON.stringify([session.subject, session.service_identity, job.repository_id, job.id, job.updated_at]);
  const [openedFor, setOpenedFor] = useState<string | null>(null);
  const [state, setState] = useState<{ binding?: string; data?: NativeResultCandidate; error?: string; loading?: boolean }>({});
  const opened = openedFor === binding;
  useEffect(() => {
    if (!opened || (scope && !scope.isCurrent())) return;
    const controller = new AbortController();
    setState({ binding, loading: true });
    runtimeApi.nativeResult(job, controller.signal).then(data => {
      if (!controller.signal.aborted && (!scope || scope.isCurrent())) setState({ binding, data });
    }).catch(error => {
      if (controller.signal.aborted || (scope && !scope.isCurrent())) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState({ binding, error: 'Der gespeicherte Bericht konnte für diese Sitzung nicht als Ergebnisansicht geprüft werden.' });
    });
    return () => controller.abort();
  }, [opened, binding, scope]);
  const ready = opened && state.binding === binding && (!scope || scope.isCurrent());
  const candidate = ready ? state.data : undefined;
  const value = candidate?.recorded_projection;
  return <section aria-label="Gespeicherte Bewertung ansehen">
    <Button kind="tertiary" size="sm" onClick={() => setOpenedFor(opened ? null : binding)}>{opened ? 'Bewertungsansicht schließen' : 'Bewertung ansehen'}</Button>
    {ready && state.loading && <p role="status">Gespeicherter Bericht wird geprüft …</p>}
    {ready && state.error && <InlineNotification kind="warning" title="Bewertung nicht verfügbar" subtitle={state.error} hideCloseButton />}
    {candidate && value && <div>
      <h4>Gespeicherte Bewertung · {value.repository.path}</h4>
      <p>Report-only. Diese Ansicht zeigt einen gespeicherten Bericht; fachliche Freigabe und offizieller Ergebnisstand bleiben eigene Entscheidungen.</p>
      <dl><dt>Fachprofil</dt><dd>{value.source_profile}</dd><dt>Bericht gespeichert</dt><dd>{candidate.report_recorded_at}</dd>
        <dt>Bewertungsauftrag</dt><dd><code>{candidate.parent_job_id}</code></dd>
        <dt>Repository</dt><dd>{value.repository.provider} · {value.repository.instance} · {value.repository.native_id}</dd></dl>
      {value.recorded_context ? <p>Im Bericht gespeicherter CI-Kontext: Lauf {value.recorded_context.id}, Versuch {value.recorded_context.attempt}, Branch {value.recorded_context.branch}, Ereignis {value.recorded_context.event}, Revision <code>{value.recorded_context.commit}</code>. Dies ist keine neue Herkunftsprüfung oder Bestätigung des getesteten Checkouts.</p>
        : <p>Deklarierter Softwarestand: <code>{value.revision}</code>. CI-Lauf, Branch, Ereignis und tatsächlich getesteter Checkout sind hier nicht erfasst. Herkunft: nicht verifiziert.</p>}
      {value.controls && <table><caption>Alle {value.controls.length} Controlentscheidungen</caption><thead><tr><th>Control</th><th>Bewertung</th></tr></thead><tbody>{value.controls.map(row => <tr key={row.control_id}><td>{row.control_id}</td><td>{label(row.status)}</td></tr>)}</tbody></table>}
      {value.gates && <table><caption>Alle vier Architekturgates</caption><thead><tr><th>Gate</th><th>Bewertung</th><th>Befunde</th><th>Maßnahmen</th></tr></thead><tbody>{value.gates.map(row => <tr key={row.id}><td>{row.id}</td><td>{label(row.status)}</td><td>{row.finding_count}</td><td>{row.remediation_ids.join(', ') || 'Keine im Bericht'}</td></tr>)}</tbody></table>}
      {value.advice && value.advice.length > 0 && <ul aria-label="Gespeicherte Architekturhinweise">{value.advice.map((row, index) => <li key={index}>{row.evidence_type} · {row.coarse_type} · {row.severity}</li>)}</ul>}
      {value.requirements && <table><caption>Anforderungsinventar</caption><thead><tr><th>Anforderung</th><th>Bewertungsumfang</th></tr></thead><tbody>{value.requirements.map(row => <tr key={row.requirement_id}><td>{row.requirement_id}</td><td>{label(row.status)}</td></tr>)}</tbody></table>}
      {value.technical && <table><caption>Alle 16 technischen Controlbewertungen</caption><thead><tr><th>Control</th><th>Bewertung</th></tr></thead><tbody>{value.technical.map(row => <tr key={row.control_id}><td>{row.control_id}</td><td>{label(row.assessment)}</td></tr>)}</tbody></table>}
      {value.assurance && <table><caption>Alle 16 gespeicherten Assurancebewertungen</caption><thead><tr><th>Control</th><th>Bewertung</th><th>Abdeckung und Belege</th><th>Vertrauensstand</th><th>Integrität</th><th>Herkunft</th><th>Replay</th><th>Verwahrung</th><th>Attestation</th></tr></thead><tbody>{value.assurance.map(row => <tr key={row.control_id}><td>{row.control_id}</td><td>{label(row.assessment)}</td><td><MeasuredEvidenceDetails control={row} /></td><td>{label(row.recorded_effective_level)}</td><td>{label(row.content_integrity)}</td><td>{label(row.provenance)}</td><td>{label(row.replay)}</td><td>{label(row.custody)}</td><td>{label(row.attestation)}</td></tr>)}</tbody></table>}
      <p>Geprüft sind gespeicherte Parent-/Berichtsbindungen und abgeleitete Berichtsbytes. Große ursprüngliche Nachweise werden durch diese Ansicht nicht erneut gehasht. Vertrauensstand und Aktualität werden nicht erneuert; Replayaufnahme und vollständige Historie sind hier nicht nachgewiesen.</p>
    </div>}
  </section>;
}
