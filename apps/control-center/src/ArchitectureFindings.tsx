import { useState } from 'react';
import { Button } from '@carbon/react';
import { architectureFindings } from './architecture-findings.ts';
import type { RuntimeJob, RuntimeSession } from './runtime-types.ts';

export function ArchitectureFindings({ job, repository, path, session }: {
  job: RuntimeJob; repository: string; path: string; session: RuntimeSession;
}) {
  if (!session.repository_roles[repository]?.some(role => ['viewer', 'operator', 'reviewer'].includes(role))) return null;
  const view = architectureFindings(job, repository, path);
  if (!view) return null;
  if (view === 'invalid') return <p role="status">Die gespeicherten Architekturbefunde und Empfehlungen lassen sich nicht eindeutig zuordnen.</p>;
  if (!view.rows.length) return <p>Keine Befunde in den vier Architekturgates der deklarierten Eingabe · Report-only</p>;
  return <FindingList key={JSON.stringify([repository, job.id, job.updated_at, job.plan_digest, view.revision])}
    view={view} session={session} />;
}

type View = Exclude<ReturnType<typeof architectureFindings>, null | 'invalid'>;

function FindingList({ view, session }: { view: View; session: RuntimeSession }) {
  const [opened, setOpened] = useState<RuntimeSession | null>(null);
  const visible = opened === session;
  const covered = view.rows.filter(row => row.actions.length).length;
  return <section aria-label="Architekturbefunde und Empfehlungen">
    <Button size="sm" kind="tertiary" aria-expanded={visible} onClick={() => setOpened(visible ? null : session)}>
      {visible ? 'Architekturbefunde schließen' : 'Architekturbefunde und Empfehlungen ansehen'}
    </Button>
    {visible && <div className="runtime-lineage">
      <h4>Empfehlung vorhanden für {covered} von {view.rows.length} Befunden</h4>
      <p>Report-only · Deklarierte Revision <code>{view.revision}</code> · Herkunft ungeprüft</p>
      <p>Die Vorschläge stammen aus der gespeicherten Bewertung. Zuständigkeit, Frist, Zustimmung, Ausführung,
        Ausnahme, Abschluss und Wiederöffnung sind damit nicht belegt.</p>
      {view.rows.map((row, index) => <details key={JSON.stringify([index, row.message, row.gate])}>
        <summary><strong>{row.gate}</strong> · {row.message} · {row.actions.length ? 'Empfehlung ansehen' : 'Keine Zuordnung'}</summary>
        {!row.actions.length && <p>Für diesen Befund ist keine passende Empfehlung gespeichert.</p>}
        {row.actions.map(item => <section key={item.id}>
          <h5>{item.title} · <code>{item.id}</code></h5>
          <p>{item.action}</p>
          <p>Benötigte Belegarten</p>
          <ul>{item.evidence.map(ref => <li key={ref}><code>{ref}</code></li>)}</ul>
        </section>)}
      </details>)}
    </div>}
  </section>;
}
