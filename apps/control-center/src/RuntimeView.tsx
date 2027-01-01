import { ObservedHistory } from './ObservedHistory.tsx';
import { LifecycleView } from './LifecycleView.tsx';
import { AssuranceRun } from './AssuranceRun.tsx';
import { MeasuredCaseView } from './MeasuredCaseView.tsx';
import { PackageUpdateView } from './PackageUpdateView.tsx';
import { NativeManualResultView } from './NativeManualResultView.tsx';
import { nativeManualProfile } from './native-manual-result-types.ts';
import { nativeManualDomainProfile } from './native-manual-domain-result-types.ts';
import { nativeManualMeasuredProfile } from './native-manual-measured-result-types.ts';
import { NativeManualMeasuredResultView } from './NativeManualMeasuredResultView.tsx';
import { ProposalReferencesView } from './ProposalReferencesView.tsx';
import { GitHubReviews } from './GitHubReviews.tsx';
import { SourceCaseView } from './SourceCaseView.tsx';
import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import type { SessionScope } from './session.ts';
import { fileBase64, RuntimeApiError, runtimeApi } from './runtime-api.ts';
import { canReviewRecoveredJob, hasNativeReport, nativeReportProfile, domainReportProfile, jobStateLabel, recoveryStateLabel, repositoryIdentity, runtimeJobLabels } from './runtime-types.ts';
import type { ProposalReview, RuntimeJob, RuntimeJobKind, RuntimeRepository, RuntimeSession, RuntimeReportArtifact } from './runtime-types.ts';
import { validateHistoryCaptureResult, validateLinkedAssurance, joinedStandaloneProfile, joinedMeasuredProfile, joinedConsolidatedProfile, joinedReportProfile, joinedManualProfile } from './runtime-types.ts';
import type { AssuranceContracts, AssuranceReferenceKind, AssuranceReference, AssuranceReferencePage, AssuranceMemberPage, LinkedAssurance, NativeManualJoinedHistory } from './runtime-types.ts';
import { NativeResultView } from './NativeResultView.tsx';
import { ArchitectureFindings } from './ArchitectureFindings.tsx';
import { AssessmentLineage } from './AssessmentLineage.tsx';
import './runtime.scss';

function message(error: unknown): string {
  if (error instanceof RuntimeApiError) {
    if (error.status === 401) return 'Die Anmeldung ist erforderlich oder abgelaufen.';
    if (error.status === 403) return 'Für diesen Vorgang fehlt die Berechtigung oder die Sitzung muss erneuert werden.';
    if (error.status === 404 || error.status === 503) return 'Die Runtime oder der angeforderte Dienst ist hier nicht verfügbar.';
    return `Der Auftrag wurde nicht bestätigt (${error.code}).`;
  }
  return error instanceof Error ? error.message : 'Der Vorgang konnte nicht abgeschlossen werden.';
}

function ProposalPlanReview({ job, session, canReview, busy, onApprove }: {
  job: RuntimeJob; session: RuntimeSession; canReview: boolean; busy: boolean;
  onApprove: (digest: string) => void;
}) {
  const [opened, setOpened] = useState(false);
  const [state, setState] = useState<{ data?: ProposalReview; error?: string; loading?: boolean }>({});
  useEffect(() => {
    setState({});
    if (!opened) return;
    const controller = new AbortController();
    setState({ loading: true });
    runtimeApi.proposalReview(job, controller.signal).then(data => {
      if (!controller.signal.aborted) setState({ data });
    }).catch(error => { if (!controller.signal.aborted) setState({ error: message(error) }); });
    return () => controller.abort();
  }, [opened, job.id, job.repository_id, job.plan_digest, job.state, job.recovery?.state, job.recovery?.reason, job.recovery?.checkpoint_id, session.subject, session.service_identity]);
  const review = state.data;
  const ready = opened && !state.loading && !state.error && review?.job_id === job.id
    && review.repository_id === job.repository_id && review.approval_plan_digest === job.plan_digest;
  return <section aria-label="Konkreten Änderungsplan prüfen">
    <div className="runtime-actions"><Button kind="tertiary" size="sm" disabled={busy} onClick={() => setOpened(value => !value)}>{opened ? 'Plan schließen' : 'Änderungsplan prüfen'}</Button>
      {canReview && job.state === 'awaiting_approval' && <Button kind="primary" size="sm"
        disabled={busy || !ready || !review?.approval_allowed}
        onClick={() => { if (ready && review?.approval_allowed) onApprove(review.approval_plan_digest); }}>Geprüften Plan freigeben</Button>}</div>
    {!opened && canReview && job.state === 'awaiting_approval' && <p>Vor der Freigabe den gespeicherten Änderungsplan mit seinen Dateiinhalten öffnen.</p>}
    {state.loading && <p role="status">Gespeicherter Änderungsplan wird geprüft …</p>}
    {state.error && <InlineNotification kind="warning" title="Änderungsplan nicht verfügbar" subtitle={state.error} hideCloseButton />}
    {ready && review && <div>
      <h4>{review.title}</h4><p>{review.description}</p>
      <dl><dt>Basisrevision</dt><dd><code>{review.base_revision}</code></dd>
        <dt>Quellbranch</dt><dd><code>{review.source_branch}</code></dd>
        <dt>Quellrevision</dt><dd>{review.source_revision || 'Wird bei der Ausführung erstellt'}</dd>
        <dt>Zielbranch</dt><dd><code>{review.target_branch}</code></dd>
        <dt>Zielrevision bei Vorbereitung</dt><dd><code>{review.target_revision}</code></dd>
        <dt>Gebundener Freigabeplan</dt><dd><code>{review.approval_plan_digest}</code></dd>
        <dt>Änderungsinhalt</dt><dd><code>{review.provider_plan_digest}</code></dd></dl>
      <p>Gespeicherter Vorbereitungsstand. Diese Ansicht fragt den Git-Anbieter nicht erneut ab. Vor einer Ausführung wird der Zielstand erneut geprüft.</p>
      {review.files.map(file => <article key={file.path} aria-label={`Geplante Datei ${file.path}`}>
        <h4>Neue Datei: <code>{file.path}</code></h4>
        <p>{file.size_bytes} Bytes · SHA-512 <code>{file.sha512}</code></p>
        <h5>Geplante Änderung</h5><pre dir="ltr" aria-label={`Änderung für ${file.path}`}><code>{file.diff || '(Leere neue Datei)'}</code></pre>
        <details><summary>Vollständigen UTF-8-Dateiinhalt öffnen</summary><pre dir="ltr"><code>{file.content_utf8}</code></pre></details>
      </article>)}
      {canReview && job.state === 'awaiting_approval' && !review.approval_allowed && <p>Für diese Identität ist die Freigabe dieses Auftrags nicht erlaubt. Antrag und Freigabe benötigen getrennte berechtigte Identitäten.</p>}
    </div>}
  </section>;
}

export function SourceComparisonReview({ job, canReview, busy, onSubmit }: {
  job: RuntimeJob; canReview: boolean; busy: boolean;
  onSubmit: (payload: Record<string, unknown>, key: string) => Promise<void>;
}) {
  const [opened, setOpened] = useState(false);
  const [decision, setDecision] = useState('request_changes');
  const [rationale, setRationale] = useState('');
  const request = useRef({ signature: '', key: '' });
  const comparison = job.result?.comparison as Record<string, unknown> | undefined;
  const comparisonDigest = comparison?.comparison_digest;
  const deltas = Array.isArray(comparison?.deltas) ? comparison.deltas as Record<string, unknown>[] : [];
  const before = (comparison?.before as { source_sha256?: string } | undefined)?.source_sha256;
  const after = (comparison?.after as { source_sha256?: string } | undefined)?.source_sha256;
  const empty = deltas.length === 0;
  const different = before !== undefined && after !== undefined && before !== after;
  const incomplete = (comparison?.review_brief as { complete_extraction?: boolean } | undefined)?.complete_extraction === false;
  const approvalUnavailable = incomplete || (empty && different);
  const blockedDecision = approvalUnavailable && decision === 'recommend_approval';
  const sourceLabel = (binding: unknown) => {
    const source = (binding as { source?: { source_id?: string; version?: string } })?.source;
    return source ? `${source.source_id} · Version ${source.version || '(ohne Versionsangabe)'}` : '(nicht verfügbar)';
  };
  return <section aria-label="Quellenvergleich prüfen">
    <Button kind="tertiary" size="sm" disabled={busy} onClick={() => setOpened(value => !value)}>{opened ? 'Quellenvergleich schließen' : 'Quellenvergleich prüfen'}</Button>
    {opened && comparison && <>
      <p>Gespeicherter Vergleich beider Originale mit Version, Kennung, Fundstellen und SHA-512. Die Empfehlung benötigt eine vom Import und Vergleich getrennte berechtigte Identität. Die Quellenentscheidung durch den zuständigen Owner bleibt erforderlich.</p>
      <dl><dt>Bisherige Quelle</dt><dd>{sourceLabel(comparison.before)}</dd><dt>Neue Quelle</dt><dd>{sourceLabel(comparison.after)}</dd></dl>
      <p>Der Vergleich erfasst nur explizit gekennzeichnete Anforderungen. Prüfen Sie weitere Änderungen anhand der Originale.</p>
      {empty && <p role="status">Keine explizit gekennzeichneten Anforderungen in beiden Quellen erkannt.</p>}
      {empty && different
        ? <p role="alert">Die Originale unterscheiden sich. Prüfen Sie die Änderungen manuell. Eine Freigabeempfehlung ist für diesen Vergleich gesperrt.</p>
        : incomplete && <p role="alert">Die Extraktion ist unvollständig. Prüfen Sie die Warnungen im vollständigen Vergleich.</p>}
      {!empty && <table><caption>Explizite Anforderungsänderungen</caption><thead><tr><th>Status</th><th>Bisher</th><th>Neu</th></tr></thead><tbody>{deltas.map((delta, index) => {
        const before = delta.target_requirement as { source_requirement_id?: string; statement?: string } | null;
        const after = delta.candidate_requirement as { source_requirement_id?: string; statement?: string } | null;
        return <tr key={index}><td>{String(delta.status)}</td><td>{before ? `${before.source_requirement_id}: ${before.statement}` : '—'}</td><td>{after ? `${after.source_requirement_id}: ${after.statement}` : '—'}</td></tr>;
      })}</tbody></table>}
      <details><summary>Vollständiger Vergleich mit Originalbezügen</summary><pre aria-label="Gebundener Quellenvergleich">{JSON.stringify(comparison, null, 2)}</pre></details>
      {canReview && <form onSubmit={event => {
        event.preventDefault();
        if (blockedDecision || typeof comparisonDigest !== 'string' || !rationale.trim()) return;
        const payload = { comparison_job_id: job.id, comparison_digest: comparisonDigest, decision, rationale };
        const signature = JSON.stringify(payload);
        if (request.current.signature !== signature) request.current = { signature, key: crypto.randomUUID() };
        void onSubmit(payload, request.current.key);
      }}>
        <label className="runtime-field">Review-Empfehlung<select value={decision} onChange={event => setDecision(event.target.value)}><option value="request_changes">Überarbeitung anfordern</option><option value="recommend_approval" disabled={approvalUnavailable}>Freigabe empfehlen</option><option value="reject_candidate">Kandidat ablehnen</option></select></label>
        <label className="runtime-field">Begründung<textarea required maxLength={16384} value={rationale} onChange={event => setRationale(event.target.value)} /></label>
        <Button type="submit" size="sm" disabled={busy || blockedDecision || typeof comparisonDigest !== 'string' || !rationale.trim()}>Geprüfte Empfehlung dokumentieren</Button>
      </form>}
    </>}
  </section>;
}

type AssuranceHistorySourceChoice = {
  source_id: string; revision: string;
  source_profile: 'pinned-git-tree-v1' | 'admitted-package-manifest-v1';
};

export function AssuranceHistoryCaptureForm({ sources, canOperate, busy, onSubmit }: {
  sources: readonly AssuranceHistorySourceChoice[]; canOperate: boolean; busy: boolean;
  onSubmit: (payload: { source_id: string; revision: string }, key: string) => Promise<void>;
}) {
  const [selectedSource, setSelectedSource] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [failure, setFailure] = useState('');
  const request = useRef({ signature: '', key: '' });
  const mounted = useRef(true);
  const pending = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const identity = (source: AssuranceHistorySourceChoice) => JSON.stringify([source.source_id, source.revision]);
  const choices = sources.filter(source => /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(source.source_id)
    && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(source.revision)
    && ['pinned-git-tree-v1', 'admitted-package-manifest-v1'].includes(source.source_profile));
  const selected = choices.find(source => identity(source) === selectedSource);
  const disabled = busy || submitting || !canOperate;
  return <form className="runtime-form" aria-label="Historischen Nachweisbestand aufnehmen" onSubmit={event => {
    event.preventDefault();
    if (disabled || pending.current || !selected) return;
    const payload = { source_id: selected.source_id, revision: selected.revision };
    const signature = JSON.stringify(payload);
    if (request.current.signature !== signature) request.current = { signature, key: crypto.randomUUID() };
    pending.current = true; setSubmitting(true); setFailure('');
    const key = request.current.key;
    void Promise.resolve().then(() => onSubmit(payload, key)).catch(reason => {
      if (mounted.current) setFailure(message(reason));
    }).finally(() => { pending.current = false; if (mounted.current) setSubmitting(false); });
  }}>
    <h3>Historischen Nachweisbestand aufnehmen</h3>
    <p>Die konfigurierte Quelle wird bis zur angezeigten Revision vollständig erfasst. Historische Ergebnisse und Trust-Entscheidungen bleiben erhalten. Fehlender Kontext bleibt sichtbar.</p>
    <label className="runtime-field">Konfigurierte History-Quelle<select required disabled={disabled || !choices.length}
      value={selected ? selectedSource : ''} onChange={event => { setSelectedSource(event.target.value); setFailure(''); }}>
      <option value="">Quelle und Revision auswählen</option>
      {choices.map(source => <option key={identity(source)} value={identity(source)}>{source.source_id} · {source.revision}</option>)}
    </select></label>
    {selected && <dl><dt>Gebundene Revision</dt><dd><code>{selected.revision}</code></dd>
      <dt>Quellenart</dt><dd>{selected.source_profile === 'pinned-git-tree-v1' ? 'Fest gebundener Git-Stand' : 'Zugelassenes installiertes Paket'}</dd></dl>}
    {!choices.length && <p role="status">Für dieses Repository ist keine History-Quelle verfügbar.</p>}
    {failure && <InlineNotification kind="warning" title="Aufnahme nicht bestätigt" subtitle={failure} hideCloseButton />}
    <Button type="submit" disabled={disabled || !selected}>History-Aufnahme anlegen</Button>
  </form>;
}

type AssuranceReferenceChoice = AssuranceReference;

export function AssuranceReferencePicker({ label, repository, kind, profiles, value, disabled = false, onChange, loadPage, loadOne }: {
  label: string; repository: string; kind: string; profiles?: readonly string[];
  value: AssuranceReferenceChoice | null; disabled?: boolean;
  onChange: (value: AssuranceReferenceChoice | null) => void;
  loadPage: (cursor: string | null, signal: AbortSignal) => Promise<AssuranceReferencePage>;
  loadOne: (id: string, signal: AbortSignal) => Promise<AssuranceReferenceChoice>;
}) {
  const [page, setPage] = useState<AssuranceReferencePage | null>(null);
  const [lookup, setLookup] = useState('');
  const [failure, setFailure] = useState('');
  const [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);
  const active = useRef(true);
  const filter = JSON.stringify(profiles || []);
  useEffect(() => {
    active.current = true; setPage(null); setLookup(''); setFailure(''); setLoading(false);
    request.current?.abort();
    return () => { active.current = false; request.current?.abort(); };
  }, [repository, kind, filter]);
  const eligible = (entry: AssuranceReferenceChoice) => entry.repository_id === repository && entry.kind === kind
    && entry.state === 'succeeded' && /^job_[a-f0-9]{32}$/.test(entry.job_id)
    && (!profiles || (entry.profile !== null && profiles.includes(entry.profile)));
  const perform = (operation: (signal: AbortSignal) => Promise<void>) => {
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setLoading(true); setFailure('');
    void operation(controller.signal).catch(reason => {
      if (!controller.signal.aborted && active.current) { setPage(null); setFailure(message(reason)); }
    }).finally(() => { if (!controller.signal.aborted && active.current) setLoading(false); });
  };
  const fetchPage = (cursor: string | null) => perform(async signal => {
    const result = await loadPage(cursor, signal);
    if (signal.aborted || !active.current) return;
    if (result.repository_id !== repository || result.profile !== 'axiom-native-assurance-reference-page-v1'
        || result.entries.length > 20 || result.entries.some(entry => entry.repository_id !== repository || entry.kind !== kind || entry.state !== 'succeeded')) {
      throw new Error('Die Referenzliste passt nicht zum ausgewählten Repository oder Auftragstyp.');
    }
    setPage(result);
  });
  const selected = value && eligible(value) ? value : null;
  return <fieldset disabled={disabled} aria-label={label}>
    <legend>{label}</legend>
    <p>Nur gespeicherte, erfolgreich abgeschlossene Aufträge dieses Repositorys. Ein erfolgreicher Prüfauftrag ist keine fachliche Freigabe.</p>
    <div className="runtime-actions">
      <Button type="button" kind="tertiary" size="sm" disabled={disabled || loading} onClick={() => fetchPage(null)}>Referenzen laden</Button>
      {page?.next_cursor && <Button type="button" kind="tertiary" size="sm" disabled={disabled || loading} onClick={() => fetchPage(page.next_cursor)}>Weitere Referenzen</Button>}
      {selected && <Button type="button" kind="ghost" size="sm" disabled={disabled || loading} onClick={() => onChange(null)}>Auswahl entfernen</Button>}
    </div>
    {loading && <p role="status">Referenzen werden geprüft …</p>}
    {failure && <InlineNotification kind="warning" title="Referenz nicht verfügbar" subtitle={failure} hideCloseButton />}
    {page && <label className="runtime-field">{label} auswählen<select value="" disabled={disabled || loading}
      onChange={event => { const entry = page.entries.find(item => item.job_id === event.target.value); if (entry && eligible(entry)) onChange(entry); }}>
      <option value="">Abgeschlossenen Auftrag auswählen</option>
      {page.entries.filter(eligible).map(entry => <option key={entry.job_id} value={entry.job_id}>{entry.job_id} · {entry.profile || entry.kind} · {entry.created_at}</option>)}
    </select></label>}
    {page && !page.entries.filter(eligible).length && <p role="status">Auf dieser Seite gibt es keine passende Referenz. Weitere Seiten oder eine genaue Kennung können andere gespeicherte Aufträge erschließen.</p>}
    <label className="runtime-field">{label}: genaue Auftragskennung<input value={lookup} maxLength={36} placeholder="job_…"
      onChange={event => setLookup(event.target.value)} disabled={disabled || loading} /></label>
    <Button type="button" kind="ghost" size="sm" disabled={disabled || loading || !/^job_[a-f0-9]{32}$/.test(lookup)} onClick={() => perform(async signal => {
      const entry = await loadOne(lookup, signal);
      if (signal.aborted || !active.current) return;
      if (!eligible(entry)) throw new Error('Die Referenz passt nicht zum benötigten Auftragstyp oder Profil.');
      onChange(entry);
    })}>Kennung prüfen und auswählen</Button>
    {selected && <p role="status">Ausgewählt: <code>{selected.job_id}</code> · {selected.profile || selected.kind}</p>}
  </fieldset>;
}

type AssuranceOriginal = { profile: 'axiom-evidence-v1' | 'axiom-original-stream-v1'; id: string };
type AssuranceGuard = <T>(operation: Promise<T>, signal: AbortSignal) => Promise<T>;

function originalFromSource(entry: AssuranceReference | null): AssuranceOriginal | null {
  if (!entry || entry.kind !== 'capture_scm_source') return null;
  const original = entry.selector.original_reference;
  if (!original || typeof original !== 'object' || Array.isArray(original)) return null;
  if (!('profile' in original) || !('id' in original) || original.profile !== 'axiom-original-stream-v1'
      || typeof original.id !== 'string' || !/^[a-f0-9]{32}$/.test(original.id)) return null;
  return { profile: original.profile, id: original.id };
}

function commitFromSource(entry: AssuranceReference | null): string | null {
  const value = entry?.kind === 'capture_scm_source' ? entry.selector.commit : null;
  return typeof value === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(value) ? value : null;
}

export function AssuranceOriginalPicker({ label, repository, value, disabled, evidenceOnly = false, sourceOnly = false, onChange, guard }: {
  label: string; repository: string; value: AssuranceOriginal | null; disabled: boolean; evidenceOnly?: boolean; sourceOnly?: boolean;
  onChange: (value: AssuranceOriginal | null) => void; guard: AssuranceGuard;
}) {
  const [kind, setKind] = useState<AssuranceReferenceKind>(sourceOnly ? 'capture_scm_source' : 'collect_ci');
  const [capture, setCapture] = useState<AssuranceReference | null>(null);
  const [page, setPage] = useState<AssuranceMemberPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [failure, setFailure] = useState('');
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  const load = (cursor: string | null) => {
    if (!capture) return;
    request.current?.abort(); const controller = new AbortController(); request.current = controller;
    setLoading(true); setFailure('');
    void guard(runtimeApi.assuranceMembers(repository, capture.job_id, cursor, controller.signal), controller.signal).then(result => {
      if (!controller.signal.aborted) setPage(result);
    }).catch(reason => { if (!controller.signal.aborted) { setPage(null); setFailure(message(reason)); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
  };
  const changeCapture = (entry: AssuranceReference | null) => {
    request.current?.abort(); setLoading(false); setFailure(''); setCapture(entry); setPage(null); onChange(null);
    const original = originalFromSource(entry);
    if (original && (!evidenceOnly || original.profile === 'axiom-evidence-v1')) onChange(original);
  };
  return <fieldset aria-label={label} disabled={disabled}>
    <legend>{label}</legend>
    <label className="runtime-field">{label}: Herkunft<select value={kind} onChange={event => {
      setKind(event.target.value as AssuranceReferenceKind); changeCapture(null);
    }}>{!sourceOnly && <option value="collect_ci">Aufgenommenes CI-Artefakt</option>}
      {!evidenceOnly && <>{!sourceOnly && <option value="collect_ci_originals">CI-Originalarchiv</option>}<option value="capture_scm_source">Aufgenommene Repository-Datei</option></>}
    </select></label>
    <AssuranceReferencePicker key={kind} label={`${label}: Aufnahme`} repository={repository} kind={kind} value={capture} disabled={disabled}
      onChange={changeCapture} loadPage={(cursor, signal) => guard(runtimeApi.assuranceReferences(repository, kind, cursor, signal), signal)}
      loadOne={(id, signal) => guard(runtimeApi.assuranceReference(repository, id, kind, signal), signal)} />
    {capture && kind !== 'capture_scm_source' && <>
      <Button type="button" size="sm" kind="tertiary" disabled={disabled || loading} onClick={() => load(null)}>Dateien der Aufnahme laden</Button>
      {page?.next_cursor && <Button type="button" size="sm" kind="ghost" disabled={disabled || loading} onClick={() => load(page.next_cursor)}>Weitere Dateien</Button>}
      {loading && <p role="status">Originalbezüge werden geladen …</p>}
      {failure && <InlineNotification kind="warning" title="Originalbezüge nicht verfügbar" subtitle={failure} hideCloseButton />}
      {page && <label className="runtime-field">{label}: Originaldatei<select value="" disabled={disabled || loading} onChange={event => {
        const member = page.entries.find(entry => `${entry.reference.profile}:${entry.reference.id}` === event.target.value);
        if (member && (!evidenceOnly || member.reference.profile === 'axiom-evidence-v1')) onChange(member.reference);
      }}><option value="">Originaldatei auswählen</option>{page.entries.filter(entry => !evidenceOnly || entry.reference.profile === 'axiom-evidence-v1').map(entry =>
        <option key={entry.member} value={`${entry.reference.profile}:${entry.reference.id}`}>{entry.member} · {entry.reference.id}</option>)}</select></label>}
    </>}
    {value && <p role="status">Original gewählt: <code>{value.id}</code> · {value.profile}</p>}
  </fieldset>;
}

function AssuranceOriginalBatch({ repository, roles, disabled, guard, onAssign }: {
  repository: string; roles: readonly string[]; disabled: boolean; guard: AssuranceGuard;
  onAssign: (values: Record<string, AssuranceOriginal>) => void;
}) {
  const [kind, setKind] = useState<AssuranceReferenceKind>('collect_ci_originals');
  const [capture, setCapture] = useState<AssuranceReference | null>(null);
  const [page, setPage] = useState<AssuranceMemberPage | null>(null);
  const [failure, setFailure] = useState(''), [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  const reset = (entry: AssuranceReference | null) => { request.current?.abort(); setCapture(entry); setPage(null); setLoading(false); setFailure(''); };
  const load = (cursor: string | null) => {
    if (!capture) return; request.current?.abort(); const controller = new AbortController(); request.current = controller; setLoading(true); setFailure('');
    void guard(runtimeApi.assuranceMembers(repository, capture.job_id, cursor, controller.signal), controller.signal).then(result => { if (!controller.signal.aborted) setPage(result); })
      .catch(reason => { if (!controller.signal.aborted) { setPage(null); setFailure(message(reason)); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
  };
  const matches = page?.entries.filter(entry => roles.includes(entry.member)) || [];
  return <details><summary>Mehrere Originale anhand exakter Rollenpfade zuordnen</summary>
    <p>Nur identische Dateinamen und Rollenpfade werden angeboten. Bereits gesetzte Originale bleiben erhalten; andere Dateinamen werden einzeln zugeordnet. Jede Seite enthält höchstens20 Dateien.</p>
    <label className="runtime-field">Sammelzuordnung: Aufnahmeart<select disabled={disabled || loading} value={kind} onChange={event => { setKind(event.target.value as AssuranceReferenceKind); reset(null); }}>
      <option value="collect_ci_originals">CI-Originalarchiv</option><option value="collect_ci">Aufgenommenes CI-Artefakt</option></select></label>
    <AssuranceReferencePicker key={kind} label="Aufnahme für Sammelzuordnung" repository={repository} kind={kind} value={capture} onChange={reset} disabled={disabled || loading}
      loadPage={(cursor, signal) => guard(runtimeApi.assuranceReferences(repository, kind, cursor, signal), signal)}
      loadOne={(id, signal) => guard(runtimeApi.assuranceReference(repository, id, kind, signal), signal)} />
    {capture && <Button type="button" size="sm" kind="tertiary" disabled={disabled || loading} onClick={() => load(null)}>Dateiseite für Zuordnung laden</Button>}
    {page?.next_cursor && <Button type="button" size="sm" kind="ghost" disabled={disabled || loading} onClick={() => load(page.next_cursor)}>Nächste Dateiseite für Zuordnung</Button>}
    {loading && <p role="status">Dateiseite wird geprüft …</p>}
    {failure && <InlineNotification kind="warning" title="Sammelzuordnung nicht verfügbar" subtitle={failure} hideCloseButton />}
    {page && <><p>{matches.length} exakte Rollenpfade auf dieser Seite.</p><ul>{matches.map(entry => <li key={entry.member}>{entry.member}</li>)}</ul>
      <Button type="button" size="sm" disabled={disabled || loading || !matches.length} onClick={() => onAssign(Object.fromEntries(matches.map(entry => [entry.member, entry.reference])))}>Passende Originale dieser Seite übernehmen</Button></>}
  </details>;
}

export function AssuranceOperationForm({ repository, contracts, family, canOperate, guard, onSubmit }: {
  repository: string; contracts: AssuranceContracts; family: AssuranceContracts['families'][number] | null;
  canOperate: boolean; guard: AssuranceGuard;
  onSubmit: (kind: RuntimeJobKind, payload: Record<string, unknown>, key: string) => Promise<void>;
}) {
  const [proofProfile, setProofProfile] = useState(contracts.proof_profiles[0] || '');
  const [subjectKind, setSubjectKind] = useState(contracts.subject_kinds.find(value => value === 'vulnerability_scan_report') || contracts.subject_kinds[0] || '');
  const [service, setService] = useState('');
  const [run, setRun] = useState<AssuranceReference | null>(null);
  const [source, setSource] = useState<AssuranceReference | null>(null);
  const [baseline, setBaseline] = useState<AssuranceReference | null>(null);
  const [parent, setParent] = useState<AssuranceReference | null>(null);
  const [history, setHistory] = useState<AssuranceReference | null>(null);
  const [originals, setOriginals] = useState<Record<string, AssuranceOriginal | null>>({});
  const [proofs, setProofs] = useState<Record<string, AssuranceReference | null>>({});
  const [producers, setProducers] = useState<Record<string, AssuranceReference | null>>({});
  const [failure, setFailure] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const pending = useRef(false), mounted = useRef(true), request = useRef({ signature: '', key: '' });
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const disabled = !canOperate || submitting;
  const proofMode = family === null;
  const auditSubject = (kind: string) => kind === 'dependency_audit_report' || kind === 'dependency_audit_execution';
  const allowedSubjects = (profile: string) => contracts.subject_kinds.filter(kind =>
    profile === 'native-producer-context-proof-v1' || !auditSubject(kind));
  const auditReport = producers['source/dependency-audit.json'];
  const auditExecution = producers['source/dependency-audit.execution.json'];
  const incompleteAudit = !proofMode && (!!auditReport !== !!auditExecution ||
    (!!auditReport && auditReport.job_id === auditExecution?.job_id));
  const consolidated = family?.kind === 'assess_consolidated';
  const originalRoles = proofMode ? ['attestation', 'subject'] : family.original_roles;
  const chooseOriginal = (role: string, value: AssuranceOriginal | null) => setOriginals(previous => ({ ...previous, [role]: value }));
  const picker = (label: string, kind: AssuranceReferenceKind, value: AssuranceReference | null, change: (entry: AssuranceReference | null) => void, profiles?: readonly string[]) =>
    <AssuranceReferencePicker label={label} repository={repository} kind={kind} value={value} onChange={change} profiles={profiles} disabled={disabled}
      loadPage={(cursor, signal) => guard(runtimeApi.assuranceReferences(repository, kind, cursor, signal), signal)}
      loadOne={(id, signal) => guard(runtimeApi.assuranceReference(repository, id, kind, signal), signal)} />;
  const effectiveOriginal = (role: string) => role === 'repository/quality/traceability.json' && family?.kind === 'assess_measured'
    ? originalFromSource(source) : originals[role] || null;
  const complete = !incompleteAudit && originalRoles.every(role => effectiveOriginal(role)) && (consolidated ? !!parent : !!run && !!source && !!commitFromSource(source))
    && (proofMode ? !!proofProfile && !!subjectKind && (proofProfile !== 'native-container-subject-proof-v1' || !!service) : !!history);
  return <form className="runtime-form" aria-label={proofMode ? 'Signatur- oder Producer-Kontext prüfen' : 'Verknüpfte Bewertung anlegen'} onSubmit={event => {
    event.preventDefault(); if (disabled || pending.current || !complete) return;
    const selectedOriginals = Object.fromEntries(originalRoles.map(role => [role, effectiveOriginal(role)!]));
    let payload: Record<string, unknown>;
    let kind: RuntimeJobKind;
    if (proofMode) {
      kind = 'verify_assurance_proof';
      payload = { profile: proofProfile, subject_kind: subjectKind, run_facts_job_id: run!.job_id, source_job_id: source!.job_id,
        attestation: selectedOriginals.attestation, subject: selectedOriginals.subject };
      if (proofProfile !== 'native-legacy-subject-proof-v1' && service) payload.service = service;
    } else {
      kind = family.kind;
      const references = (roles: readonly string[], selections: Record<string, AssuranceReference | null>) =>
        Object.fromEntries(roles.filter(role => selections[role]).map(role => [role, selections[role]!.job_id]));
      payload = { profile: family.profile, history_capture_job_id: history!.job_id,
        proof_jobs: references(family.proof_roles, proofs), producer_context_jobs: references(family.producer_context_roles, producers) };
      if (family.kind === 'verify_evidence') {
        payload = { ...payload, scan_evidence_id: selectedOriginals.scan.id, subject_evidence_id: selectedOriginals.subject.id,
          revision: commitFromSource(source), run_facts_job_id: run!.job_id, source_job_id: source!.job_id };
      } else if (family.kind === 'assess_measured') {
        payload = { ...payload, scope: family.scope, run_facts_job_id: run!.job_id, source_job_id: source!.job_id, originals: selectedOriginals };
        if (baseline) payload.baseline_run_facts_job_id = baseline.job_id;
      } else {
        payload = { ...payload, measured_job_id: parent!.job_id,
          staging_originals: Object.fromEntries(family.staging_roles.map(role => [role, selectedOriginals[role]])), compose_original: selectedOriginals.compose };
      }
    }
    const signature = JSON.stringify({ kind, payload });
    const joinedSelectors = proofMode ? null : { history_capture_job_id: payload.history_capture_job_id, proof_jobs: payload.proof_jobs, producer_context_jobs: payload.producer_context_jobs };
    if (joinedSelectors && new TextEncoder().encode(JSON.stringify(joinedSelectors)).byteLength > contracts.limits.selector_bytes) { setFailure('Die Nachweiszuordnung überschreitet die zulässige Größe.'); return; }
    if (request.current.signature !== signature) request.current = { signature, key: crypto.randomUUID() };
    const key = request.current.key; pending.current = true; setSubmitting(true); setFailure('');
    void Promise.resolve().then(() => onSubmit(kind, payload, key)).catch(reason => { if (mounted.current) setFailure(message(reason)); })
      .finally(() => { pending.current = false; if (mounted.current) setSubmitting(false); });
  }}>
    <h3>{proofMode ? 'Signatur- oder Producer-Kontext prüfen' : family.kind === 'verify_evidence' ? 'Einzelbelege verknüpft bewerten' : family.kind === 'assess_measured' ? 'Messbewertung verknüpft erstellen' : 'Staging-Nachweise konsolidieren'}</h3>
    {proofMode && <>
      <label className="runtime-field">Prüfprofil<select value={proofProfile} disabled={disabled} onChange={event => { setProofProfile(event.target.value); setService('');
        if (!allowedSubjects(event.target.value).includes(subjectKind)) setSubjectKind('vulnerability_scan_report'); }}>
        {contracts.proof_profiles.map(profile => <option key={profile} value={profile}>{profile === 'native-producer-context-proof-v1' ? 'Producer-Kontext' : profile === 'native-container-subject-proof-v1' ? 'Container-Signatur und Subject' : 'Legacy-Signatur und Subject'}</option>)}</select></label>
      <label className="runtime-field">Subject-Art<select value={subjectKind} disabled={disabled} onChange={event => {
        setSubjectKind(event.target.value);
        if (auditSubject(event.target.value)) setService('');
      }}>{allowedSubjects(proofProfile).map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      {proofProfile !== 'native-legacy-subject-proof-v1' && !auditSubject(subjectKind) && <label className="runtime-field">Service{proofProfile === 'native-container-subject-proof-v1' ? ' (erforderlich)' : ' (falls zutreffend)'}<select value={service} disabled={disabled} onChange={event => setService(event.target.value)}>
        <option value="">Kein Service ausgewählt</option>{contracts.services.map(value => <option key={value} value={value}>{value}</option>)}</select></label>}
      <p>Ein Signaturbeleg und ein Producer-Kontext sind getrennte Nachweise. Fehlende oder ungeeignete Autorität bleibt ungeklärt; diese Prüfung erteilt keine Governance-Freigabe.</p>
    </>}
    {consolidated ? <>{picker('Übernommene Messbewertung', 'assess_measured', parent, setParent, ['ha-cpswms-l1-measured-v2', joinedMeasuredProfile])}
      <p>Bewertung und Nachweisbezüge des gewählten Elternauftrags bleiben erhalten. Sie werden hier nicht überschrieben.</p></>
      : <>{picker('CI-Lauffakten', 'capture_ci_facts', run, setRun)}{picker('Repository-Quelle', 'capture_scm_source', source, setSource)}
        {source && <p>Gebundene Revision: <code>{commitFromSource(source)}</code></p>}
        {family?.kind === 'assess_measured' && <details><summary>Optionale frühere CI-Lauffakten</summary>{picker('Frühere Lauffakten', 'capture_ci_facts', baseline, setBaseline)}</details>}
      </>}
    <p>Originale zugeordnet: {originalRoles.filter(role => effectiveOriginal(role)).length} von {originalRoles.length}.</p>
    {!proofMode && family.kind !== 'verify_evidence' && <AssuranceOriginalBatch repository={repository}
      roles={originalRoles.filter(role => role !== 'compose' && role !== 'repository/quality/traceability.json')} disabled={disabled} guard={guard}
      onAssign={values => setOriginals(previous => { const next = { ...previous }; for (const [role, value] of Object.entries(values)) if (!next[role]) next[role] = value; return next; })} />}
    {originalRoles.map(role => role === 'repository/quality/traceability.json' && family?.kind === 'assess_measured'
      ? <p key={role}>Original für <code>{role}</code>: {originalFromSource(source)?.id || 'Repository-Quelle auswählen'} · wird aus dem gebundenen Quellenauftrag übernommen.</p>
      : <AssuranceOriginalPicker key={role} label={`Original: ${role}`} repository={repository} value={originals[role] || null} disabled={disabled}
        evidenceOnly={family?.kind === 'verify_evidence'} sourceOnly={consolidated && role === 'compose'} guard={guard} onChange={value => chooseOriginal(role, value)} />)}
    {!proofMode && <>
      {picker('History-Grenze', 'capture_assurance_history', history, setHistory, ['axiom-native-history-capture-v1'])}
      <p>Die gewählte History-Grenze muss bei Vorbereitung und Ausführung noch gelten. Fehlende optionale Prüfbezüge bleiben „nicht bewertet“; technische Ergebnisse und Trust bleiben getrennt.</p>
      {family.proof_roles.map(role => <details key={`proof:${role}`}><summary>Signaturbeleg für {role} (optional)</summary>
        {picker(`Signaturbeleg: ${role}`, 'verify_assurance_proof', proofs[role] || null, entry => setProofs(previous => ({ ...previous, [role]: entry })), ['native-legacy-subject-proof-v1', 'native-container-subject-proof-v1'])}</details>)}
      {incompleteAudit && <p role="alert">Für den Abhängigkeitsaudit zwei getrennte Producer-Nachweise für Bericht und Ausführung aus demselben Job und Archiv wählen.</p>}
      {family.producer_context_roles.map(role => <details key={`producer:${role}`}><summary>Producer-Kontext für {role} (optional)</summary>
        {picker(`Producer-Kontext: ${role}`, 'verify_assurance_proof', producers[role] || null, entry => setProducers(previous => ({ ...previous, [role]: entry })), ['native-producer-context-proof-v1'])}</details>)}
    </>}
    {failure && <InlineNotification kind="warning" title="Auftrag nicht bestätigt" subtitle={failure} hideCloseButton />}
    <Button type="submit" disabled={disabled || !complete}>{proofMode ? 'Prüfauftrag anlegen' : 'Verknüpfte Bewertung anlegen'}</Button>
  </form>;
}

export function AssuranceWorkspace({ repository, session, scope, onQueued }: {
  repository: string; session: RuntimeSession; scope?: SessionScope; onQueued: () => void;
}) {
  const [opened, setOpened] = useState(false);
  const [catalog, setCatalog] = useState<AssuranceContracts | null>(null);
  const [mode, setMode] = useState('history');
  const [failure, setFailure] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState('');
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const current = () => mounted.current && (!scope || scope.isCurrent());
  const guard: AssuranceGuard = async (operation, signal) => {
    try { const result = await operation; if (signal.aborted || !current()) throw new DOMException('Aborted', 'AbortError'); return result; }
    catch (reason) { if (!signal.aborted && current() && reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized(); throw reason; }
  };
  useEffect(() => {
    if (!opened) return;
    const controller = new AbortController(); setLoading(true); setFailure(''); setCatalog(null);
    void guard(runtimeApi.assuranceContracts(repository, controller.signal), controller.signal).then(value => {
      if (!controller.signal.aborted && current()) setCatalog(value);
    }).catch(reason => { if (!controller.signal.aborted && current()) setFailure(message(reason)); })
      .finally(() => { if (!controller.signal.aborted && current()) setLoading(false); });
    return () => controller.abort();
  }, [opened, repository, session.subject, session.service_identity, session.csrf]);
  const canOperate = (session.repository_roles[repository] || []).includes('operator');
  const submit = async (kind: RuntimeJobKind, payload: Record<string, unknown>, key: string) => {
    if (!current() || !canOperate) throw new Error('Die aktuelle Sitzung erlaubt diesen Auftrag nicht.');
    try {
      const value = await runtimeApi.submit(kind, repository, payload, session.csrf, key);
      if (current()) { setSubmitted(value.job.id); onQueued(); }
    } catch (reason) { if (current() && reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized(); throw reason; }
  };
  const familyKey = (family: AssuranceContracts['families'][number]) => `${family.kind}:${family.profile}:${family.scope || ''}`;
  const family = catalog?.families.find(entry => familyKey(entry) === mode);
  return <section aria-label="Verknüpfte Nachweise und History">
    <h3>Verknüpfte Nachweise und History</h3>
    <Button type="button" kind="tertiary" size="sm" onClick={() => setOpened(value => !value)}>{opened ? 'Nachweiswerkzeuge schließen' : 'Nachweiswerkzeuge öffnen'}</Button>
    {opened && <>
      {loading && <p role="status">Verfügbare Nachweiswege werden geladen …</p>}
      {failure && <InlineNotification kind="warning" title="Nachweiswege nicht verfügbar" subtitle={failure} hideCloseButton />}
      {catalog && <>
        <label className="runtime-field">Nachweisweg<select value={mode} onChange={event => { setMode(event.target.value); setSubmitted(''); }}>
          <option value="history">History-Grenze aufnehmen</option><option value="proof">Signatur oder Producer-Kontext prüfen</option><option value="intake">Verknüpften Bericht aufnehmen</option>
          {catalog.families.map(entry => <option key={familyKey(entry)} value={familyKey(entry)}>{entry.kind === 'verify_evidence' ? 'Einzelbelege' : entry.kind === 'assess_measured' ? 'Messbewertung' : 'Konsolidierte Staging-Bewertung'}{entry.scope ? ` · ${entry.scope}` : ''}</option>)}
        </select></label>
        {mode === 'history' ? <AssuranceHistoryCaptureForm key={mode} sources={catalog.history_sources} canOperate={canOperate} busy={false}
          onSubmit={(payload, key) => submit('capture_assurance_history', payload, key)} />
          : mode === 'intake' ? <JoinedReportIntakeForm key={mode} repository={repository} canOperate={canOperate} guard={guard} onSubmit={submit} />
          : (mode === 'proof' || family) && <AssuranceOperationForm key={mode} repository={repository} contracts={catalog} family={family || null} canOperate={canOperate} guard={guard} onSubmit={submit} />}
      </>}
      {submitted && <p role="status">Auftrag angenommen: <code>{submitted}</code>. Das fachliche Ergebnis steht erst nach der Ausführung fest.</p>}
      <p>Report-only. Historische Originale, technische Bewertung, Trust und fachliche Abnahme bleiben getrennt. Das Schließen dieser Ansicht bricht keinen serverseitigen Auftrag ab.</p>
    </>}
  </section>;
}

function assuranceRating(value: string) {
  return ({ pass: 'Bestanden', fail: 'Nicht bestanden', not_evaluated: 'Nicht bewertet', not_tested: 'Nicht geprüft', not_applicable: 'Nicht zutreffend',
    measured: 'Gemessen', partial: 'Teilweise', findings: 'Findings vorhanden', gap: 'Nachweislücke', present: 'Vorhanden', unknown: 'Unbekannt' } as Record<string, string>)[value] || value;
}

function LinkedAssuranceV2View({ value }: { value: Extract<LinkedAssurance, { profile: 'axiom-native-linked-assurance-v2' }> }) {
  const checks = (rows: { id: string; result: string; reason_code: string }[], label: string) => <table aria-label={label}><thead><tr><th>Prüfung</th><th>Ergebnis</th><th>Begründungscode</th></tr></thead><tbody>{rows.map(c => <tr key={c.id}><td>{c.id}</td><td>{assuranceRating(c.result)}</td><td>{c.reason_code}</td></tr>)}</tbody></table>;
  return <section aria-label="Verknüpfte Nachweisdimensionen">
    <h4>Technische Bewertung</h4>
    <table aria-label="Technische Werte der verknüpften Bewertung"><thead><tr><th>Prüfumfang</th><th>Ergebnis</th></tr></thead><tbody>{value.technical_summary.map(c => <tr key={c.id}><td>{c.id}</td><td>{assuranceRating(c.rating)}</td></tr>)}</tbody></table>
    <p>Wirksamer Trust dieser Bewertung: <strong>{value.evidence_trust}</strong>. Technische Ergebnisse bestätigen keine fehlende Producer-Autorität.</p>
    <p>Deklarierter History-Stichtag: <code>{value.history.id}</code> · Sequenz {value.history.sequence} · {value.history.recorded_at}</p>
    <dl aria-label="Getrennte Abdeckungsbereiche"><dt>Native Input-Inventare vollständig</dt><dd>{value.coverage.native_input_inventory_complete ? 'Ja' : 'Nein'}</dd><dt>Typed-V1-Gruppen vollständig</dt><dd>{value.coverage.typed_v1_groups_complete ? 'Ja' : 'Nein'}</dd><dt>Gesamte CI-Ausführung abgedeckt</dt><dd>{value.coverage.ci_execution_complete ? 'Ja' : 'Nein'}</dd></dl>
    <p>Vollständige Inputs oder Typed-Gruppen schließen offene CI-Kontexte nicht. Input-Mengen bestätigen weder CI-Herkunft noch Ausführungsautorität.</p>
    <section aria-label="Gemeinsame Replay-Gruppen"><h4>Gemeinsame Replay-Gruppen</h4>{value.replay_groups.map(group => <article key={group.reference} aria-label={`Replay-Gruppe ${group.reference}`}>
      <h5>{group.category === 'ci_v1_aggregate' ? 'V1-CI-Aggregat' : 'Zusammengesetzte native Input-Identität'}</h5><code>{group.reference}</code><p>{group.scope_profile}</p>
      <table><thead><tr><th>Prüfumfang</th><th>Ergebnis</th><th>Originalbegründung</th></tr></thead><tbody>
        <tr><td>{group.category === 'ci_v1_aggregate' ? 'Raw-V1-Replay' : 'V1-Kernel für Input-Menge; keine CI-Replay-Abnahme'}</td><td>{assuranceRating(group.category === 'ci_v1_aggregate' ? group.decision.raw_v1_check.result : group.decision.kernel_v1_input_set_check.result)}</td><td>{group.category === 'ci_v1_aggregate' ? group.decision.raw_v1_check.reason : group.decision.kernel_v1_input_set_check.reason}</td></tr>
        <tr><td>Logische Ausführung</td><td>{assuranceRating(group.decision.logical_execution_check.result)}</td><td>{group.decision.logical_execution_check.reason}</td></tr>
        <tr><td>Gruppenprüfung einschließlich Abdeckung</td><td>{assuranceRating(group.decision.check.result)}</td><td>{group.decision.check.reason_code}</td></tr>
      </tbody></table>
      <p>Kontextlücken: {group.decision.coverage_gap_count}. Ergebnis der Suche nach früherer zulässiger Reservierung: {group.decision.outcome}.</p>
      <p>Aufgezeichnete Reservierungszulässigkeit: {group.decision.reservation_eligible ? 'Zulässig' : 'Nicht zulässig'} · {group.decision.reservation_policy}</p>
      {group.decision.related_history && <p>Aufgezeichneter Bezug: <code>{group.decision.related_history}</code></p>}
    </article>)}</section>
    {value.roles.map(role => <article key={role.role} aria-label={`Nachweisrolle ${role.role}`}><h5>{role.role}</h5><p>Wirksamer Trust dieser Rolle: <strong>{role.effective_level}</strong></p>
      {!role.proof_diagnostics.length && <p>Keine Prüfaufträge; fehlende Autorität bleibt ungeklärt.</p>}
      {role.proof_diagnostics.map(proof => <section key={proof.proof_id} aria-label={`Proof ${proof.proof_id}`}><p>Prüfauftrag: {proof.job_id} · Proof: {proof.proof_id}</p><p>Bindungsumfang: {{ direct_subject: 'Direktes Subject', hash_transitive_archive_member: 'Hashgebundenes Archivmitglied; keine Übertragung auf primäre Subjects, Ausführung oder Staging', legacy_statement_only: 'Historisches Statement' }[proof.scope]}</p>
        {checks(proof.recorded_checks, `Aufgezeichnete Prüfungen ${proof.proof_id}`)}{checks(proof.current_policy_checks, `Policy-Prüfungen bei dieser Bewertung ${proof.proof_id}`)}{!proof.current_policy_checks.length && <p>Keine Producer-Policy-Prüfung bei dieser Bewertung aufgezeichnet.</p>}</section>)}
      {checks(role.model_checks, `Zwölf Modellprüfungen für ${role.role}`)}
      <p>Originale Basis-Replay-Prüfung: {assuranceRating(role.replay.base_check_result)}.</p>
      <p>CI-Gruppen und Basis-Replay: {assuranceRating(role.replay.check.result)} · {role.replay.check.reason_code}</p>
      <p>CI-Gruppenbezüge: {role.replay.ci_group_references.length ? role.replay.ci_group_references.join(', ') : 'Keine unterstützte CI-Gruppe; Kontext bleibt unbekannt.'}</p>
      <p>Getrennte Input-Mengenbezüge: {role.input_group_references.length ? role.input_group_references.join(', ') : 'Keine'}</p>
    </article>)}
    <p>Aufgezeichnete Eligibility und Policy-Prüfungen bei dieser Bewertung bleiben getrennt. Diese Ansicht prüft die heutige Producer-Autorität nicht erneut. Idempotentes Raw-V1-PASS allein erhöht keinen Trust. Keine fachliche Abnahme, Blocking-Autorisierung, Produktionsfreigabe oder erneuerte Frische. Vollständiger Datenbank-Rollback wird hierdurch nicht ausgeschlossen.</p>
  </section>;
}

export function LinkedAssuranceView({ value }: { value: LinkedAssurance }) {
  if (value.profile === 'axiom-native-linked-assurance-v2') return <LinkedAssuranceV2View value={value} />;
  return <section aria-label="Verknüpfte Nachweisdimensionen">
    <h4>Technische Bewertung</h4>
    <table aria-label="Technische Werte der verknüpften Bewertung"><thead><tr><th>Prüfumfang</th><th>Ergebnis</th></tr></thead><tbody>
      {value.technical_summary.map(row => <tr key={row.id}><td>{row.id}</td><td>{assuranceRating(row.rating)}</td></tr>)}</tbody></table>
    <p>Wirksamer Trust dieser Bewertung: <strong>{value.evidence_trust}</strong>. Technische Ergebnisse bestätigen keine fehlende Producer-Autorität.</p>
    <h4>Signatur, Producer-Kontext und Wiederverwendung</h4>
    <p>Deklarierter History-Stichtag: <code>{value.history.id}</code> · Sequenz {value.history.sequence} · {value.history.recorded_at}</p>
    {value.roles.map(row => <article key={row.role} aria-label={`Nachweisrolle ${row.role}`}>
      <h5>{row.role}</h5><p>Wirksamer Trust dieser Rolle: <strong>{row.effective_level}</strong></p>
      <p>Aufgezeichnete Prüfaufträge: {row.proof_job_ids.length ? row.proof_job_ids.join(', ') : 'Keine; fehlende Autorität bleibt ungeklärt.'}</p>
      <table><caption>Aufgezeichnete Prüfungen für {row.role}</caption><thead><tr><th>Prüfung</th><th>Ergebnis</th><th>Begründungscode</th></tr></thead>
        <tbody>{row.recorded_checks.map(check => <tr key={check.id}><td>{check.id}</td><td>{assuranceRating(check.result)}</td><td>{check.reason_code}</td></tr>)}</tbody></table>
      <table><caption>Prüfungen bei dieser Bewertung für {row.role}</caption><thead><tr><th>Prüfung</th><th>Ergebnis</th><th>Begründungscode</th></tr></thead>
        <tbody>{row.current_policy_checks.map(check => <tr key={check.id}><td>{check.id}</td><td>{assuranceRating(check.result)}</td><td>{check.reason_code}</td></tr>)}</tbody></table>
      <table aria-label={`Replay-Prüfungen für ${row.role}`}><thead><tr><th>Prüfumfang</th><th>Ergebnis</th><th>Aufgezeichnete Begründung</th></tr></thead><tbody>
        <tr><td>V1-Replay der aufgezeichneten Historie</td><td>{assuranceRating(row.replay.raw_v1_check.result)}</td><td>{row.replay.raw_v1_check.reason}</td></tr>
        <tr><td>Logische Ausführung</td><td>{assuranceRating(row.replay.logical_execution_check.result)}</td><td>{row.replay.logical_execution_check.reason}</td></tr>
        <tr><td>Prüfung einschließlich History-Abdeckung</td><td>{assuranceRating(row.replay.check.result)}</td><td>{row.replay.check.reason_code}</td></tr>
      </tbody></table>
      <p>History-Abdeckung: {row.replay.coverage_gap_count} Kontextlücken.</p>
      <p>Suche nach früherer zulässiger Reservierung: {{ new: 'Keine frühere zulässige Reservierung', duplicate: 'Frühere zulässige Reservierung vorhanden', conflict: 'Bekannter Replay-Konflikt', not_evaluated: 'Wegen unvollständiger Historie oder Kontext nicht bewertet' }[row.replay.outcome]}.</p>
      <p>Reservierung bei dieser Bewertung: <strong>{row.replay.reservation_eligible ? 'Zulässig' : 'Nicht zulässig'}</strong> · {row.replay.reservation_policy}.</p>
      {row.replay.related_history && <p>Aufgezeichneter Bezug: <code>{row.replay.related_history}</code></p>}
      <p>Die Reservierungsentscheidung ist aufgezeichnet und keine erneute Autoritätsprüfung. Ein idempotentes V1-Ergebnis allein bestätigt keinen höheren Trust. Vollständiger Datenbank-Rollback wird hierdurch nicht ausgeschlossen.</p>
    </article>)}
    <p>Keine fachliche Abnahme, Blocking-Autorisierung oder Produktionsfreigabe. Die Aufzeichnung erneuert weder Frische noch Producer-Autorität.</p>
  </section>;
}

function joinedResult(job: RuntimeJob): Record<string, unknown> | null {
  const verification = job.result?.verification as Record<string, unknown> | undefined;
  const assessment = job.result?.assessment as Record<string, unknown> | undefined;
  const value = job.kind === 'verify_evidence' ? verification?.typed_result : job.kind === 'assess_measured'
    ? assessment?.measured_result : job.kind === 'assess_consolidated' ? assessment?.consolidated_result : null;
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : null;
}

function privateAssuranceResult(job: RuntimeJob): boolean {
  if (job.kind === 'capture_assurance_history' || job.kind === 'verify_assurance_proof') return true;
  const hasProfile = (value: unknown, depth: number): boolean => {
    if (!value || typeof value !== 'object' || Array.isArray(value) || depth < 0) return false;
    return Object.entries(value as Record<string, unknown>).some(([key, child]) => key === 'linked_assurance'
      || ((key === 'profile' || key === 'export_profile') && typeof child === 'string'
        && [joinedStandaloneProfile, joinedMeasuredProfile, joinedConsolidatedProfile, joinedReportProfile, joinedManualProfile, 'axiom-native-history-capture-v1', 'axiom-native-linked-assurance-v1', 'axiom-native-manual-joined-assurance-history-v1'].includes(child))
      || hasProfile(child, depth - 1));
  };
  return hasProfile(job.result, 4);
}

export function AssuranceJobResult({ job, repository, canOperate, canRead, scope, onSubmit }: {
  canRead?: boolean; scope?: SessionScope;
  job: RuntimeJob; repository: string; canOperate: boolean;
  onSubmit: (kind: RuntimeJobKind, payload: Record<string, unknown>, key: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false), [failure, setFailure] = useState('');
  const request = useRef(''); const pending = useRef(false), mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  if (job.repository_id !== repository || job.state !== 'succeeded') return null;
  try {
    if (job.kind === 'capture_assurance_history') {
      const value = validateHistoryCaptureResult(job.result, repository);
      return <section aria-label="Aufgenommene History-Grenze"><h4>Aufgenommene History-Grenze</h4>
        <dl><dt>Quelle</dt><dd>{value.source_id}</dd><dt>Revision</dt><dd><code>{value.revision}</code></dd>
          <dt>Aufzeichnung</dt><dd><code>{value.history.id}</code> · Sequenz {value.history.sequence}</dd>
          <dt>Inventar vollständig</dt><dd>{value.inventory_complete ? 'Ja' : 'Nein'}</dd><dt>Wiederverwendungskontext vollständig</dt><dd>{value.replay_context_complete ? 'Ja' : 'Nein'}</dd>
          <dt>Originaleinträge</dt><dd>{value.inventory_count}</dd><dt>Kontextlücken</dt><dd>{value.coverage_gap_count}</dd></dl>
        <p>Eine vollständige Aufnahme bestätigt keine fehlende Producer-Autorität. Historische Ergebnisse und Trust bleiben unverändert. Kein vollständiger Schutz gegen Datenbank-Rollback und keine fachliche Abnahme.</p>
      </section>;
    }
    const result = joinedResult(job);
    if (!result) return <p>Der abgeschlossene Nachweis bleibt über die geprüfte Referenzauswahl verfügbar. Eine erfolgreiche Ausführung ist keine Governance-Freigabe.</p>;
    const value = validateLinkedAssurance(result.linked_assurance);
    return <>
      {canRead && !job.recovery && ((job.kind === 'verify_evidence' && job.payload?.profile === joinedStandaloneProfile) ||
        (job.kind === 'assess_measured' && job.payload?.profile === joinedMeasuredProfile)) &&
        value.profile === 'axiom-native-linked-assurance-v2' &&
        <AssuranceRun key={job.id} job={job} repository={repository} linked={value} scope={scope} />}
      <LinkedAssuranceView value={value} />
      <p>Die technische Bewertung bleibt im ursprünglichen Bewertungsauftrag erhalten. Der Bericht bewahrt technische Werte, Trust und diese Nachweisdimensionen getrennt.</p>
      {canOperate && <Button type="button" size="sm" disabled={busy} onClick={() => {
        if (pending.current) return; pending.current = true; setBusy(true); setFailure('');
        if (!request.current) request.current = crypto.randomUUID();
        void onSubmit('prepare_proposal', { evaluation_job_id: job.id, export_profile: joinedReportProfile }, request.current)
          .catch(reason => { if (mounted.current) setFailure(message(reason)); })
          .finally(() => { pending.current = false; if (mounted.current) setBusy(false); });
      }}>Verknüpften Bericht erstellen</Button>}
      {failure && <InlineNotification kind="warning" title="Bericht nicht bestätigt" subtitle={failure} hideCloseButton />}
    </>;
  } catch {
    return <InlineNotification kind="warning" title="Nachweisergebnis nicht verfügbar" subtitle="Die begrenzte Ergebnisprojektion konnte nicht geprüft werden. Rohdaten werden nicht angezeigt." hideCloseButton />;
  }
}

export function JoinedHistoryView({ repository, session, scope }: { repository: string; session: RuntimeSession; scope?: SessionScope }) {
  const [page, setPage] = useState<NativeManualJoinedHistory | null>(null);
  const [failure, setFailure] = useState(''), [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => { setPage(null); setFailure(''); setLoading(false); return () => request.current?.abort(); }, [repository, session.subject, session.service_identity, session.csrf]);
  const load = (cursor: string | null) => {
    request.current?.abort(); const controller = new AbortController(); request.current = controller; setLoading(true); setFailure('');
    void runtimeApi.nativeManualJoinedResults(repository, cursor, controller.signal).then(value => {
      if (!controller.signal.aborted && (!scope || scope.isCurrent())) setPage(value);
    }).catch(reason => {
      if (!controller.signal.aborted && (!scope || scope.isCurrent())) {
        if (reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized(); setPage(null); setFailure(message(reason));
      }
    }).finally(() => { if (!controller.signal.aborted && (!scope || scope.isCurrent())) setLoading(false); });
  };
  return <section aria-label="Verlauf verknüpfter Bewertungen"><h3>Verlauf verknüpfter Bewertungen</h3>
    <Button type="button" size="sm" kind="tertiary" disabled={loading} onClick={() => load(null)}>Aufgenommene verknüpfte Bewertungen laden</Button>
    {page?.next_cursor && <Button type="button" size="sm" kind="ghost" disabled={loading} onClick={() => load(page.next_cursor)}>Weitere verknüpfte Bewertungen</Button>}
    {loading && <p role="status">Aufgezeichnete Bewertungen werden geprüft …</p>}
    {failure && <InlineNotification kind="warning" title="Verknüpfter Verlauf nicht verfügbar" subtitle={failure} hideCloseButton />}
    {page && !page.entries.length && <p>Keine aufgenommenen verknüpften Bewertungen auf dieser Seite.</p>}
    {page?.entries.map(entry => <article key={entry.record_reference.id + ':' + (entry.conflict_reference?.id ?? '')}>
      <h4>{entry.source_kind === 'verify_evidence' ? 'Einzelbelege' : entry.source_kind === 'assess_measured' ? 'Messbewertung' : 'Konsolidierte Staging-Bewertung'}</h4>
      <p>Aufgezeichneter Eintrag: <strong>{entry.entry_kind === 'conflict' ? 'Konflikt' : 'Manuelle Aufnahme'}</strong>.</p>
      {entry.conflict_reference && <p>Eigener Konfliktnachweis: <code>{entry.conflict_reference.id}</code>. Der Konflikt verändert weder die ursprünglichen technischen Werte noch den aufgezeichneten Trust.</p>}
      <p>Originalbewertung: <code>{entry.source_parent_job_id}</code> · Bericht: <code>{entry.source_report_job_id}</code></p>
      <p>Bericht aufgezeichnet: {entry.recorded_report_at} · Aufnahme: {entry.recorded_intake_at}</p>
      <p>Damals aufgezeichneter Trust: <strong>{entry.recorded_projection.evidence_trust}</strong>. Keine erneuerte Frische oder neue Producer-Bestätigung.</p>
      <table aria-label="Aufgezeichnete technische Werte"><thead><tr><th>Prüfumfang</th><th>Technisches Ergebnis</th></tr></thead><tbody>
        {entry.recorded_projection.technical_summary.map(row => <tr key={row.id}><td>{row.id}</td><td>{assuranceRating(row.rating)}</td></tr>)}</tbody></table>
      <LinkedAssuranceView value={entry.recorded_projection.linked_assurance} />
      <p>Eigene Aufnahme: <code>{entry.record_reference.id}</code>. Kein offizielles aktuelles Ergebnis und keine fachliche Abnahme.</p>
    </article>)}
  </section>;
}

export function JoinedReportIntakeForm({ repository, canOperate, guard, onSubmit }: {
  repository: string; canOperate: boolean; guard: AssuranceGuard;
  onSubmit: (kind: RuntimeJobKind, payload: Record<string, unknown>, key: string) => Promise<void>;
}) {
  const [report, setReport] = useState<AssuranceReference | null>(null);
  const [busy, setBusy] = useState(false), [failure, setFailure] = useState('');
  const pending = useRef(false), mounted = useRef(true), request = useRef({ signature: '', key: '' });
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  return <form aria-label="Verknüpften Bericht aufnehmen" onSubmit={event => {
    event.preventDefault(); if (!canOperate || !report || busy || pending.current) return;
    const payload = { profile: joinedManualProfile, report_job_id: report.job_id }; const signature = JSON.stringify(payload);
    if (signature !== request.current.signature) request.current = { signature, key: crypto.randomUUID() };
    pending.current = true; setBusy(true); setFailure('');
    void onSubmit('intake_native_result', payload, request.current.key).catch(reason => { if (mounted.current) setFailure(message(reason)); })
      .finally(() => { pending.current = false; if (mounted.current) setBusy(false); });
  }}>
    <h3>Verknüpften Bericht aufnehmen</h3>
    <AssuranceReferencePicker label="Abgeschlossener verknüpfter Bericht" repository={repository} kind="prepare_proposal" profiles={[joinedReportProfile]}
      value={report} onChange={setReport} disabled={busy || !canOperate}
      loadPage={(cursor, signal) => guard(runtimeApi.assuranceReferences(repository, 'prepare_proposal', cursor, signal), signal)}
      loadOne={(id, signal) => guard(runtimeApi.assuranceReference(repository, id, 'prepare_proposal', signal), signal)} />
    <p>Die Aufnahme bewahrt Originalwerte und Nachweisbezüge. Sie erneuert keine Frische und erteilt keine Governance-Freigabe.</p>
    {failure && <InlineNotification kind="warning" title="Aufnahme nicht bestätigt" subtitle={failure} hideCloseButton />}
    <Button type="submit" disabled={!canOperate || !report || busy}>Verknüpften Bericht aufnehmen</Button>
  </form>;
}

export function RuntimeView({ scope, logout }: { scope?: SessionScope; logout?: () => void } = {}) {
  const [session, setSession] = useState<RuntimeSession | null>(null);
  const [repositories, setRepositories] = useState<RuntimeRepository[]>([]);
  const [selected, setSelected] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const roles = session?.repository_roles[selected] || [];
  const selectedRepo = repositories.find(repo => repositoryIdentity(repo) === selected);
  const canRead = roles.some(role => ['viewer', 'operator', 'reviewer'].includes(role));

  useEffect(() => {
    let active = true;
    setLoading(true); setError('');
    runtimeApi.session().then(async value => {
      const data = await runtimeApi.repositories();
      if (active && (!scope || scope.isCurrent())) {
        setSession(value);
        setRepositories(data.repositories);
        setSelected(previous => {
          if (!previous) return repositoryIdentity(data.repositories[0] || {});
          return data.repositories.some(repo => repositoryIdentity(repo) === previous) ? previous : '';
        });
      }
    }).catch(reason => { if (active && (!scope || scope.isCurrent())) { if (reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized(); setError(message(reason)); setSession(null); } }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [refresh]);

  async function action(run: () => Promise<unknown>) {
    setBusy(true); setError('');
    try { await run(); setRefresh(value => value + 1); } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }

  return <section className="runtime-workspace" aria-labelledby="runtime-title">
    <div className="section-heading"><div><span className="eyebrow">Geschützter Runtime-Zugriff · gespeicherte Beobachtungen</span><h2 id="runtime-title">Aufträge und Evidenz</h2></div>
      {session && <Button kind="ghost" onClick={() => logout ? logout() : action(async () => { await runtimeApi.logout(session.csrf); setSession(null); })}>Abmelden</Button>}</div>
    <p>Aufträge werden serverseitig ausgeführt und mit ihren tatsächlichen Zuständen angezeigt. Ein abgeschlossener Auftrag ist keine Governance- oder Produktionsfreigabe.</p>
    {loading && <p role="status">Runtime wird geprüft …</p>}
    {error && <InlineNotification kind="warning" title="Vorgang nicht bestätigt" subtitle={error} hideCloseButton />}
    {!loading && !session && <div className="runtime-actions"><a className="runtime-login" href="/api/runtime/v1/auth/login">Mit Unternehmensidentität anmelden</a><Button kind="tertiary" onClick={() => setRefresh(value => value + 1)}>Erneut prüfen</Button></div>}
    {session && <>
      {repositories.length > 0 && repositories.every(repo => session.repository_roles[repositoryIdentity(repo)]?.includes('operator')) && <PackageUpdateView session={session} scope={scope} />}
      <label className="runtime-field">Repository<select value={selected} disabled={busy} onChange={event => { setError(''); setSelected(event.target.value); }}><option value="">Repository auswählen</option>{repositories.map(repo => <option key={repositoryIdentity(repo)} value={repositoryIdentity(repo)}>{repo.display_name || repo.path || repositoryIdentity(repo)} · {repo.provider}</option>)}</select></label>
      {!repositories.length && <p role="status">Für diese Identität sind keine Repositories freigegeben.</p>}
      {selected && selectedRepo && canRead && (!scope || scope.isCurrent()) &&
        <RepositoryWorkspace key={JSON.stringify([selected, session.subject, session.service_identity, session.csrf, roles])}
          session={session} selectedRepo={selectedRepo} scope={scope} busy={busy} setBusy={setBusy}
          error={error} setError={setError} action={action} refresh={refresh} setRefresh={setRefresh} />}
    </>}
  </section>;
}

// Remount the complete workspace on repository or identity changes. This also
// clears files, staged upload references and form inputs before the first render.
function RepositoryWorkspace({ session, selectedRepo, scope, busy, setBusy, error, setError, action, refresh, setRefresh }: {
  session: RuntimeSession; selectedRepo: RuntimeRepository; scope?: SessionScope;
  busy: boolean; setBusy: (busy: boolean) => void; error: string; setError: (message: string) => void;
  action: (run: () => Promise<unknown>) => Promise<void>;
  refresh: number; setRefresh: React.Dispatch<React.SetStateAction<number>>;
}) {
  const selected = repositoryIdentity(selectedRepo);
  const roles = session.repository_roles[selected] || [];
  const [jobs, setJobs] = useState<RuntimeJob[]>([]);
  const [evidence, setEvidence] = useState<Record<string, unknown>[]>([]);
  const [history, setHistory] = useState<{ job: string; events: Record<string, unknown>[] } | null>(null);
  const historyTrigger = useRef<HTMLButtonElement | null>(null);
  const historyTitle = useRef<HTMLHeadingElement | null>(null);
  const historyJob = history && !error && jobs.find(job => job.id === history.job && job.repository_id === selected);
  useEffect(() => { if (history) historyTitle.current?.focus(); }, [history]);
  function closeHistory() {
    setHistory(null);
    historyTrigger.current?.focus();
  }
  const [kind, setKind] = useState<RuntimeJobKind>('intake_evidence');
  const [reference, setReference] = useState('');
  const [intakeProfile, setIntakeProfile] = useState<typeof nativeManualProfile | typeof nativeManualDomainProfile | typeof nativeManualMeasuredProfile>(nativeManualProfile);
  const [manualHistoryProfile, setManualHistoryProfile] = useState<typeof nativeManualProfile | typeof nativeManualDomainProfile | typeof nativeManualMeasuredProfile>(nativeManualProfile);
  const [subjectEvidenceId, setSubjectEvidenceId] = useState('');
  const [ciAttempt, setCiAttempt] = useState('1');
  const [ciRevision, setCiRevision] = useState('');
  const [ciJobId, setCiJobId] = useState('');
  const [ciArtifactId, setCiArtifactId] = useState('');
  const [sourceId, setSourceId] = useState('');
  const [sourceVersion, setSourceVersion] = useState('');
  const [newSourceJob, setNewSourceJob] = useState('');
  const [format, setFormat] = useState('markdown');
  const [description, setDescription] = useState('');
  const [reportType, setReportType] = useState<'legacy' | 'native' | 'domain'>('legacy');
  const [file, setFile] = useState<File | null>(null);
  const [uploadKey, setUploadKey] = useState('');
  const [resumeOriginal, setResumeOriginal] = useState(false);
  const [recoveredOriginals, setRecoveredOriginals] = useState<Record<string, unknown>[]>([]);
  const [scmPath, setScmPath] = useState('quality/traceability.json');
  const stagedUpload = useRef<{ file: File; repository: string; subject: string; key: string; facts: Record<string, unknown> } | null>(null);
  const requestKey = useRef({ signature: '', key: '' });
  const canOperate = roles.includes('operator');
  const canReview = roles.includes('reviewer') && !session.service_identity;

  useEffect(() => {
    setJobs([]); setEvidence([]); setHistory(null);
    let active = true;
    let pending = false;
    async function load() {
      if (pending) return;
      pending = true;
      try {
        const [j, e] = await Promise.all([runtimeApi.jobs(selected), runtimeApi.evidence(selected)]);
        if (!active || (scope && !scope.isCurrent())) return;
        const jobs = j.jobs.filter(job => job?.repository_id === selected);
        const evidence = e.evidence.filter(item => item?.repository_id === selected);
        setJobs(jobs); setEvidence(evidence);
        setHistory(previous => previous && jobs.some(job => job.id === previous.job) ? previous : null);
      } catch (reason) {
        if (!active || (scope && !scope.isCurrent())) return;
        setJobs([]); setEvidence([]); setHistory(null);
        if (reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized();
        setError(message(reason));
      } finally { pending = false; }
    }
    void load();
    const timer = window.setInterval(() => { void load(); }, 4000);
    return () => { active = false; window.clearInterval(timer); };
  }, [session, selected, refresh]);

  async function openHistory(job: RuntimeJob, trigger: HTMLButtonElement) {
    if (job.repository_id !== selected) return;
    historyTrigger.current = trigger;
    setHistory(null); setBusy(true); setError('');
    try {
      const result = await runtimeApi.events(job.id);
      if (!scope || scope.isCurrent()) setHistory({ job: job.id, events: result.events });
    } catch (reason) {
      if (scope && !scope.isCurrent()) return;
      if (reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized();
      setError(message(reason));
    } finally { setBusy(false); }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      let payload: Record<string, unknown>;
      if (kind === 'import_original') {
        if (!uploadKey.trim()) throw new Error('Bitte eine Uploadkennung eingeben.');
        let facts: Record<string, unknown>;
        if (resumeOriginal) {
          const found = recoveredOriginals.find(value => value.staged_id === reference);
          if (!found) throw new Error('Bitte den gespeicherten Upload suchen und auswählen.');
          facts = found;
        } else {
          if (!file) throw new Error('Bitte eine Originaldatei auswählen.');
          const cached = stagedUpload.current;
          if (cached?.file === file && cached.repository === selected && cached.subject === session.subject && cached.key === uploadKey) facts = cached.facts;
          else {
            facts = (await runtimeApi.stageOriginal(selected, file, session.csrf, uploadKey)).staged_facts;
            stagedUpload.current = { file, repository: selected, subject: session.subject, key: uploadKey, facts };
          }
        }
        payload = { staged_facts: facts };
      } else if (kind === 'assess_measured' || kind === 'assess_consolidated') {
        if (!file || file.size > 1024 * 1024) throw new Error('Bitte einen Bewertungsauftrag bis 1 MiB auswählen.');
        const value: unknown = JSON.parse(await file.text());
        if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Der Bewertungsauftrag muss ein JSON-Objekt mit Originalbezügen sein.');
        payload = value as Record<string, unknown>;
      } else if (kind === 'capture_scm_source') payload = { commit: ciRevision, path: scmPath };
      else if (kind === 'intake_evidence' || kind === 'intake_source') {
        if (!file) throw new Error('Bitte eine Datei auswählen.');
        payload = kind === 'intake_evidence' ? { content_base64: await fileBase64(file), metadata: {} }
          : { content_base64: await fileBase64(file), source_id: sourceId, format, source_path: file.name, ...(sourceVersion ? { version: sourceVersion } : {}) };
      } else if (kind === 'verify_evidence') payload = { profile: 'vulnerability-scan-v1', scan_evidence_id: reference, subject_evidence_id: subjectEvidenceId, revision: ciRevision };
      else if (kind === 'compare_sources') payload = { old_source_job_id: reference, new_source_job_id: newSourceJob };
      else if (kind === 'evaluate' || kind === 'assess_evidence') payload = { evidence_id: reference };
      else if (kind === 'intake_native_result') payload = { profile: intakeProfile, report_job_id: reference };
      else if (kind === 'prepare_proposal') payload = reportType === 'legacy' ? { evaluation_job_id: reference, description } : { evaluation_job_id: reference, export_profile: reportType === 'domain' ? domainReportProfile : nativeReportProfile };
      else if (kind === 'inspect_ci' || kind === 'catalog_ci' || kind === 'collect_ci' || kind === 'capture_ci_facts' || kind === 'collect_ci_originals') {
        payload = { run_id: reference, attempt: Number(ciAttempt), revision: ciRevision };
        if (kind === 'collect_ci' || kind === 'collect_ci_originals') Object.assign(payload, { job_id: ciJobId, artifact_id: ciArtifactId });
      }
      else payload = { proposal_job_id: reference };
      const signature = JSON.stringify({ kind, repository: selected, payload });
      if (kind === 'import_original') requestKey.current = { signature, key: uploadKey };
      else if (requestKey.current.signature !== signature) requestKey.current = { signature, key: crypto.randomUUID() };
      const response = await runtimeApi.submit(kind, selected, payload, session.csrf, requestKey.current.key);
      if (scope && !scope.isCurrent()) return;
      const job = response.job;
      if (job.repository_id === selected) setJobs(previous => [job, ...previous.filter(row => row.id !== job.id)]);
      setRefresh(value => value + 1);
    } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }

  async function downloadReport(job: RuntimeJob, name: RuntimeReportArtifact) {
    await action(async () => {
      const content = await runtimeApi.reportArtifact(job.id, name);
      if (scope && !scope.isCurrent()) return;
      const url = URL.createObjectURL(content); const link = document.createElement('a');
      link.href = url; link.download = `${job.id}-${name}`; document.body.appendChild(link);
      try { link.click(); } finally { link.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 0); }
    });
  }

  const hasLifecycle = !session.service_identity && selectedRepo.path === 'synthetic/governance-lifecycle';
  return <>
    <nav className="runtime-jump" aria-label="Im gewählten Repository">
      <button type="button" onClick={() => document.getElementById('recent-jobs')?.focus()}>Zum Auftragsbestand</button>
      {hasLifecycle && <button type="button" onClick={() => document.getElementById('recorded-findings')?.focus()}>Zu den Befundverläufen</button>}
      <button type="button" onClick={() => document.getElementById('stored-evidence')?.focus()}>Zu den Nachweisen</button>
    </nav>
    {selectedRepo?.github_reviews === true && selectedRepo.provider === 'github'
      && selectedRepo.instance === 'https://github.com' && roles.some(role => ['viewer', 'operator', 'reviewer'].includes(role))
      && <GitHubReviews key={JSON.stringify([selected, session.subject, session.service_identity, session.csrf])}
        repository={selected} path={selectedRepo.path} scope={scope} />}
    {canOperate && <form className="runtime-form" onSubmit={submit}>
      <h3>Auftrag vorbereiten</h3>
      <label className="runtime-field">Vorgang<select value={kind} onChange={event => { setKind(event.target.value as RuntimeJobKind); setReference(''); }}>{Object.entries(runtimeJobLabels).filter(([id]) => id !== 'record_source_review' && id !== 'verify_assurance_proof' && id !== 'capture_assurance_history').map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
      {kind === 'intake_source' && <><label className="runtime-field">Quellenkennung<input required value={sourceId} onChange={event => setSourceId(event.target.value)} /></label><label className="runtime-field">Version<input value={sourceVersion} onChange={event => setSourceVersion(event.target.value)} /></label><label className="runtime-field">Quellenformat<select value={format} onChange={event => setFormat(event.target.value)}><option value="markdown">Markdown</option><option value="text">Text</option><option value="docx">Word</option><option value="pdf">PDF</option></select></label></>}
      {kind === 'import_original' && <>
        <label className="runtime-field">Uploadkennung<input required value={uploadKey} maxLength={128} onChange={event => { setUploadKey(event.target.value); setRecoveredOriginals([]); setReference(''); }} /></label>
        <label className="runtime-field"><input type="checkbox" checked={resumeOriginal} onChange={event => { setResumeOriginal(event.target.checked); setReference(''); }} />Gespeicherten Upload fortsetzen</label>
        {resumeOriginal ? <>
          <Button type="button" kind="tertiary" disabled={busy || !uploadKey.trim()} onClick={() => action(async () => {
            setRecoveredOriginals((await runtimeApi.recoverOriginals(selected, session.csrf, uploadKey)).staged_inputs);
            setReference('');
          })}>Upload suchen</Button>
          <label className="runtime-field">Gespeichertes Original<select required value={reference} onChange={event => setReference(event.target.value)}><option value="">Original auswählen</option>{recoveredOriginals.map(value => <option key={String(value.staged_id)} value={String(value.staged_id)}>{String(value.staged_id)} · {String(value.size_bytes)} Bytes</option>)}</select></label>
        </> : <label className="runtime-field">Originaldatei<input type="file" required onChange={event => { setFile(event.target.files?.[0] || null); setUploadKey(crypto.randomUUID()); stagedUpload.current = null; }} /></label>}
        <p>Die Uploadkennung ermöglicht die Fortsetzung nach einem Verbindungsabbruch. Die Aufnahme bewahrt das Original; sie erteilt keine fachliche Freigabe.</p>
      </>}
      {(kind === 'intake_source' || kind === 'intake_evidence' || kind === 'assess_measured' || kind === 'assess_consolidated') ? <label className="runtime-field">{kind === 'intake_evidence' ? 'Evidenzpaket (JSON)' : (kind === 'assess_measured' || kind === 'assess_consolidated') ? 'Bewertungsauftrag mit Originalbezügen (JSON)' : 'Quelldatei'}<input key={kind + '-file'} type="file" required accept={kind === 'intake_source' ? '.md,.markdown,.txt,.docx,.pdf' : '.json,application/json'} onChange={event => setFile(event.target.files?.[0] || null)} /></label>
        : !['import_original', 'capture_scm_source'].includes(kind) && <label className="runtime-field">{['inspect_ci', 'catalog_ci', 'collect_ci', 'capture_ci_facts', 'collect_ci_originals'].includes(kind) ? 'CI-Laufkennung' : ['evaluate', 'assess_evidence'].includes(kind) ? 'Evidenzkennung' : kind === 'verify_evidence' ? 'Scanner-Evidenzkennung' : kind === 'compare_sources' ? 'Auftragskennung der bisherigen Quelle' : kind === 'intake_native_result' ? (intakeProfile === nativeManualProfile ? 'Kennung des abgeschlossenen L1-Bewertungsberichts' : intakeProfile === nativeManualMeasuredProfile ? 'Kennung des abgeschlossenen Mess-/konsolidierten Berichts' : 'Kennung des abgeschlossenen DevSecOps-/Architekturberichts') : kind === 'prepare_proposal' ? 'Kennung des Bewertungsauftrags' : 'Kennung des Maßnahmenvorschlags'}<input key={kind + '-reference'} required value={reference} onChange={event => setReference(event.target.value)} /></label>}
      {kind === 'capture_scm_source' && <><label className="runtime-field">Exakte Commit-Revision<input required pattern="[a-f0-9]{40}|[a-f0-9]{64}" value={ciRevision} onChange={event => setCiRevision(event.target.value)} /></label><label className="runtime-field">Pfad im Repository<input required value={scmPath} onChange={event => setScmPath(event.target.value)} /></label></>}
      {kind === 'assess_measured' && <p>Der Auftrag verbindet die bewahrten Originale mit CI-Lauffakten und der exakten Repository-Quelle. Fehlende Herkunfts-, Laufzeit- und Freigabenachweise bleiben sichtbar.</p>}
      {kind === 'assess_consolidated' && <p>Der Auftrag ergänzt eine vorhandene Messbewertung mit den bewahrten Staging-Belegen. Die ursprüngliche Bewertung bleibt erhalten; technische Ergebnisse und fehlende Herkunfts-, Laufzeit- oder Freigabenachweise werden getrennt ausgewiesen.</p>}
      {['inspect_ci', 'catalog_ci', 'collect_ci', 'capture_ci_facts', 'collect_ci_originals'].includes(kind) && <><label className="runtime-field">Laufversuch<input type="number" min="1" step="1" required value={ciAttempt} onChange={event => setCiAttempt(event.target.value)} /></label>
        <label className="runtime-field">Erwartete Commit-Revision<input required pattern="[a-f0-9]{40}|[a-f0-9]{64}" value={ciRevision} onChange={event => setCiRevision(event.target.value)} /></label>
        <p>Der Anbieterstatus wird für genau diesen Lauf, Versuch und Commit gelesen. Er ist keine Governance-Bewertung. GitLab-Pipelines verwenden Versuch 1; ein Job-Retry ist kein neuer Pipeline-Versuch.</p></>}
      {(kind === 'collect_ci' || kind === 'collect_ci_originals') && <><label className="runtime-field">Jobkennung aus dem CI-Katalog<input required value={ciJobId} onChange={event => setCiJobId(event.target.value)} /></label>
        <label className="runtime-field">Artefaktkennung aus dem CI-Katalog<input required value={ciArtifactId} onChange={event => setCiArtifactId(event.target.value)} /></label>
        <p>Zuerst Jobs und Artefakte anzeigen. Das Archiv und seine geprüften Dateien erhalten Evidenzkennungen. Bei GitHub bleibt die Zuordnung des Artefakts zu Job und Versuch unbestätigt; die Aufnahme erteilt keine Herkunfts- oder Governance-Freigabe.</p></>}
      {kind === 'compare_sources' && <><label className="runtime-field">Auftragskennung der neuen Quelle<input required value={newSourceJob} onChange={event => setNewSourceJob(event.target.value)} /></label><p>Beide aufgenommenen Originaldateien bleiben erhalten. Explizite Anforderungen werden verglichen; eine Empfehlung erteilt keine Quellenfreigabe.</p></>}
      {kind === 'verify_evidence' && <><label className="runtime-field">Evidenzkennung des geprüften Artefakts<input required value={subjectEvidenceId} onChange={event => setSubjectEvidenceId(event.target.value)} /></label><label className="runtime-field">Deklarierte getestete Commit-Revision<input required pattern="[a-f0-9]{40}|[a-f0-9]{64}" value={ciRevision} onChange={event => setCiRevision(event.target.value)} /></label><p>Scannerbericht und Artefakt werden aus ihren Originalbelegen geladen. Prüfsummen, Findings und Zeitangaben werden geprüft. Eine lokale Paarung belegt weder Scannerherkunft noch die tatsächliche Prüfung dieses Artefakts. Die fachliche Governance-Bewertung bleibt ein eigener Schritt.</p></>}
      {kind === 'assess_evidence' && <p>Die Evidenzdatei enthält Domain, Profil, Repository, Revision und Bewertungsinput. Freigegebenes L1-Paket und aktuelles Repository-Modell werden getrennt ausgewiesen. Fehlende Nachweise bleiben sichtbar; eine Bewertung ist keine Freigabe.</p>}
      {kind === 'intake_native_result' && <>
        <label className="runtime-field">Bewertungsumfang<select aria-label="Bewertungsumfang der Aufnahme" value={intakeProfile} onChange={event => setIntakeProfile(event.target.value as typeof intakeProfile)}>
          <option value={nativeManualProfile}>Freigegebene DevSecOps-L1-Bewertung</option><option value={nativeManualDomainProfile}>DevSecOps-Arbeitsmodell oder Architektur</option><option value={nativeManualMeasuredProfile}>Gemessene oder konsolidierte L1-Bewertung</option>
        </select></label>
        {intakeProfile === nativeManualProfile
          ? <p>Aufnahme eines abgeschlossenen nativen DevSecOps-Berichts zur freigegebenen L1-Baseline mit 16 Kontrollen. Das ursprüngliche Ergebnis bleibt erhalten. Der Auftrag erteilt keine Governance-Freigabe.</p>
          : intakeProfile === nativeManualMeasuredProfile
            ? <p>Aufnahme eines abgeschlossenen Mess- oder konsolidierten L1-/Staging-Berichts mit 16 technischen Ergebnissen und 16 Nachweisbewertungen. Die aufgezeichneten Werte bleiben erhalten. Die Aufnahme erneuert weder Frische noch Herkunft und erteilt keine Governance-Freigabe.</p>
            : <p>Aufnahme eines abgeschlossenen Berichts mit 46 Kontrollen des Arbeitsmodells oder vier Architekturgates. Die ursprünglichen Regeln, Hinweise und Anforderungsmarker bleiben erhalten. Die Aufnahme erteilt keine Governance-Freigabe.</p>}
      </>}
      {kind === 'prepare_proposal' && <>
        <label className="runtime-field">Berichtsart<select value={reportType} onChange={event => setReportType(event.target.value as 'legacy' | 'native' | 'domain')}>
          <option value="legacy">Bestehender Bewertungsvorschlag</option><option value="native">Vollständiger nativer L1-Messbericht</option><option value="domain">Vollständiger DevSecOps-/Architekturbericht</option>
        </select></label>
        {reportType !== 'legacy' ? <p>{reportType === 'domain' ? 'Verwendet eine abgeschlossene allgemeine DevSecOps- oder Architekturbewertung mit dem dort ausgewählten L1- oder Repository-Modell.' : 'Verwendet eine abgeschlossene Mess- oder Consolidated-Bewertung.'} Erstellt den vollständigen geschützten Bericht und einen begrenzten öffentlichen Vorschlag. Die Veröffentlichung benötigt eine eigene Planfreigabe. Bewertung und Bericht erteilen keine fachliche Abnahme.</p>
          : <label className="runtime-field">Maßnahmenbeschreibung<textarea required value={description} onChange={event => setDescription(event.target.value)} /></label>}
      </>}
      {kind === 'apply_proposal' && <p>Die Ausführung benötigt eine gesonderte Freigabe des konkreten Plans. Nicht verfügbare Ausführungsadapter werden ausdrücklich abgewiesen.</p>}
      <Button type="submit" disabled={busy}>Auftrag anlegen</Button>
    </form>}
    <AssuranceWorkspace key={`assurance:${selected}:${session.subject}:${session.service_identity}:${session.csrf}`} repository={selected} session={session} scope={scope} onQueued={() => setRefresh(value => value + 1)} />
    <section><h3 id="recent-jobs" tabIndex={-1}>Letzte Aufträge</h3>{!jobs.length && <p role="status">Keine Aufträge erfasst.</p>}
      <div className="runtime-job-list">{jobs.map(job => <article key={job.id} className="runtime-job"><div><strong>{runtimeJobLabels[job.kind as RuntimeJobKind] || job.kind}</strong><p role="status">{jobStateLabel(job.state)}</p>{job.recovery && <p role="status">{recoveryStateLabel(job.recovery)}</p>}<code>{job.id}</code></div>
        <AssessmentLineage job={job} repository={selected} session={session} scope={scope} />
        {!error && selectedRepo?.path && (!scope || scope.isCurrent()) &&
          <ArchitectureFindings job={job} repository={selected} path={selectedRepo.path} session={session} />}
        {job.error && <p>Fehlercode: <code>{job.error}</code></p>}
        <div className="runtime-actions">
          <Button kind="ghost" size="sm" disabled={busy} aria-expanded={!!historyJob && historyJob.id === job.id}
            onClick={event => openHistory(job, event.currentTarget)}>Verlauf öffnen</Button>
          {canOperate && ['queued', 'running', 'awaiting_approval'].includes(job.state) && <Button kind="danger--ghost" size="sm" disabled={busy} onClick={() => action(() => runtimeApi.cancel(job.id, session.csrf))}>Abbruch anfordern</Button>}
          {canReview && job.kind === 'apply_proposal' && ['queued', 'running'].includes(job.state) && <Button kind="danger--ghost" size="sm" disabled={busy} onClick={() => action(() => runtimeApi.revoke(job.id, session.csrf))}>Freigabe widerrufen</Button>}
        </div>
        {job.kind === 'apply_proposal' && <ProposalPlanReview job={job} session={session} canReview={canReview && canReviewRecoveredJob(job)} busy={busy} onApprove={digest => { void action(() => runtimeApi.approve(job.id, digest, session.csrf)); }} />}
        {canOperate && job.kind === 'assess_measured' && <MeasuredCaseView job={job} repository={selectedRepo} session={session} scope={scope} />}
        {job.kind === 'record_source_review' && job.state === 'succeeded' && job.repository_id === selected && <SourceCaseView job={job} jobs={jobs} session={session} scope={scope} />}
        {job.kind === 'compare_sources' && job.state === 'succeeded' && <SourceComparisonReview key={job.id} job={job} canReview={canReview} busy={busy} onSubmit={(payload, key) => action(async () => { await runtimeApi.submit('record_source_review', selected, payload, session.csrf, key); })} />}
        {hasNativeReport(job) && <section aria-label="Geschützte Bewertungsberichte"><NativeResultView job={job} session={session} scope={scope} /><p>Vollständige interne Bewertung. Die öffentlichen Vorschlagsdateien enthalten eine begrenzte Projektion.</p>
          <div className="runtime-actions"><Button kind="tertiary" size="sm" disabled={busy} onClick={() => void downloadReport(job, 'report.md')}>Vollständigen Bericht herunterladen</Button>
            <Button kind="tertiary" size="sm" disabled={busy} onClick={() => void downloadReport(job, 'assessment.json')}>Vollständige Bewertung als JSON herunterladen</Button></div>
        </section>}
        {job.result && privateAssuranceResult(job)
          ? <AssuranceJobResult key={`${selected}:${session.subject}:${session.service_identity}:${session.csrf}:${job.id}`} job={job} repository={selected} canOperate={canOperate}
            scope={scope} canRead={!error && roles.some(role => ['viewer', 'operator', 'reviewer'].includes(role))}
            onSubmit={async (kind, payload, key) => { if (scope && !scope.isCurrent()) return; await runtimeApi.submit(kind, selected, payload, session.csrf, key); if (!scope || scope.isCurrent()) setRefresh(value => value + 1); }} />
          : job.result && <details><summary>Ergebnis und Nachweisbezüge</summary><pre>{JSON.stringify(job.result, null, 2)}</pre></details>}
      </article>)}</div>
    </section>
    <label className="runtime-field">Bewertungsumfang im Verlauf<select aria-label="Bewertungsumfang im Verlauf" value={manualHistoryProfile} onChange={event => setManualHistoryProfile(event.target.value as typeof manualHistoryProfile)}>
      <option value={nativeManualProfile}>Freigegebene DevSecOps-L1-Bewertungen</option><option value={nativeManualDomainProfile}>DevSecOps-Arbeitsmodell und Architektur</option><option value={nativeManualMeasuredProfile}>Gemessene und konsolidierte L1-Bewertungen</option>
    </select></label>
    {manualHistoryProfile === nativeManualMeasuredProfile
      ? <NativeManualMeasuredResultView repository={selected} session={session} scope={scope} />
      : <NativeManualResultView repository={selected} session={session} scope={scope} profile={manualHistoryProfile} />}
    <JoinedHistoryView key={`joined-history:${selected}:${session.subject}:${session.service_identity}:${session.csrf}`} repository={selected} session={session} scope={scope} />
    <ProposalReferencesView repository={selected} session={session} scope={scope} />
    {hasLifecycle && <div id="recorded-findings" tabIndex={-1}>
      <LifecycleView repository={selectedRepo} receipts={evidence} scope={scope} />
    </div>}
    <section><h3 id="stored-evidence" tabIndex={-1}>Aufgenommene Evidenz</h3>{!evidence.length ? <p>Keine Evidenz erfasst.</p> : <ul>{evidence.map((item, index) => <li key={String(item.id || index)}><details><summary>{String(item.id || item.evidence_id || `Nachweis ${index + 1}`)}</summary><pre>{JSON.stringify(item, null, 2)}</pre></details></li>)}</ul>}</section>
    {history && historyJob && <section className="history-panel" aria-labelledby="history-title"
      onKeyDown={event => { if (event.key === 'Escape') closeHistory(); }}>
      <div className="section-heading">
        <h3 id="history-title" ref={historyTitle} tabIndex={-1}>Auftragsverlauf</h3>
        <Button kind="ghost" size="sm" onClick={closeHistory}>Verlauf schließen</Button>
      </div>
      <ObservedHistory key={historyJob.id} job={historyJob} events={history.events} />
    </section>}
  </>;
}
