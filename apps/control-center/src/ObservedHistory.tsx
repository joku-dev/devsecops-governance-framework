import { jobStateLabel, recoveryStateLabel, runtimeJobLabels } from './runtime-types.ts';
import type { RuntimeJob, RuntimeJobKind } from './runtime-types.ts';

type EventRow = {
  sequence: number;
  timestamp: string;
  kind: string;
  actor: string;
  data: Record<string, unknown>;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value);
const isText = (value: unknown): value is string => typeof value === 'string' && !!value.trim();

// The events endpoint is scoped to one job. Its sequence, not a local clock or a
// guessed pipeline, determines the order. The server verifies the event seals.
function hasRows(events: unknown[]): events is EventRow[] {
  return events.every((row, i) => isRecord(row) && row.sequence === i + 1 &&
    isText(row.timestamp) && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)$/.test(row.timestamp) &&
    Number.isFinite(Date.parse(row.timestamp)) && isText(row.actor) && isText(row.kind) && isRecord(row.data));
}

function conflictsWithJob(row: unknown, job: RuntimeJob) {
  if (!isRecord(row)) return false;
  return [row, row.data].some(ref => isRecord(ref) && (
    ('job_id' in ref && ref.job_id !== job.id) ||
    ('repository_id' in ref && ref.repository_id !== job.repository_id) ||
    ('plan_digest' in ref && ref.plan_digest !== job.plan_digest)
  ));
}

const labels = new Map([
  ['submitted', 'Auftrag eingereicht'], ['started', 'Ausführung gestartet'],
  ['approval_required', 'Freigabe angefordert'], ['approved', 'Freigabe erfasst'],
  ['approval_revoked', 'Freigabe widerrufen'], ['lease_recovered', 'Ausführungsfrist abgelaufen'],
  ['recovery_required', 'Wiederaufnahme erforderlich'], ['recovery_resumed', 'Wiederaufnahme erfasst'],
  ['recovery_review_released', 'Prüfung zur Wiederaufnahme erfasst'],
  ['package_update_required', 'Paketwechsel erforderlich'],
  ['assurance_proof_published', 'Prüfbeleg gespeichert'], ['assurance_history_published', 'Eintrag gespeichert'],
]);

function eventLabel(kind: string) {
  switch (kind) {
    case 'succeeded': case 'failed': case 'outcome_unknown': case 'cancelled': case 'cancellation_requested':
      return jobStateLabel(kind);
    default: return labels.get(kind) ?? 'Ereignis ohne Zuordnung';
  }
}

function JobReferences({ job }: { job: RuntimeJob }) {
  // Submission references, never claims about the resulting evidence or its trust.
  const input = job.payload;
  const ci = ['capture_ci_facts', 'inspect_ci', 'catalog_ci', 'collect_ci', 'collect_ci_originals'].includes(job.kind);
  const fields: [string, unknown][] = [['Repository-ID', job.repository_id]];
  if (ci) fields.push(['CI-Lauf', input?.run_id], ['CI-Versuch', input?.attempt], ['Revision', input?.revision]);
  if (job.kind === 'collect_ci' && job.state === 'succeeded' && job.result?.repository_id === job.repository_id) {
    fields.push(['Archivbeleg', job.result.archive_evidence_id]);
  }
  if (job.kind === 'capture_scm_source') fields.push(['Commit', input?.commit]);
  if (job.kind === 'verify_evidence') fields.push(['Scanbeleg', input?.scan_evidence_id],
    ['Prüfgegenstand', input?.subject_evidence_id], ['Revision', input?.revision]);
  if (job.kind === 'assess_evidence' || job.kind === 'evaluate') fields.push(['Eingangsbeleg', input?.evidence_id]);
  if (job.kind === 'assess_measured' || job.kind === 'verify_assurance_proof') {
    fields.push(['CI-Auftrag', input?.run_facts_job_id], ['Quellauftrag', input?.source_job_id]);
  }
  if (job.kind === 'prepare_proposal') fields.push(['Bewertungsauftrag', input?.evaluation_job_id]);
  if (job.kind === 'apply_proposal') fields.push(['Vorschlagsauftrag', input?.proposal_job_id]);
  if (job.kind === 'intake_evidence' && job.state === 'succeeded' && job.result?.repository_id === job.repository_id) {
    fields.push(['Aufgenommener Beleg', job.result.id]);
  }
  return <dl>{fields.map(([name, value]) => <div key={name}>
    <dt>{name}</dt><dd><code>{isText(value) || Number.isSafeInteger(value) ? String(value) : 'Nicht angegeben'}</code></dd>
  </div>)}</dl>;
}

export function ObservedHistory({ job, events }: { job: RuntimeJob; events: Record<string, unknown>[] }) {
  if (Array.isArray(events) && events.some(row => conflictsWithJob(row, job))) {
    return <p className="observed-history">Der Verlauf passt nicht zum ausgewählten Auftrag.</p>;
  }

  const recovery = recoveryStateLabel(job.recovery);
  const kind = Object.hasOwn(runtimeJobLabels, job.kind) ? runtimeJobLabels[job.kind as RuntimeJobKind] : job.kind;
  const state = jobStateLabel(job.state);
  return <div className="observed-history">
    <div className="observed-job">
      <div><strong>{kind}</strong><code>{job.id}</code></div>
      <div><strong>{typeof state === 'string' && state ? state : 'Status unbekannt'}</strong>
        <span>Auftragsstand · {job.updated_at || 'Zeitpunkt unbekannt'}</span></div>
    </div>
    {recovery && <p>{recovery}</p>}
    <details><summary>Auftragsbezüge</summary><JobReferences job={job} /></details>
    {!Array.isArray(events) ? <p>Verlauf nicht verfügbar.</p>
      : !events.length ? <p>Keine Ereignisse beobachtet.</p>
        : !hasRows(events) ? <>
          <p>Die Aufzeichnung ist unvollständig oder widersprüchlich. Keine Zuordnung möglich.</p>
          <pre>{JSON.stringify(events, null, 2)}</pre>
        </> : <>
          <p>Gespeicherte Ereignisse in Aufzeichnungsfolge (UTC). Der Auftragsstand wird getrennt abgerufen.
            Für nicht aufgeführte Schritte liegt hier keine Beobachtung vor.</p>
          <ol aria-label="Gespeicherte Ereignisse">
            {events.map(row => <li key={row.sequence}>
              <details>
                <summary>
                  <span className="observed-index">{row.sequence}</span>
                  <strong>{eventLabel(row.kind)}</strong>
                  <time dateTime={row.timestamp}>{row.timestamp.slice(0, 19).replace('T', ' ')}</time>
                </summary>
                <dl>
                  <div><dt>Quelle</dt><dd>Runtime · <code>{job.id}</code></dd></div>
                  <div><dt>Ereignis</dt><dd><code>{row.kind}</code></dd></div>
                  <div><dt>Aufgezeichnet</dt><dd>{row.timestamp}</dd></div>
                  <div><dt>Akteur</dt><dd>{row.actor}</dd></div>
                </dl>
                {!!Object.keys(row.data).length && <pre>{JSON.stringify(row.data, null, 2)}</pre>}
              </details>
            </li>)}
          </ol>
          <details><summary>Tabellenansicht</summary>
            <div className="observed-table" tabIndex={0} role="region" aria-label="Ereignistabelle">
              <table>
                <caption>Aufzeichnung im geschützten Auftragsverlauf</caption>
                <thead><tr><th scope="col">Nr.</th><th scope="col">Zeitpunkt (UTC)</th><th scope="col">Ereignis</th><th scope="col">Akteur</th></tr></thead>
                <tbody>{events.map(row => <tr key={row.sequence}>
                  <th scope="row">{row.sequence}</th><td>{row.timestamp}</td><td>{eventLabel(row.kind)} · <code>{row.kind}</code></td><td>{row.actor}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>
          <details className="observed-original"><summary>Originaldaten (JSON)</summary><pre>{JSON.stringify(events, null, 2)}</pre></details>
        </>}
  </div>;
}
