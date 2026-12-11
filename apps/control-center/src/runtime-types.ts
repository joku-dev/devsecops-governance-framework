export type RuntimeSession = {
  subject: string;
  service_identity: boolean;
  csrf: string;
  repository_roles: Record<string, string[]>;
};

export type RuntimeRepository = {
  id?: string;
  repository_id?: string;
  provider?: string;
  instance?: string;
  native_id?: string;
  path?: string;
  display_name?: string;
};

export type RuntimeJob = {
  id: string;
  repository_id: string;
  kind: string;
  state: string;
  actor: string;
  plan_digest: string;
  created_at: string;
  updated_at: string;
  result: Record<string, unknown> | null;
  error: string | null;
  cancellation_requested: boolean;
  recovery?: { state: 'blocked' | 'held'; reason: string; checkpoint_id: string };
};

export const nativeReportProfile = 'ha-cpswms-l1-native-report-v1';
export const domainReportProfile = 'governance-domain-native-report-v1';
export type RuntimeReportArtifact = 'assessment.json' | 'report.md';

export function hasNativeReport(job: RuntimeJob): boolean {
  const value = job.result?.native_export;
  return job.kind === 'prepare_proposal' && job.state === 'succeeded'
    && !!value && typeof value === 'object' && !Array.isArray(value)
    && ((value as Record<string, unknown>).profile === nativeReportProfile
      || (value as Record<string, unknown>).profile === domainReportProfile);
}

export type RuntimeJobKind = 'intake_source' | 'intake_evidence' | 'evaluate' | 'prepare_proposal' | 'apply_proposal' | 'inspect_ci' | 'catalog_ci' | 'collect_ci' | 'assess_evidence' | 'compare_sources' | 'record_source_review' | 'verify_evidence' | 'import_original' | 'capture_ci_facts' | 'capture_scm_source' | 'collect_ci_originals' | 'assess_measured' | 'assess_consolidated';

export type ProposalReview = {
  version: 1;
  job_id: string;
  repository_id: string;
  proposal_job_id: string;
  approval_plan_digest: string;
  provider_plan_digest: string;
  title: string;
  description: string;
  base_revision: string;
  source_branch: string;
  source_revision: string | null;
  target_branch: string;
  target_revision: string;
  revision_observation: 'prepared_snapshot';
  provider_refreshed: false;
  approval_allowed: boolean;
  files: { path: string; sha512: string; size_bytes: number; content_utf8: string; diff: string }[];
};

export function validateProposalReview(input: unknown, job: RuntimeJob): ProposalReview {
  const invalid = () => { throw new Error('Der Änderungsplan ist nicht vollständig an diesen Auftrag gebunden. Eine Freigabe ist nicht möglich.'); };
  if (!input || typeof input !== 'object' || Array.isArray(input)) return invalid();
  const value = input as Record<string, unknown>;
  const digest = (entry: unknown): entry is string => typeof entry === 'string' && /^[a-f0-9]{128}$/.test(entry);
  const revision = (entry: unknown): entry is string => typeof entry === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(entry);
  if (value.version !== 1 || job.kind !== 'apply_proposal' || value.job_id !== job.id
      || value.repository_id !== job.repository_id || value.approval_plan_digest !== job.plan_digest
      || !digest(value.approval_plan_digest) || !digest(value.provider_plan_digest)
      || typeof value.proposal_job_id !== 'string' || typeof value.title !== 'string' || typeof value.description !== 'string'
      || !revision(value.base_revision) || value.target_revision !== value.base_revision
      || value.source_revision !== null || typeof value.source_branch !== 'string' || !value.source_branch
      || typeof value.target_branch !== 'string' || !value.target_branch
      || value.revision_observation !== 'prepared_snapshot' || value.provider_refreshed !== false
      || typeof value.approval_allowed !== 'boolean'
      || !Array.isArray(value.files) || !value.files.length || value.files.length > 8) return invalid();
  const paths = new Set<string>();
  for (const file of value.files) {
    if (!file || typeof file !== 'object' || Array.isArray(file)) return invalid();
    const row = file as Record<string, unknown>;
    if (typeof row.path !== 'string' || !row.path || paths.has(row.path) || !digest(row.sha512)
        || typeof row.size_bytes !== 'number' || !Number.isInteger(row.size_bytes) || row.size_bytes < 0 || row.size_bytes > 128 * 1024
        || typeof row.content_utf8 !== 'string' || typeof row.diff !== 'string') return invalid();
    paths.add(row.path);
  }
  return value as unknown as ProposalReview;
}

export function recoveryStateLabel(value: unknown): string | null {
  if (!value) return null;
  if (typeof value !== 'object' || Array.isArray(value)) return 'Wiederaufnahmestatus ungeklärt';
  const reason = (value as Record<string, unknown>).reason;
  const labels: Record<string, string> = {
    recovery_resume_required: 'Ausführung bis zur kontrollierten Wiederaufnahme gesperrt',
    recovery_source_retired: 'Diese Installation wurde stillgelegt',
    recovery_fresh_review_required: 'Erneute unabhängige Freigabe erforderlich',
    recovery_human_decision_required: 'Neue getrennte Entscheidung erforderlich',
    recovery_uncertain_outcome: 'Ungeklärte Wirkung; keine automatische Wiederholung',
  };
  return typeof reason === 'string' && Object.hasOwn(labels, reason) ? labels[reason] : 'Wiederaufnahmestatus ungeklärt';
}

export function canReviewRecoveredJob(job: RuntimeJob): boolean {
  if (!job.recovery) return true;
  return job.recovery.state === 'held' && job.recovery.reason === 'recovery_fresh_review_required';
}

export const runtimeJobLabels: Record<RuntimeJobKind, string> = {
  import_original: 'Originaldatei aufnehmen',
  capture_ci_facts: 'CI-Lauffakten bewahren',
  capture_scm_source: 'Repository-Original aufnehmen',
  collect_ci_originals: 'Großes CI-Artefakt aufnehmen',
  assess_measured: 'Vollständige L1-Messbewertung',
  assess_consolidated: 'L1-Bewertung mit Staging-Belegen',
  verify_evidence: 'Scanner-Nachweis prüfen',
  compare_sources: 'Quellversionen vergleichen',
  record_source_review: 'Quellenreview dokumentieren',
  intake_source: 'Governance-Quelle aufnehmen',
  intake_evidence: 'Evidenz aufnehmen',
  evaluate: 'Pipeline-L1-Gates bewerten',
  prepare_proposal: 'Maßnahme vorschlagen',
  apply_proposal: 'Freigegebene Maßnahme beauftragen',
  inspect_ci: 'CI-Lauf prüfen',
  catalog_ci: 'CI-Jobs und Artefakte anzeigen',
  collect_ci: 'CI-Artefakt aufnehmen',
  assess_evidence: 'Fachmodell bewerten',
};

export function repositoryIdentity(repository: RuntimeRepository): string {
  return repository.id || repository.repository_id || '';
}

export function jobStateLabel(state: string): string {
  const states: Record<string, string> = {
    queued: 'Wartend', awaiting_approval: 'Freigabe erforderlich', running: 'In Ausführung',
    succeeded: 'Ausführung abgeschlossen', failed: 'Ausführung fehlgeschlagen',
    cancellation_requested: 'Abbruch angefordert', cancelled: 'Abbruch bestätigt',
    outcome_unknown: 'Ausgang ungewiss — Prüfung erforderlich',
  };
  return states[state] || state;
}
