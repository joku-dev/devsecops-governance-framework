import { useEffect, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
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

export function SourceCaseView({ job, session, scope }: { job: RuntimeJob; session: RuntimeSession; scope?: SessionScope }) {
  const binding = JSON.stringify([session.subject, session.service_identity, job.repository_id, job.id, job.updated_at, job.result]);
  const [openedFor, setOpenedFor] = useState<string | null>(null);
  const [state, setState] = useState<{ binding?: string; data?: SourceCase; loading?: boolean; error?: string }>({});
  const opened = openedFor === binding;
  useEffect(() => {
    if (!opened || scope && !scope.isCurrent()) return;
    const controller = new AbortController(); setState({ binding, loading: true });
    runtimeApi.sourceCase(job, controller.signal).then(data => {
      if (!controller.signal.aborted && (!scope || scope.isCurrent())) setState({ binding, data });
    }).catch(error => {
      if (controller.signal.aborted || scope && !scope.isCurrent()) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState({ binding, error: 'Die aktuelle Quellenprüfung ist für diesen Review nicht verfügbar.' });
    });
    return () => controller.abort();
  }, [opened, binding, scope]);
  const ready = opened && state.binding === binding && (!scope || scope.isCurrent());
  const value = ready ? state.data : undefined;
  return <section aria-label="Aktuelle Quellenprüfung">
    <Button kind="tertiary" size="sm" onClick={() => setOpenedFor(opened ? null : binding)}>{opened ? 'Quellenprüfung schließen' : 'Quellenprüfung ansehen'}</Button>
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
