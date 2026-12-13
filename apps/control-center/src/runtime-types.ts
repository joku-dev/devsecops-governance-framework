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

export type RuntimeJobKind = 'verify_assurance_proof' | 'intake_native_result' | 'intake_source' | 'intake_evidence' | 'evaluate' | 'prepare_proposal' | 'apply_proposal' | 'inspect_ci' | 'catalog_ci' | 'collect_ci' | 'assess_evidence' | 'compare_sources' | 'record_source_review' | 'verify_evidence' | 'import_original' | 'capture_ci_facts' | 'capture_scm_source' | 'collect_ci_originals' | 'assess_measured' | 'assess_consolidated';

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
    package_update_admission_required: 'Paketwechsel: Ausführung bis zur kontrollierten Zulassung gesperrt',
    package_update_reprepare_required: 'Paketwechsel: neue Vorbereitung erforderlich',
  };
  return typeof reason === 'string' && Object.hasOwn(labels, reason) ? labels[reason] : 'Wiederaufnahmestatus ungeklärt';
}

export function canReviewRecoveredJob(job: RuntimeJob): boolean {
  if (!job.recovery) return true;
  return job.recovery.state === 'held' && job.recovery.reason === 'recovery_fresh_review_required';
}

export const runtimeJobLabels: Record<RuntimeJobKind, string> = {
  verify_assurance_proof: 'Signatur- und Wiederverwendungsbeleg prüfen',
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
  intake_native_result: 'L1-Bewertungsbericht dauerhaft aufnehmen',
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


export type NativeResultProjection = {
  export_profile: string;
  export_id: string;
  parent_result_digest: string;
  repository: { provider: string; instance: string; native_id: string; path: string };
  source_profile: string;
  domain?: 'devsecops' | 'architecture';
  revision?: string;
  context_authority: string;
  source_evidence_trust?: string;
  recorded_context?: { id: string; attempt: number; commit: string; branch: string; event: string };
  recorded_assessed_at?: string;
  controls?: { control_id: string; status: string }[];
  gates?: { id: string; status: string; finding_count: number; remediation_ids: string[] }[];
  advice?: { severity: string; evidence_type: string; coarse_type: string }[];
  requirements?: { requirement_id: string; status: string }[];
  technical?: { control_id: string; assessment: string }[];
  assurance?: { control_id: string; assessment: string; recorded_effective_level: string;
    content_integrity: string; provenance: string; replay: string; custody: string; attestation: string }[];
};

export type NativeResultCandidate = {
  schema_version: 1;
  profile: 'axiom-native-result-view-v1';
  classification: 'recorded_native_candidate';
  repository_id: string;
  report_job_id: string;
  parent_job_id: string;
  report_recorded_at: string;
  report_result_digest: string;
  projection_sha512: string;
  recorded_projection: NativeResultProjection;
  verification_scope: 'retained_parent_and_report_bytes';
  replay_admission: 'not_performed';
  history_completeness: 'not_established';
  official_latest: false;
  governance_acceptance: false;
  blocking_authorized: false;
  freshness_renewed: false;
};

export function nativeCanonicalJson(value: unknown): string {
  const invalid = (): never => { throw new Error('Die gespeicherten Berichtsbytes sind nicht eindeutig gebunden.'); };
  const compare = (left: string, right: string) => {
    const a = Array.from(left), b = Array.from(right);
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      const difference = a[i].codePointAt(0)! - b[i].codePointAt(0)!;
      if (difference) return difference;
    }
    return a.length - b.length;
  };
  const ordered = (entry: unknown, depth = 0): unknown => {
    if (depth > 64) return invalid();
    if (entry === null || typeof entry === 'string' || typeof entry === 'boolean') return entry;
    if (typeof entry === 'number') return Number.isSafeInteger(entry) ? entry : invalid();
    if (Array.isArray(entry)) return entry.map(item => ordered(item, depth + 1));
    if (entry && typeof entry === 'object') return Object.fromEntries(Object.keys(entry).sort(compare)
      .map(key => [key, ordered((entry as Record<string, unknown>)[key], depth + 1)]));
    return invalid();
  };
  const raw = JSON.stringify(ordered(value));
  if (new TextEncoder().encode(raw).byteLength > 2 * 1024 * 1024) return invalid();
  return raw;
}

export async function nativeSha512(raw: Uint8Array<ArrayBuffer>): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-512', raw));
  return [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
}

export async function validateNativeResult(input: unknown, job: RuntimeJob): Promise<NativeResultCandidate> {
  const invalid = (): never => { throw new Error('Die Ergebnisansicht ist nicht vollständig an diesen Bericht gebunden.'); };
  const object = (entry: unknown): entry is Record<string, unknown> => !!entry && typeof entry === 'object' && !Array.isArray(entry);
  const hash = (entry: unknown): entry is string => typeof entry === 'string' && /^[a-f0-9]{128}$/.test(entry);
  const revision = (entry: unknown): entry is string => typeof entry === 'string' && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(entry);
  if (!object(input) || input.version !== 1 || !Array.isArray(input.repositories) || input.repositories.length
      || !Array.isArray(input.native_result_candidates) || input.native_result_candidates.length !== 1) return invalid();
  const candidate = input.native_result_candidates[0];
  if (!object(candidate) || !hasNativeReport(job) || candidate.schema_version !== 1
      || candidate.profile !== 'axiom-native-result-view-v1' || candidate.classification !== 'recorded_native_candidate'
      || candidate.report_job_id !== job.id || candidate.repository_id !== job.repository_id
      || candidate.parent_job_id !== job.result?.evaluation_job_id || candidate.report_recorded_at !== job.updated_at
      || typeof candidate.parent_job_id !== 'string' || !/^job_[a-f0-9]{32}$/.test(candidate.parent_job_id)
      || typeof candidate.report_recorded_at !== 'string' || !Number.isFinite(Date.parse(candidate.report_recorded_at))
      || !hash(candidate.report_result_digest) || !hash(candidate.projection_sha512)
      || candidate.verification_scope !== 'retained_parent_and_report_bytes'
      || candidate.replay_admission !== 'not_performed' || candidate.history_completeness !== 'not_established'
      || ['official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed'].some(key => candidate[key] !== false)
      || !object(candidate.recorded_projection)) return invalid();
  const value = candidate.recorded_projection;
  const manifest = job.result?.native_export;
  const repository = value.repository;
  if (!object(manifest) || value.export_profile !== manifest.profile || value.export_id !== manifest.export_id
      || !hash(value.export_id) || !hash(value.parent_result_digest)
      || value.parent_result_digest !== job.result?.parent_result_digest
      || !object(repository) || ['provider', 'instance', 'native_id', 'path'].some(key => typeof repository[key] !== 'string')
      || ['governance_acceptance', 'blocking_authorized', 'official_compliance_result', 'production_approval', 'risk_acceptance', 'producer_authority', 'freshness_renewed'].some(key => value[key] !== false)
      || typeof value.source_profile !== 'string') return invalid();
  // Bind the read DTO to the independently fetched, authenticated report job.
  // These v1 profiles store compact sorted UTF-8 JSON followed by one LF.
  const binding = manifest.binding, plan = job.result?.plan;
  if (!object(binding) || !object(binding.publication) || !object(binding.publication.repository)
      || !object(plan) || !Array.isArray(plan.files) || !Array.isArray(manifest.public_manifest)) return invalid();
  const recordedRepository = binding.publication.repository;
  if (['provider', 'instance', 'native_id'].some(key => repository[key] !== recordedRepository[key])) return invalid();
  const members = manifest.public_manifest.filter(row => object(row) && row.name === 'assessment.json');
  if (members.length !== 1 || !object(members[0])) return invalid();
  const member = members[0], commitment = member.content_digest;
  if (!object(commitment) || commitment.algorithm !== 'sha512' || !hash(commitment.value)
      || typeof member.path !== 'string' || !Number.isInteger(member.size_bytes)) return invalid();
  const files = plan.files.filter(row => object(row) && row.path === member.path);
  if (files.length !== 1 || !object(files[0])) return invalid();
  const file = files[0];
  if (typeof file.content_base64 !== 'string' || file.content_base64.length > 180 * 1024
      || file.sha512 !== commitment.value || candidate.projection_sha512 !== commitment.value
      || file.size !== member.size_bytes) return invalid();
  let raw: Uint8Array<ArrayBuffer>;
  try {
    const binary = atob(file.content_base64);
    if (btoa(binary) !== file.content_base64 || binary.length > 128 * 1024 || binary.length !== member.size_bytes) return invalid();
    raw = Uint8Array.from(binary, char => char.charCodeAt(0));
    if (new TextDecoder('utf-8', { fatal: true }).decode(raw) !== nativeCanonicalJson(value) + '\n') return invalid();
  } catch { return invalid(); }
  const [resultDigest, projectionDigest] = await Promise.all([
    nativeSha512(new TextEncoder().encode(nativeCanonicalJson(job.result))), nativeSha512(raw),
  ]);
  if (candidate.report_result_digest !== resultDigest || candidate.projection_sha512 !== projectionDigest) return invalid();
  const rows = (items: unknown, key: string, values: readonly string[], size: number): boolean => Array.isArray(items)
    && items.length === size && items.every(row => object(row) && typeof row[key] === 'string'
      && values.includes(String(row.status ?? row.assessment)))
    && new Set(items.map(row => row[key])).size === size;
  if (value.export_profile === domainReportProfile) {
    if (!revision(value.revision) || value.context_authority !== 'declared_input' || value.source_evidence_trust !== 'unverified'
        || !['released-l1', 'repository-model'].includes(String(value.source_profile))) return invalid();
    if (value.domain === 'devsecops') {
      if (!rows(value.controls, 'control_id', ['pass', 'fail', 'not_tested', 'not_applicable'], value.source_profile === 'released-l1' ? 16 : 46)) return invalid();
    } else if (value.domain === 'architecture') {
      if (!rows(value.gates, 'id', ['pass', 'findings'], 4)
          || !Array.isArray(value.gates) || value.gates.some(row => !object(row) || !Number.isInteger(row.finding_count)
            || !Array.isArray(row.remediation_ids) || row.remediation_ids.some((id: unknown) => typeof id !== 'string'))
          || !Array.isArray(value.advice) || value.advice.some(row => !object(row)
            || ['severity', 'evidence_type', 'coarse_type'].some(key => typeof row[key] !== 'string'))
          || !rows(value.requirements, 'requirement_id', ['not_individually_assessed'], value.source_profile === 'released-l1' ? 4 : 11)) return invalid();
    } else return invalid();
  } else if (value.export_profile === nativeReportProfile) {
    const context = value.recorded_context;
    if (value.context_authority !== 'recorded_assessment' || !object(context) || typeof context.id !== 'string'
        || !Number.isInteger(context.attempt) || !revision(context.commit) || context.branch !== 'main' || context.event !== 'push'
        || !rows(value.technical, 'control_id', ['measured', 'partial', 'findings', 'gap'], 16)
        || !rows(value.assurance, 'control_id', ['measured', 'partial', 'findings', 'gap'], 16)
        || !Array.isArray(value.assurance) || value.assurance.some(row => !object(row)
          || !['unverified', 'integrity_verified', 'provenance_verified', 'attested'].includes(String(row.recorded_effective_level))
          || ['content_integrity', 'provenance', 'replay', 'custody', 'attestation'].some(key => !['pass', 'fail', 'not_evaluated'].includes(String(row[key]))))) return invalid();
  } else return invalid();
  return candidate as unknown as NativeResultCandidate;
}
