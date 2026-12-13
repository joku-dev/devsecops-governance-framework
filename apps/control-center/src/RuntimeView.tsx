import { PackageUpdateView } from './PackageUpdateView.tsx';
import { NativeManualResultView } from './NativeManualResultView.tsx';
import { nativeManualProfile } from './native-manual-result-types.ts';
import { nativeManualDomainProfile } from './native-manual-domain-result-types.ts';
import { nativeManualMeasuredProfile } from './native-manual-measured-result-types.ts';
import { NativeManualMeasuredResultView } from './NativeManualMeasuredResultView.tsx';
import { ProposalReferencesView } from './ProposalReferencesView.tsx';
import { SourceCaseView } from './SourceCaseView.tsx';
import { useEffect, useRef, useState } from 'react';
import { Button, InlineNotification } from '@carbon/react';
import type { SessionScope } from './session.ts';
import { fileBase64, RuntimeApiError, runtimeApi } from './runtime-api.ts';
import { canReviewRecoveredJob, hasNativeReport, nativeReportProfile, domainReportProfile, jobStateLabel, recoveryStateLabel, repositoryIdentity, runtimeJobLabels } from './runtime-types.ts';
import type { ProposalReview, RuntimeJob, RuntimeJobKind, RuntimeRepository, RuntimeSession, RuntimeReportArtifact } from './runtime-types.ts';
import { NativeResultView } from './NativeResultView.tsx';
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
  const sourceLabel = (binding: unknown) => {
    const source = (binding as { source?: { source_id?: string; version?: string } })?.source;
    return source ? `${source.source_id} · Version ${source.version || '(ohne Versionsangabe)'}` : '(nicht verfügbar)';
  };
  return <section aria-label="Quellenvergleich prüfen">
    <Button kind="tertiary" size="sm" disabled={busy} onClick={() => setOpened(value => !value)}>{opened ? 'Quellenvergleich schließen' : 'Quellenvergleich prüfen'}</Button>
    {opened && comparison && <>
      <p>Gespeicherter Vergleich beider Originale mit Version, Kennung, Fundstellen und SHA-512. Die Empfehlung benötigt eine vom Import und Vergleich getrennte berechtigte Identität. Die Quellenentscheidung durch den zuständigen Owner bleibt erforderlich.</p>
      <dl><dt>Bisherige Quelle</dt><dd>{sourceLabel(comparison.before)}</dd><dt>Neue Quelle</dt><dd>{sourceLabel(comparison.after)}</dd></dl>
      <table><caption>Explizite Anforderungsänderungen</caption><thead><tr><th>Status</th><th>Bisher</th><th>Neu</th></tr></thead><tbody>{deltas.map((delta, index) => {
        const before = delta.target_requirement as { source_requirement_id?: string; statement?: string } | null;
        const after = delta.candidate_requirement as { source_requirement_id?: string; statement?: string } | null;
        return <tr key={index}><td>{String(delta.status)}</td><td>{before ? `${before.source_requirement_id}: ${before.statement}` : '—'}</td><td>{after ? `${after.source_requirement_id}: ${after.statement}` : '—'}</td></tr>;
      })}</tbody></table>
      <details><summary>Vollständiger Vergleich mit Originalbezügen</summary><pre aria-label="Gebundener Quellenvergleich">{JSON.stringify(comparison, null, 2)}</pre></details>
      {canReview && <form onSubmit={event => {
        event.preventDefault();
        if (typeof comparisonDigest !== 'string' || !rationale.trim()) return;
        const payload = { comparison_job_id: job.id, comparison_digest: comparisonDigest, decision, rationale };
        const signature = JSON.stringify(payload);
        if (request.current.signature !== signature) request.current = { signature, key: crypto.randomUUID() };
        void onSubmit(payload, request.current.key);
      }}>
        <label className="runtime-field">Review-Empfehlung<select value={decision} onChange={event => setDecision(event.target.value)}><option value="request_changes">Überarbeitung anfordern</option><option value="recommend_approval">Freigabe empfehlen</option><option value="reject_candidate">Kandidat ablehnen</option></select></label>
        <label className="runtime-field">Begründung<textarea required maxLength={16384} value={rationale} onChange={event => setRationale(event.target.value)} /></label>
        <Button type="submit" size="sm" disabled={busy || typeof comparisonDigest !== 'string' || !rationale.trim()}>Geprüfte Empfehlung dokumentieren</Button>
      </form>}
    </>}
  </section>;
}

export function RuntimeView({ scope, logout }: { scope?: SessionScope; logout?: () => void } = {}) {
  const [session, setSession] = useState<RuntimeSession | null>(null);
  const [repositories, setRepositories] = useState<RuntimeRepository[]>([]);
  const [selected, setSelected] = useState('');
  const [jobs, setJobs] = useState<RuntimeJob[]>([]);
  const [evidence, setEvidence] = useState<Record<string, unknown>[]>([]);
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
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [events, setEvents] = useState<Record<string, unknown>[] | null>(null);
  const [refresh, setRefresh] = useState(0);
  const requestKey = useRef({ signature: '', key: '' });
  const roles = session?.repository_roles[selected] || [];
  const canOperate = roles.includes('operator');
  const canReview = roles.includes('reviewer') && !session?.service_identity;

  useEffect(() => {
    let active = true;
    setLoading(true); setError('');
    runtimeApi.session().then(async value => {
      const data = await runtimeApi.repositories();
      if (active && (!scope || scope.isCurrent())) { setSession(value); setRepositories(data.repositories); setSelected(previous => previous || repositoryIdentity(data.repositories[0] || {})); }
    }).catch(reason => { if (active && (!scope || scope.isCurrent())) { if (reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized(); setError(message(reason)); setSession(null); } }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [refresh]);

  useEffect(() => {
    if (!session || !selected) { setJobs([]); setEvidence([]); return; }
    let active = true;
    setJobs([]); setEvidence([]); setEvents(null);
    const load = () => Promise.all([runtimeApi.jobs(selected), runtimeApi.evidence(selected)]).then(([j, e]) => {
      if (active && (!scope || scope.isCurrent())) { setJobs(j.jobs); setEvidence(e.evidence); }
    }).catch(reason => { if (active && (!scope || scope.isCurrent())) { if (reason instanceof RuntimeApiError && reason.status === 401) scope?.unauthorized(); setError(message(reason)); } });
    void load();
    const timer = window.setInterval(() => { void load(); }, 4000);
    return () => { active = false; window.clearInterval(timer); };
  }, [session, selected, refresh]);

  async function submit(event: React.FormEvent) {
    event.preventDefault(); if (!session || !selected) return;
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
      setJobs(previous => [response.job, ...previous.filter(job => job.id !== response.job.id)]);
      setRefresh(value => value + 1);
    } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }

  async function action(run: () => Promise<unknown>) {
    setBusy(true); setError('');
    try { await run(); setRefresh(value => value + 1); } catch (reason) { setError(message(reason)); }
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

  return <section className="runtime-workspace" aria-labelledby="runtime-title">
    <div className="section-heading"><div><span className="eyebrow">Geschützter Runtime-Zugriff</span><h2 id="runtime-title">Aufträge und Evidenz</h2></div>
      {session && <Button kind="ghost" onClick={() => logout ? logout() : action(async () => { await runtimeApi.logout(session.csrf); setSession(null); })}>Abmelden</Button>}</div>
    <p>Aufträge werden serverseitig ausgeführt und mit ihren tatsächlichen Zuständen angezeigt. Ein abgeschlossener Auftrag ist keine Governance- oder Produktionsfreigabe.</p>
    {loading && <p role="status">Runtime wird geprüft …</p>}
    {error && <InlineNotification kind="warning" title="Vorgang nicht bestätigt" subtitle={error} hideCloseButton />}
    {!loading && !session && <div className="runtime-actions"><a className="runtime-login" href="/api/runtime/v1/auth/login">Mit Unternehmensidentität anmelden</a><Button kind="tertiary" onClick={() => setRefresh(value => value + 1)}>Erneut prüfen</Button></div>}
    {session && <>
      {repositories.length > 0 && repositories.every(repo => session.repository_roles[repositoryIdentity(repo)]?.includes('operator')) && <PackageUpdateView session={session} scope={scope} />}
      <label className="runtime-field">Repository<select value={selected} disabled={busy} onChange={event => setSelected(event.target.value)}><option value="">Repository auswählen</option>{repositories.map(repo => <option key={repositoryIdentity(repo)} value={repositoryIdentity(repo)}>{repo.display_name || repo.path || repositoryIdentity(repo)} · {repo.provider}</option>)}</select></label>
      {!repositories.length && <p role="status">Für diese Identität sind keine Repositories freigegeben.</p>}
      {selected && <>
        {canOperate && <form className="runtime-form" onSubmit={submit}>
          <h3>Auftrag vorbereiten</h3>
          <label className="runtime-field">Vorgang<select value={kind} onChange={event => { setKind(event.target.value as RuntimeJobKind); setReference(''); }}>{Object.entries(runtimeJobLabels).filter(([id]) => id !== 'record_source_review' && id !== 'verify_assurance_proof').map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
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
        <section><h3>Letzte Aufträge</h3>{!jobs.length && <p role="status">Keine Aufträge erfasst.</p>}
          <div className="runtime-job-list">{jobs.map(job => <article key={job.id} className="runtime-job"><div><strong>{runtimeJobLabels[job.kind as RuntimeJobKind] || job.kind}</strong><p role="status">{jobStateLabel(job.state)}</p>{job.recovery && <p role="status">{recoveryStateLabel(job.recovery)}</p>}<code>{job.id}</code></div>
            {job.error && <p>Fehlercode: <code>{job.error}</code></p>}
            <div className="runtime-actions">
              <Button kind="ghost" size="sm" disabled={busy} onClick={() => action(async () => setEvents((await runtimeApi.events(job.id)).events))}>Verlauf öffnen</Button>
              {canOperate && ['queued', 'running', 'awaiting_approval'].includes(job.state) && <Button kind="danger--ghost" size="sm" disabled={busy} onClick={() => action(() => runtimeApi.cancel(job.id, session.csrf))}>Abbruch anfordern</Button>}
              {canReview && job.kind === 'apply_proposal' && ['queued', 'running'].includes(job.state) && <Button kind="danger--ghost" size="sm" disabled={busy} onClick={() => action(() => runtimeApi.revoke(job.id, session.csrf))}>Freigabe widerrufen</Button>}
            </div>
            {job.kind === 'apply_proposal' && <ProposalPlanReview job={job} session={session} canReview={canReview && canReviewRecoveredJob(job)} busy={busy} onApprove={digest => { void action(() => runtimeApi.approve(job.id, digest, session.csrf)); }} />}
            {job.kind === 'record_source_review' && job.state === 'succeeded' && <SourceCaseView job={job} session={session} scope={scope} />}
            {job.kind === 'compare_sources' && job.state === 'succeeded' && <SourceComparisonReview job={job} canReview={canReview} busy={busy} onSubmit={(payload, key) => action(async () => { await runtimeApi.submit('record_source_review', selected, payload, session.csrf, key); })} />}
            {hasNativeReport(job) && <section aria-label="Geschützte Bewertungsberichte"><NativeResultView job={job} session={session} scope={scope} /><p>Vollständige interne Bewertung. Die öffentlichen Vorschlagsdateien enthalten eine begrenzte Projektion.</p>
              <div className="runtime-actions"><Button kind="tertiary" size="sm" disabled={busy} onClick={() => void downloadReport(job, 'report.md')}>Vollständigen Bericht herunterladen</Button>
                <Button kind="tertiary" size="sm" disabled={busy} onClick={() => void downloadReport(job, 'assessment.json')}>Vollständige Bewertung als JSON herunterladen</Button></div>
            </section>}
            {job.result && <details><summary>Ergebnis und Nachweisbezüge</summary><pre>{JSON.stringify(job.result, null, 2)}</pre></details>}
          </article>)}</div>
        </section>
        <label className="runtime-field">Bewertungsumfang im Verlauf<select aria-label="Bewertungsumfang im Verlauf" value={manualHistoryProfile} onChange={event => setManualHistoryProfile(event.target.value as typeof manualHistoryProfile)}>
          <option value={nativeManualProfile}>Freigegebene DevSecOps-L1-Bewertungen</option><option value={nativeManualDomainProfile}>DevSecOps-Arbeitsmodell und Architektur</option><option value={nativeManualMeasuredProfile}>Gemessene und konsolidierte L1-Bewertungen</option>
        </select></label>
        {manualHistoryProfile === nativeManualMeasuredProfile
          ? <NativeManualMeasuredResultView repository={selected} session={session} scope={scope} />
          : <NativeManualResultView repository={selected} session={session} scope={scope} profile={manualHistoryProfile} />}
        <ProposalReferencesView repository={selected} session={session} scope={scope} />
        <section><h3>Aufgenommene Evidenz</h3>{!evidence.length ? <p>Keine Evidenz erfasst.</p> : <ul>{evidence.map((item, index) => <li key={String(item.id || index)}><details><summary>{String(item.id || item.evidence_id || `Nachweis ${index + 1}`)}</summary><pre>{JSON.stringify(item, null, 2)}</pre></details></li>)}</ul>}</section>
        {events && <section><h3>Auftragsverlauf</h3><pre>{JSON.stringify(events, null, 2)}</pre></section>}
      </>}
    </>}
  </section>;
}
