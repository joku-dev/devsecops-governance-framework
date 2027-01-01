import { useEffect, useRef, useState } from 'react';
import { Accordion, AccordionItem, Button, InlineNotification } from '@carbon/react';
import { api, ApiError } from './api.ts';
import { EmptyState, ErrorState, Field, LoadingState, MetaFields, RunContext, SourceReference, StatusTag } from './components.tsx';
import { measuredStatus, resultStatus, trustLabel } from './presentation.ts';
import type { ControlResponse, EvidenceSource, MeasuredSummary, StoredAssuranceControl } from './types.ts';
import type { SessionScope } from './session.ts';

function EvidenceMetadata({ source }: { source: EvidenceSource }) {
  return <div className="evidence-metadata">
    <MetaFields>
      <Field label="Nachweisreferenz" mono>{source.ref}</Field>
      <Field label="Artefakt-ID" mono>{source.artifact_id}</Field>
      <Field label="Größe">{source.bytes.toLocaleString('de-DE')} Bytes</Field>
      <Field label="Gespeicherte Verifikation" mono>{source.verification}</Field>
      <Field label="SHA-256" mono>{source.sha256}</Field>
    </MetaFields>
  </div>;
}

function Assurance({ data }: { data: StoredAssuranceControl | null }) {
  if (!data) return <div className="inline-note inline-note--warning">Keine passend zugeordnete Assurance für diese Kontrolle erfasst. Trust und Freshness werden nicht aus einem anderen Ergebnis übernommen.</div>;
  return <section className="control-assurance" aria-label="Assurance dieser Kontrolle">
    <div className="section-heading"><h4>Nachweisqualität</h4><span className="muted">Gespeicherte Prüfung</span></div>
    <div className="assurance-primary"><div><span className="detail-label">Evidence Trust</span><strong>{trustLabel(data.effective_level)}</strong><code>{data.effective_level || 'Nicht erfasst'}</code></div><div><span className="detail-label">Replay</span><StatusTag status={resultStatus(data.replay)} /></div><div><span className="detail-label">Freshness</span><StatusTag status={resultStatus(data.freshness?.result)} /></div></div>
    <MetaFields className="ax-proof-dimensions">
      <Field label="Provenienz">{data.provenance || 'Nicht erfasst'}</Field>
      <Field label="Attestierung">{data.attestation || 'Nicht erfasst'}</Field>
    </MetaFields>
    <Accordion align="start" size="sm"><AccordionItem title="Einzelprüfungen und Prüfgrenzen">
      <MetaFields>
        <Field label="Abdeckung">{data.coverage || 'Nicht erfasst'}</Field>
        <Field label="Integrität">{data.content_integrity || 'Nicht erfasst'}</Field>
        <Field label="Freshness-Regel" mono>{data.freshness?.policy_id || 'Nicht erfasst'}</Field>
        <Field label="Custody">{data.custody || 'Nicht erfasst'}</Field>
        <Field label="Entscheidungskontext">{data.decision_context || 'Nicht erfasst'}</Field>
        <Field label="Subjektbindung">{data.subject_binding || 'Nicht erfasst'}</Field>
      </MetaFields>
    </AccordionItem></Accordion>
  </section>;
}

function sameMeasurement(actual: MeasuredSummary, expected: MeasuredSummary) {
  return actual.run.id === expected.run.id && actual.run.attempt === expected.run.attempt
    && actual.run.commit === expected.run.commit && actual.source.sha256 === expected.source.sha256
    && actual.reference_baseline === expected.reference_baseline;
}

export function ControlView({ repositoryId, controlId, expected, refresh, onClose, onRetry, scope }: {
  repositoryId: string; controlId: string; expected: MeasuredSummary; refresh: number; onClose: () => void; onRetry: () => void; scope: SessionScope;
}) {
  const [state, setState] = useState<{ data?: ControlResponse; error?: Error }>({});
  const heading = useRef<HTMLHeadingElement>(null);
  const [evidenceIndex, setEvidenceIndex] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setState({}); setEvidenceIndex(null);
    api.control(repositoryId, controlId, controller.signal).then(data => {
      if (controller.signal.aborted || !scope.isCurrent()) return;
      if (!sameMeasurement(data.assessment, expected)) {
        throw new ApiError('Der Messstand hat sich gegenüber der Control-Liste geändert. Bitte den Repository-Stand neu laden.');
      }
      setState({ data });
    }).catch(error => {
      if (controller.signal.aborted || !scope.isCurrent()) return;
      if (error instanceof ApiError && error.status === 401) { scope.unauthorized(); return; }
      setState({ error: error instanceof Error ? error : new Error('Nachweisdetails konnten nicht geladen werden.') });
    });
    return () => controller.abort();
  }, [repositoryId, controlId, expected.run.id, expected.run.attempt, expected.run.commit, expected.source.sha256, expected.reference_baseline, refresh, scope]);

  useEffect(() => {
    if (state.data && heading.current) {
      heading.current.focus({ preventScroll: true });
      heading.current.scrollIntoView({ block: 'start' });
    }
  }, [state.data]);

  if (!scope.isCurrent()) return null;
  if (state.error) return <ErrorState error={state.error} retry={onRetry} />;
  // Hide a prior selection in the render before its fetch effect is cleaned up.
  if (!state.data || state.data.repository_id !== repositoryId || state.data.control.control_id !== controlId
    || !sameMeasurement(state.data.assessment, expected)) {
    return <LoadingState label="Control und gebundene Nachweise werden geladen …" />;
  }
  const { control, assessment, assurance, assurance_source, evidence_sources } = state.data;
  const availableRefs = new Set(evidence_sources.map(source => source.ref));
  const missingRefs = control.evidence_refs.filter(ref => !availableRefs.has(ref));
  const selectedEvidence = evidenceIndex === null ? null : evidence_sources[evidenceIndex];

  return <section className="control-detail" aria-labelledby="control-detail-title">
    <header className="control-detail-header"><div><span className="eyebrow mono">{control.control_id}</span><h3 id="control-detail-title" ref={heading} tabIndex={-1}>{control.title}</h3></div><Button kind="ghost" size="sm" onClick={onClose}>Detail schließen</Button></header>
    <div className="control-detail-body">
      <div className="detail-status"><StatusTag status={measuredStatus(control.assessment)} /><span>Messung · {assessment.enforcement}</span></div>
      <div className="ax-run">
        <p>Messung für <strong>{repositoryId}</strong></p>
        <RunContext run={assessment.run} baseline={assessment.reference_baseline} />
      </div>
      <div className="control-findings"><section><h4>Beobachtung</h4><p>{control.observation || 'Keine Beobachtung erfasst.'}</p></section><section><h4>Offen / Geltungsbereich</h4><p>{control.remaining || 'Keine ergänzende Angabe erfasst.'}</p></section></div>
      <p className="fine-print"><strong>Prüfmittel:</strong> {control.tools.length ? control.tools.join(' · ') : 'Nicht erfasst'}</p>
      <Assurance data={assurance} />
      <section className="bound-evidence" aria-labelledby="bound-evidence-title">
        <div className="section-heading"><h4 id="bound-evidence-title">Gebundene Nachweise</h4><span className="muted">{evidence_sources.length} Referenzen</span></div>
        {!!missingRefs.length && <div className="inline-note inline-note--warning">
          <strong>Nachweisbestand unvollständig</strong>
          <p>Für folgende Referenzen fehlen die Metadaten in diesem Messlauf.</p>
          <ul>{missingRefs.map((ref, index) => <li key={index}><code>{ref}</code></li>)}</ul>
        </div>}
        {evidence_sources.length ? <div className="evidence-grid"><ul className="evidence-list">{evidence_sources.map((source, index) => <li key={source.ref}><button type="button" className="evidence-button" aria-pressed={index === evidenceIndex} onClick={() => setEvidenceIndex(index)}><span className="mono">{source.ref}</span><span>{source.bytes.toLocaleString('de-DE')} Bytes <span aria-hidden="true">→</span></span></button></li>)}</ul>{selectedEvidence ? <EvidenceMetadata source={selectedEvidence} /> : <div className="evidence-prompt">Nachweis auswählen, um Artefakt-ID, Verifikation und gespeicherte Prüfsumme zu sehen.</div>}</div> : <EmptyState title={missingRefs.length ? 'Keine Nachweisdetails verfügbar' : 'Keine Nachweisreferenzen erfasst'}>Eine fehlende Referenz wird nicht als bestätigter Nachweis behandelt.</EmptyState>}
        <p className="fine-print">Gespeicherte Metadaten des Messlaufs. Originale CI-Artefakte können ablaufen oder eine Anmeldung erfordern; sie werden hier nicht erneut abgerufen.</p>
      </section>
      {!missingRefs.length && control.evidence_refs.length !== evidence_sources.length && <InlineNotification kind="warning" title="Nachweisbestand unvollständig" subtitle="Die Anzahl der gelieferten Metadaten weicht von den Referenzen ab." hideCloseButton />}
      <Accordion align="start" size="sm"><AccordionItem title="Bewertungsquelle und Nachweisbindung">
        <MetaFields><Field label="Bewertungsprofil" mono>{assessment.profile}</Field><Field label="Evidence Binding · SHA-256" mono>{assessment.evidence_binding}</Field></MetaFields>
        <SourceReference source={assessment.source} label="Messbewertung als Quelle öffnen" />
        {assurance_source && <SourceReference source={assurance_source} label="Assurance-Snapshot als Quelle öffnen" />}
      </AccordionItem></Accordion>
    </div>
  </section>;
}
