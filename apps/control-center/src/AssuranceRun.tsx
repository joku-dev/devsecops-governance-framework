import { Button, InlineNotification } from '@carbon/react';
import { useEffect, useState } from 'react';
import { readAssuranceRun } from './assurance-run.ts';
import { RuntimeApiError } from './runtime-api.ts';
import type { LinkedAssuranceV2, RuntimeJob } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type Run = Awaited<ReturnType<typeof readAssuranceRun>>;

export function AssuranceRun({ job, repository, linked, scope }: {
  job: RuntimeJob; repository: string; linked: LinkedAssuranceV2; scope?: SessionScope;
}) {
  // Jobs are refreshed every four seconds. Keep only the current immutable
  // selection open, and discard late responses on close or session change.
  const assessment = job.result?.assessment as { measured_result?: { result_digest?: unknown } } | undefined;
  const key = JSON.stringify([repository, job.id, job.plan_digest, job.updated_at, job.result?.verification_content_digest,
    job.kind, assessment?.measured_result?.result_digest, job.result?.assessment_content_digest, job.payload?.baseline_run_facts_job_id,
    job.payload?.run_facts_job_id, job.payload?.source_job_id, linked.roles.map(row => row.proof_ids)]);
  const [opened, setOpened] = useState<{ key: string; scope?: SessionScope }>();
  const [state, setState] = useState<{ key: string; value: Run | 'failed' }>();
  const active = opened?.key === key && opened.scope === scope;
  useEffect(() => {
    if (!active || (scope && !scope.isCurrent())) {
      setOpened(undefined);
      setState(undefined);
      return;
    }
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && (!scope || scope.isCurrent());
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(20_000)]);
    readAssuranceRun(job, repository, linked, signal).then(value => {
      if (current()) setState({ key, value });
    }).catch(error => {
      if (!current()) return;
      if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
      setState({ key, value: 'failed' });
    });
    return () => controller.abort();
  }, [active, key, scope]);

  if (scope && !scope.isCurrent()) return null;
  const data = state?.key === key ? state.value : undefined;
  return <section aria-label="Gespeicherter CI-Lauf">
    <Button kind="tertiary" size="sm" aria-expanded={active} onClick={() => {
      setState(undefined);
      setOpened(active ? undefined : { key, scope });
    }}>{active ? 'Laufdetails schließen' : 'CI-Lauf und Checkout anzeigen'}</Button>
    {active && (!data ? <p role="status">Die Auftragsbezüge werden geprüft …</p>
      : data === 'failed' ? <InlineNotification kind="warning" title="Laufdetails nicht verfügbar"
          subtitle="Die gespeicherten Bezüge konnten für diese Bewertung nicht bestätigt werden." hideCloseButton />
      : <div className="ax-run">
        <p>CI-Lauf <strong>{data.run}</strong> · Versuch {data.attempt}</p>
        {'producer' in data && typeof data.producer === 'string' && <>
          <p>Produzierendes Repository <strong>{data.producer}</strong> · GitHub Actions</p>
          <p>Workflow laut Messprofil <code>.github/workflows/l1-measured-evidence.yml</code></p>
          <p>Angezeigt wird der Messlauf. Das Profil allein bestätigt keine Signatur.</p>
        </>}
        <p>Auftrag <code>{job.id}</code></p>
        <dl>
          <dt>CI-Quellrevision</dt><dd><code>{data.source}</code></dd>
          <dt>{'producer' in data ? 'SCM-Revision der Traceability-Datei' : 'Angegebener Checkout der Bewertung'}</dt><dd><code>{data.checkout}</code></dd></dl>
        <p className="fine-print">Der SCM-Bezug allein bestätigt keine Ausführung. Die gespeicherten Prüfungen und der Vertrauensstatus bleiben unverändert.</p>
      </div>)}
  </section>;
}
