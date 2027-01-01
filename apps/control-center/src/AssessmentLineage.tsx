import { useEffect, useId, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import { assessmentLineage, forOriginal, lineageRequest, linkStatus, readLineage } from './assessment-lineage.ts';
import type { LineageRequest, RegisteredOriginal } from './assessment-lineage.ts';
import { runtimeApi, RuntimeApiError } from './runtime-api.ts';
import type { RuntimeJob, RuntimeSession } from './runtime-types.ts';
import type { SessionScope } from './session.ts';

type Rows = Awaited<ReturnType<typeof readLineage>>;

export function LineageDetails({ request, scope, original }: {
  request: LineageRequest; scope?: SessionScope; original?: RegisteredOriginal;
}) {
  const [rows, setRows] = useState<Rows | 'failed'>();
  const [selection, setSelection] = useState(0);
  // The parent remounts this view when any displayed binding changes.
  useEffect(() => {
    if (scope && !scope.isCurrent()) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && (!scope || scope.isCurrent());
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(30_000)]);
    runtimeApi.lineageReceipt(request.repository, request.reference, signal)
      .then(response => readLineage(request, response))
      .then(result => { if (current()) setRows(result); })
      .catch(error => {
        if (!current()) return;
        if (error instanceof RuntimeApiError && error.status === 401) scope?.unauthorized();
        setRows('failed');
      });
    return () => controller.abort();
  }, [scope]);

  if (scope && !scope.isCurrent()) return null;
  if (!rows) return <p role="status">Die gespeicherte Zuordnung wird geprüft …</p>;
  if (rows === 'failed') return <InlineNotification kind="warning" hideCloseButton title="Zuordnung nicht verfügbar"
    subtitle="Die Nachweiskette konnte für diesen Auftrag nicht bestätigt werden." />;
  const visible = original ? forOriginal(rows, original) : rows;
  if (!visible.length) return <p role="status">Die gespeicherte Bewertung enthält keine Zuordnung zu diesem Original.</p>;
  const item = visible[selection];
  return <div className="runtime-lineage">
    <label className="runtime-field">{request.domain === 'architecture' ? 'Anforderung' : 'Control'}
      <select value={selection} onChange={event => setSelection(Number(event.target.value))}>
        {visible.map((row, index) => <option key={row.id} value={index}>{row.id} · {row.complete ? 'vollständig' : row.links.length ? 'unvollständig' : 'Zuordnung fehlt'}</option>)}
      </select>
    </label>
    <Trace key={item.id} item={item} input={request.input} />
  </div>;
}

// The receipt has already been checked and narrowed to the current selection.
// Jump within this row only. Never replace the application's repository hash.
function Trace({ item, input }: { item: Rows[number]; input: string }) {
  const id = useId();
  const lastLink = useRef<HTMLAnchorElement | null>(null);
  const firstOrigin = item.links.find(link => link.sources.length);
  const requirement = firstOrigin ?? item.links[0];
  const stops = [
    { key: 'origin', label: 'Quelle', detail: firstOrigin ? 'Fundstelle' : null },
    { key: 'requirement', label: 'Anforderung', detail: item.links.length ? 'Zuordnung' : null },
    { key: 'policy', label: 'Policy', detail: item.policyDecision ? 'Einzelentscheidung' : item.policy || item.rule ? 'Zuordnung' : null },
    { key: 'result', label: 'Ergebnis', detail: item.result },
    { key: 'input', label: 'Nachweis', detail: 'Eingangsbeleg' },
  ];
  return <div className="ax-trace" onKeyDown={event => {
    if (event.key === 'Escape' && lastLink.current) {
      lastLink.current.focus();
      lastLink.current = null;
    }
  }}>
    <nav aria-label="Nachweiskette">
      {stops.map(({ key, label, detail }, index) => {
        const heading = <strong><span aria-hidden="true">0{index + 1}</span> {label}</strong>;
        const target = id + key;
        return detail
          ? <a key={key} href={'#' + target} onClick={event => {
              event.preventDefault();
              const destination = document.getElementById(target);
              if (!destination) return;
              lastLink.current = event.currentTarget;
              const origin = destination.closest('details');
              if (origin) origin.open = true;
              destination.focus();
            }}>{heading}<span>{detail}</span></a>
          : <span key={key} className="ax-trace-gap">{heading}<span>Fehlt</span></span>;
      })}
    </nav>
    {!item.links.length && <p className="inline-note inline-note--warning">Für diesen Eintrag ist keine Zuordnung im Manifest hinterlegt.</p>}
    {item.links.map(link => <div key={link.id} className="ax-trace-link">
      <p id={link === requirement ? id + 'requirement' : undefined} tabIndex={-1}>
        <strong>{link.requirement} · {link.id}</strong> · {linkStatus[link.status]}
      </p>
      <p>Registriertes Artefakt · <code>{link.artifact}</code></p>
      {!link.sources.length && <p>Keine Fundstelle erfasst.</p>}
      {link.sources.map((source, position) => <details key={position}>
        <summary id={link === firstOrigin && position === 0 ? id + 'origin' : undefined}>
          {source.source} · Version {source.version ?? 'nicht erfasst'}
        </summary>
        <p>Fundstelle · {source.locator} · {source.basis}</p>
        <p>SHA-256 · <code>{source.sha256}</code></p>
      </details>)}
    </div>)}
    <p id={id + 'policy'} tabIndex={-1}>Hinterlegte Regel · <code>{item.rule ?? 'Nicht angegeben'}</code>
      {item.policy && <> · {item.policyDecision ? 'Policy laut Einzelentscheidung' : 'Policy-Zuordnung'} <code>{item.policy}</code></>}
    </p>
    <p id={id + 'result'} tabIndex={-1}><strong>{item.id} · {item.result}</strong> · Report-only</p>
    <p id={id + 'input'} tabIndex={-1}>Eingangsbeleg des Auftrags · <code>{input}</code> · Herkunft ungeprüft</p>
    <p className="fine-print">Die gespeicherte Zuordnung belegt weder eine aktuelle Aktivierung noch eine fachliche Freigabe.</p>
  </div>;
}

export function AssessmentLineage({ job, repository, session, scope }: {
  job: RuntimeJob; repository: string; session: RuntimeSession; scope?: SessionScope;
}) {
  const [opened, setOpened] = useState<RuntimeSession | null>(null);
  const summary = assessmentLineage(job, repository);
  if (!summary || !session.repository_roles[repository]?.some(role => ['viewer', 'operator', 'reviewer'].includes(role))) return null;
  const request = lineageRequest(job, repository);
  const visible = opened === session;
  return <section aria-label="Quellenzuordnung">
    <p>{summary}</p>
    {request && <>
      <Button kind="tertiary" size="sm" aria-expanded={visible} onClick={() => setOpened(visible ? null : session)}>
        {visible ? 'Zuordnungen schließen' : 'Einzelne Zuordnungen prüfen'}
      </Button>
      {visible && <LineageDetails key={JSON.stringify([job.id, job.plan_digest, request])} request={request} scope={scope} />}
    </>}
  </section>;
}
