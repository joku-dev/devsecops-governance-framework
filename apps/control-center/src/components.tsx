import type { ReactNode } from 'react';
import { Accordion, AccordionItem, Button, InlineNotification, SkeletonText, Tag } from '@carbon/react';
import { dateTime, resultStatus, safeSourceUrl, trustLabel } from './presentation.ts';
import type { StatusPresentation } from './presentation.ts';
import type { OfficialResult, SourceRef, StoredRun } from './types.ts';

export function StatusTag({ status }: { status: StatusPresentation }) {
  const types = { good: 'green', bad: 'red', warn: 'warm-gray', neutral: 'gray', info: 'blue' } as const;
  return <Tag size="sm" type={types[status.tone]} className={`status-tag status-tag--${status.tone}`}>{status.label}</Tag>;
}

export function MetaFields({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <dl className={`meta-fields ${className}`}>{children}</dl>;
}

export function Field({ label, children, mono = false }: { label: string; children: ReactNode; mono?: boolean }) {
  return <div className="meta-field"><dt>{label}</dt><dd className={mono ? 'mono' : undefined}>{children ?? 'Nicht erfasst'}</dd></div>;
}

export function SourceReference({ source, label = 'Gespeicherte Quelldatei öffnen' }: { source: SourceRef; label?: string }) {
  const url = safeSourceUrl(source.url);
  return <div className="source-reference">
    {url ? <a className="source-link" href={url} target="_blank" rel="noopener noreferrer">{label}<span aria-hidden="true"> ↗</span><span className="sr-only"> (neuer Tab)</span></a>
      : <p className="muted">Quellenlink für diesen Checkout nicht verfügbar. Dateipfad und Hash bleiben erhalten.</p>}
    <Accordion align="start" size="sm">
      <AccordionItem title="Pfad, Revision und Prüfsumme">
        <MetaFields>
          <Field label="Quelldatei" mono>{source.path}</Field>
          <Field label="SHA-256" mono>{source.sha256}</Field>
          <Field label="Repository-Revision" mono>{source.revision || 'Nicht verifiziert verfügbar'}</Field>
        </MetaFields>
      </AccordionItem>
    </Accordion>
  </div>;
}

export function LoadingState({ label = 'Gespeicherte Ergebnisse werden geladen …' }: { label?: string }) {
  return <section className="state-panel" aria-busy="true" aria-label={label}>
    <p className="state-label" role="status">{label}</p>
    <SkeletonText heading width="48%" /><SkeletonText paragraph lineCount={4} />
  </section>;
}

export function ErrorState({ error, retry }: { error: Error; retry: () => void }) {
  return <section className="state-panel error-state">
    <InlineNotification kind="error" title="Daten nicht verfügbar" subtitle={error.message} hideCloseButton />
    <Button kind="tertiary" size="sm" onClick={retry}>Erneut laden</Button>
  </section>;
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return <section className="state-panel empty-state"><span className="empty-marker" aria-hidden="true">—</span><h3>{title}</h3><p>{children}</p></section>;
}

export function RunContext({ run, baseline }: { run: StoredRun; baseline: string }) {
  return <MetaFields className="run-context">
    <Field label="Messlauf" mono>{run.id}</Field>
    <Field label="Versuch">{run.attempt}</Field>
    <Field label="Commit" mono>{run.commit}</Field>
    <Field label="Referenzbaseline">{baseline}</Field>
    <Field label="Gespeicherter Messstand">{dateTime(run.updated_at)}</Field>
  </MetaFields>;
}

export function EvaluationCard({ domain, result }: { domain: 'DevSecOps' | 'Architektur'; result: OfficialResult | null }) {
  if (!result) return <article className="evaluation-card">
    <div className="card-heading"><h3>{domain}</h3><StatusTag status={resultStatus(null)} /></div>
    <p className="missing-copy">Für diese Domäne liegt kein offizielles Ergebnis in der Projektion vor.</p>
  </article>;

  return <article className="evaluation-card">
    <div className="card-heading"><div><span className="eyebrow">Offizieller Ergebnisstand</span><h3>{domain}</h3></div><StatusTag status={resultStatus(result.status)} /></div>
    <MetaFields>
      <Field label="Baseline">{result.governance_baseline_ref || result.architecture_baseline_ref || 'Nicht erfasst'}</Field>
      <Field label="Run" mono>{result.pipeline_run_id}</Field>
      {result.pipeline_run_attempt !== undefined && <Field label="Versuch">{result.pipeline_run_attempt}</Field>}
      <Field label="Commit" mono>{result.commit_id}</Field>
      <Field label="Ergebnis vom">{dateTime(result.generated_at)}</Field>
    </MetaFields>
    <div className="assurance-strip">
      <div><span className="detail-label">Evidence Trust</span><strong>{trustLabel(result.trust?.effective_level)}</strong>{result.trust?.effective_level && <code>{result.trust.effective_level}</code>}</div>
      <div><span className="detail-label">Replay</span><StatusTag status={resultStatus(result.trust?.replay)} /></div>
    </div>
    {result.trust?.replay?.toLowerCase() === 'fail' && <div className="inline-note inline-note--warning">Offener Replay-Befund. Das Governance-Ergebnis hebt diese Abweichung nicht auf.</div>}
    {result.trust?.verified_at && <p className="fine-print">Trust-Prüfung gespeichert: {dateTime(result.trust.verified_at)}</p>}
    <SourceReference source={result.source} label={`${domain}-Ergebnis als Quelle öffnen`} />
  </article>;
}
