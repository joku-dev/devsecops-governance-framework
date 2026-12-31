import { useEffect, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import { LineageDetails } from './AssessmentLineage.tsx';
import { lineageRequest, registeredOriginal } from './assessment-lineage.ts';
import type { RegisteredOriginal } from './assessment-lineage.ts';
import type { SourceCase } from './source-case-types.ts';
import type { RuntimeJob, RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

const labels: Record<string, string> = {
  before: 'Vorher', after: 'Nachher', matched: 'Exakte registrierte Bytes', unknown: 'Nicht registriert',
  ambiguous: 'Mehrdeutige Registrierung', version_mismatch: 'Versionsangabe widerspricht Register',
  unspecified: 'Version nicht angegeben', unmatched: 'Kein Versionsabgleich', equal: 'Version stimmt überein', different: 'Version weicht ab',
  pass: 'Erfüllt', fail: 'Nicht erfüllt', not_in_scope: 'Außerhalb des strukturierten Prüfumfangs',
  partial: 'Teilweise geprüft', new: 'Neu vorgeschlagen', duplicate: 'Mögliches Duplikat', change: 'Mögliche Änderung',
};
const label = (v: string) => labels[v] || v;

function SourceResults({ original, side, jobs, repository, scope }: {
  original: RegisteredOriginal; side: string; jobs: RuntimeJob[]; repository: string; scope?: SessionScope;
}) {
  const [selection, setSelection] = useState('');
  const seen = new Set<string>();
  const repeated = new Set<string>();
  for (const job of jobs) {
    if (seen.has(job.id)) repeated.add(job.id);
    seen.add(job.id);
  }
  const choices = jobs.flatMap(job => {
    if (repeated.has(job.id) || !/^job_[a-f0-9]{32}$/.test(job.id)) return [];
    const request = lineageRequest(job, repository);
    if (!request) return [];
    const key = JSON.stringify([job.id, job.updated_at, job.plan_digest, request]);
    return [{ job, request, key }];
  });
  const selected = choices.find(choice => choice.key === selection);
  // A later poll must not silently reopen a vanished or replaced assessment.
  const available = !!selected;
  useEffect(() => {
    if (selection && !available) setSelection('');
  }, [selection, available]);
  if (!choices.length) return <p>{side} · Unter den geladenen Aufträgen ist keine Bewertung mit prüfbarer Quellenzuordnung verfügbar.</p>;
  return <section className="source-results" aria-label={'Prüfergebnisse · ' + side}>
    <label className="runtime-field">Gespeicherte Bewertung · {side} · {original.registered_source_id} · {original.version}
      <select value={selected?.job.id ?? ''} onChange={event => {
        setSelection(choices.find(choice => choice.job.id === event.target.value)?.key ?? '');
      }}>
        <option value="">Bewertung auswählen</option>
        {choices.map(({ job, request }) => <option key={job.id} value={job.id}>
          {request.domain === 'architecture' ? 'Architektur' : 'DevSecOps'} · {job.updated_at} · {job.id}
        </option>)}
      </select>
    </label>
    {selected && <LineageDetails key={selected.key} request={selected.request} original={original} scope={scope} />}
  </section>;
}

export function SourceCaseView({ job, jobs = [], session, scope }: {
  job: RuntimeJob; jobs?: RuntimeJob[]; session: RuntimeSession; scope?: SessionScope;
}) {
  const binding = JSON.stringify([session.subject, session.service_identity, job.repository_id, job.id, job.updated_at, job.result]);
  const [openedFor, setOpenedFor] = useState<{ binding: string; session: RuntimeSession } | null>(null);
  const [state, setState] = useState<{ openedFor?: typeof openedFor; data?: SourceCase; loading?: boolean; error?: string }>({});
  const authorized = session.repository_roles[job.repository_id]?.some(role => ['viewer', 'operator', 'reviewer'].includes(role));
  const opened = authorized && openedFor?.binding === binding && openedFor.session === session;
  useEffect(() => {
    if (!opened || scope && !scope.isCurrent()) return;
    const controller = new AbortController(); setState({ openedFor, loading: true });
    runtimeApi.sourceCase(job, controller.signal).then(data => {
      if (!controller.signal.aborted && (!scope || scope.isCurrent())) setState({ openedFor, data });
    }).catch(error => {
      if (controller.signal.aborted || scope && !scope.isCurrent()) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState({ openedFor, error: 'Die aktuelle Quellenprüfung ist für diesen Review nicht verfügbar.' });
    });
    return () => controller.abort();
  }, [opened, openedFor, scope]);
  if (!authorized) return null;
  const ready = opened && state.openedFor === openedFor && (!scope || scope.isCurrent());
  const value = ready ? state.data : undefined;
  return <section aria-label="Aktuelle Quellenprüfung">
    <Button kind="tertiary" size="sm" onClick={() => setOpenedFor(opened ? null : { binding, session })}>{opened ? 'Quellenprüfung schließen' : 'Quellenprüfung ansehen'}</Button>
    {ready && state.loading && <p role="status">Aktueller Governance-Kontext wird geprüft …</p>}
    {ready && state.error && <InlineNotification kind="warning" title="Quellenprüfung nicht verfügbar" subtitle={state.error} hideCloseButton />}
    {value && <div>
      <h4>Entscheidungshilfe zum dokumentierten Quellenreview</h4>
      <p>Aktuelle, vorübergehende Analyse vom {value.generated_at}. Bei erneutem Abruf wird das aktuelle Modell geprüft. Die gespeicherten Originale und die Reviewempfehlung bleiben gesonderte Nachweise.</p>
      <p>Empfehlung: {value.recorded_review.decision}. Quellenfreigabe und semantische Prüfung stehen aus. Es wurden kein formaler Quellenfall angelegt und keine Anforderungen aktiviert.</p>
      <table><caption>Registrierung beider Originalversionen</caption><thead><tr><th>Version</th><th>Deklarierte Quelle</th><th>Registerabgleich</th><th>Formaler GRQ-Import</th></tr></thead><tbody>
        {value.registrations.map(row => <tr key={row.side}><td>{label(row.side)} · {row.version ?? 'Nicht angegeben'}</td><td>{row.source_id}</td>
          <td>{label(row.state)} · {label(row.version_state)}{row.matches.length > 0 && <ul>{row.matches.map((match, index) => <li key={index}>{match.registered_source_id} · {match.version} · {match.status}</li>)}</ul>}</td>
          <td>{row.formal_grq_import_eligible ? 'Registrierungsbedingung erfüllt; menschliche Entscheidungen bleiben offen' : 'Registrierungsbedingung nicht erfüllt'}</td></tr>)}
      </tbody></table>
      <h5>Prüfergebnisse zu den Originalen</h5>
      <p>Der Abgleich verwendet Quellenkennung, Version und SHA-256. Die Bewertung kann älter als der Review sein. Der Review hat keine Regel aktiviert.</p>
      {value.registrations.map(row => {
        const original = registeredOriginal(row);
        return original
          ? <SourceResults key={row.side} side={label(row.side)} original={original} jobs={jobs} repository={value.graph.repository_id} scope={scope} />
          : <p key={row.side}>{label(row.side)} · Für dieses Original fehlt eine eindeutige, bestätigte Registrierung mit gleicher Kennung und Version.</p>;
      })}
      <table><caption>Alle {value.grq.rows.length} GRQ-Vorschläge aus den Quellendeltas · heuristische Hinweise</caption>
        <thead><tr><th>Original</th><th>Anforderung</th><th>Aussage</th><th>Vorschlag</th><th>Katalogbezüge</th></tr></thead><tbody>
          {value.grq.rows.map((row, index) => <tr key={index}><td>{label(row.side)} · {row.delta_status}</td><td>{row.source_requirement_id}</td><td>{row.statement}</td>
            <td>{label(row.analysis.suggested_classification)} · {Math.round(row.analysis.confidence * 100)} % · {row.analysis.method}</td>
            <td>{row.analysis.candidate_matches.map(match => `${match.requirement_id} (${Math.round(match.similarity * 100)} %)`).join(', ') || 'Keine passenden aktiven Katalogeinträge'}</td></tr>)}
        </tbody></table>
      {value.dcr.report ? <div><h5>Strukturelle Dokumentenprüfung · {label(value.dcr.report.overall_status)}</h5>
        <p>Semantische Prüfung: nicht durchgeführt. Umfang: {value.dcr.selected_ids.join(', ')}.</p>
        <table><caption>Alle zehn tatsächlich ausgeführten DCR-Regeln</caption><thead><tr><th>Regel</th><th>Status</th><th>Hinweise</th></tr></thead><tbody>
          {value.dcr.report.rules.map(rule => <tr key={rule.rule_id}><td>{rule.rule_id}</td><td>{label(rule.status)}</td><td>{rule.details.join('; ')}</td></tr>)}
        </tbody></table></div> : <p>Strukturelle Dokumentenprüfung nicht ausgeführt: {value.dcr.reason}.</p>}
      <p>Git-Prüfstand des aktuellen Governance-Modells: {value.current_context.git.reviewed_commit || 'Kein sauberer Git-Prüfstand verfügbar'}. Eine Paketrevision ersetzt diesen Nachweis nicht.</p>
      <details><summary>Prüfbindungen und Grenzen</summary>
        <p>Vorher-/Nachher-Beobachtung des Modells; kein atomarer Snapshot. Die Originalextraktion wird mit dem aktuellen Adapter erneut geprüft. Paket- und Git-Identität bleiben getrennt.</p>
        <dl><dt>Review</dt><dd><code>{value.graph.review_job_id}</code></dd><dt>Katalog SHA-256</dt><dd><code>{value.current_context.catalog_sha256}</code></dd>
          <dt>Register SHA-256</dt><dd><code>{value.current_context.register_sha256}</code></dd><dt>Prüfcode</dt><dd><code>{value.current_context.helper_digest}</code></dd></dl>
      </details>
    </div>}
  </section>;
}
