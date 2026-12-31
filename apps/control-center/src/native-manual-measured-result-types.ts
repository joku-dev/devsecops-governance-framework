import type { NativeManualEntry } from './native-manual-result-types.ts';
import { nativeCanonicalJson, nativeSha512 } from './native-report-bytes.ts';

export const nativeManualMeasuredProfile = 'native-manual-measured-l1-intake-v1';
export const nativeManualMeasuredHistoryBytes = 5 * 1024 * 1024;
type Assessment = 'measured' | 'partial' | 'findings' | 'gap';
type Result = 'pass' | 'fail' | 'not_evaluated';
type Level = 'unverified' | 'integrity_verified' | 'provenance_verified' | 'attested';
type Freshness = { result: Result; recorded_evaluated_at: string; recorded_produced_at?: string | null;
  age_seconds?: number | null; maximum_age_seconds?: number | null };
type Facets = Record<'content_integrity' | 'provenance' | 'replay' | 'custody' | 'attestation', Result> & {
  recorded_effective_level: Level; freshness: Freshness };
type Assurance = Facets & { control_id: string; assessment: Assessment; coverage: 'complete' | 'partial' | 'missing';
  decision_context: 'mainline' | 'release' | 'runtime'; subject_binding: string; missing_scope_count: number;
  evidence: (Facets & { ordinal: number; status: 'present' | 'missing'; required: true })[] };
export type RecordedMeasuredProjection = {
  schema_version: 1; record_type: 'axiom-native-assessment-candidate'; export_profile: 'ha-cpswms-l1-native-report-v1';
  export_id: string; projection: 'redacted_recorded_assessment'; source_kind: 'assess_measured' | 'assess_consolidated';
  source_profile: 'ha-cpswms-l1-measured-v2' | 'ha-cpswms-l1-staging-consolidated-v1'; source_scope: 'selected_measured' | 'container_verified';
  repository: { provider: 'github'; instance: string; native_id: string; path: 'joku-dev/ha-CPsWMS' };
  parent_result_digest: string; native_result_digest: string; assessment_content_digest: { algorithm: 'sha512'; value: string };
  recorded_assessed_at: string; recorded_context: { id: string; attempt: number; commit: string; branch: 'main'; event: 'push' };
  context_authority: 'recorded_assessment'; baseline_ref: 'l1-baseline-v1.1.3'; baseline_binding_digest: string;
  coverage: { technical_controls: 16; assurance_rows: 16; measured_original_count: 94 | 105; staging_original_count: 0 | 13; compose_original_count: 0 | 1 };
  technical: { control_id: string; assessment: Assessment }[]; assurance: Assurance[];
  summary: { technical: Record<Assessment, number>; coverage: Record<'complete' | 'partial' | 'missing', number>; recorded_effective_levels: Record<Level, number> };
  scope_unknown_count: number; enforcement: 'report-only'; governance_acceptance: false; blocking_authorized: false;
  official_compliance_result: false; production_approval: false; risk_acceptance: false; producer_authority: false; freshness_renewed: false;
};
export type NativeManualMeasuredEntry = Pick<NativeManualEntry, 'entry_kind' | 'repository_id' | 'intake_job_id' | 'record_reference'
  | 'conflict_reference' | 'recorded_report_at' | 'source_report_job_id' | 'source_parent_job_id' | 'baseline_id' | 'source_graph_verification'> & {
  recorded_projection: RecordedMeasuredProjection;
  commitments: Record<'semantic_digest' | 'report_result_digest' | 'parent_result_digest' | 'native_result_digest' | 'projection_sha512'
    | 'input_binding_digest' | 'model_source_digest', string> & { assessment_content_digest: { algorithm: 'sha512'; value: string } };
};
export type NativeManualMeasuredHistory = {
  schema_version: 1; profile: 'axiom-native-manual-measured-history-v1'; repository_id: string;
  entries: NativeManualMeasuredEntry[]; next_cursor: string | null; scope: 'retained_manual_candidates';
  history_completeness: 'not_established'; official_latest: false; governance_acceptance: false;
  blocking_authorized: false; freshness_renewed: false;
};
const facets = ['content_integrity', 'provenance', 'replay', 'custody', 'attestation'];
const assessments = ['measured', 'partial', 'findings', 'gap'];
const levels = ['unverified', 'integrity_verified', 'provenance_verified', 'attested'];
const coverages = ['complete', 'partial', 'missing'];
const controlIds = Array.from({ length: 16 }, (_, i) => 'DSCB-L1-REQ-' + String(i + 1).padStart(3, '0'));
function invalid(): never { throw new Error('Die gespeicherten Messbewertungen sind nicht vollständig gebunden.'); }
function object(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return invalid();
  return v as Record<string, unknown>;
}
function exact(v: Record<string, unknown>, fields: string, optional = '') {
  const required = fields.split(' '), allowed = [...required, ...optional.split(' ').filter(Boolean)];
  if (required.some(k => !Object.hasOwn(v, k)) || Object.keys(v).some(k => !allowed.includes(k))) invalid();
}
const hash = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);
const job = (v: unknown) => typeof v === 'string' && /^job_[a-f0-9]{32}$/.test(v);
const count = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0;
const timestamp = (v: unknown) => typeof v === 'string' && v.length <= 128
  && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(v) && Number.isFinite(Date.parse(v));
const member = (v: unknown, values: string[]) => typeof v === 'string' && values.includes(v);
function rows(v: unknown, maximum: number, minimum = 0): unknown[] {
  if (!Array.isArray(v) || v.length < minimum || v.length > maximum) return invalid();
  return v;
}
function contentDigest(value: unknown) {
  const v = object(value); exact(v, 'algorithm value'); if (v.algorithm !== 'sha512' || !hash(v.value)) invalid();
}
function reference(value: unknown) {
  const v = object(value); exact(v, 'profile id content_digest receipt_digest');
  if (v.profile !== 'axiom-evidence-v1' || typeof v.id !== 'string' || !/^[a-f0-9]{32}$/.test(v.id) || !hash(v.receipt_digest)) invalid();
  contentDigest(v.content_digest);
}
function freshness(value: unknown) {
  const v = object(value); exact(v, 'result recorded_evaluated_at', 'recorded_produced_at age_seconds maximum_age_seconds');
  if (!member(v.result, ['pass', 'fail', 'not_evaluated']) || !timestamp(v.recorded_evaluated_at)
      || v.recorded_produced_at !== undefined && v.recorded_produced_at !== null && !timestamp(v.recorded_produced_at)
      || v.age_seconds !== undefined && v.age_seconds !== null && (typeof v.age_seconds !== 'number' || !Number.isFinite(v.age_seconds))
      || v.maximum_age_seconds !== undefined && v.maximum_age_seconds !== null && (!count(v.maximum_age_seconds) || v.maximum_age_seconds < 1)) invalid();
}
function ratings(v: Record<string, unknown>) {
  if (facets.some(k => !member(v[k], ['pass', 'fail', 'not_evaluated'])) || !member(v.recorded_effective_level, levels)) invalid();
  freshness(v.freshness);
}
export async function validateRecordedMeasuredProjection(value: unknown, repository: string) {
  const p = object(value);
  exact(p, 'schema_version record_type export_profile export_id projection source_kind source_profile source_scope repository parent_result_digest assessment_content_digest native_result_digest recorded_assessed_at recorded_context context_authority baseline_ref baseline_binding_digest coverage technical assurance summary scope_unknown_count enforcement governance_acceptance blocking_authorized official_compliance_result production_approval risk_acceptance producer_authority freshness_renewed');
  if (p.schema_version !== 1 || p.record_type !== 'axiom-native-assessment-candidate' || p.export_profile !== 'ha-cpswms-l1-native-report-v1'
      || p.projection !== 'redacted_recorded_assessment' || !hash(p.export_id) || !hash(p.parent_result_digest) || !hash(p.native_result_digest)
      || !hash(p.baseline_binding_digest) || !timestamp(p.recorded_assessed_at) || !count(p.scope_unknown_count)
      || p.context_authority !== 'recorded_assessment' || p.baseline_ref !== 'l1-baseline-v1.1.3' || p.enforcement !== 'report-only'
      || ['governance_acceptance', 'blocking_authorized', 'official_compliance_result', 'production_approval', 'risk_acceptance', 'producer_authority', 'freshness_renewed'].some(k => p[k] !== false)
      || !member(p.source_kind, ['assess_measured', 'assess_consolidated'])
      || p.source_profile !== (p.source_kind === 'assess_measured' ? 'ha-cpswms-l1-measured-v2' : 'ha-cpswms-l1-staging-consolidated-v1')
      || !member(p.source_scope, ['selected_measured', 'container_verified'])) invalid();
  contentDigest(p.assessment_content_digest);
  const identity = object(p.repository); exact(identity, 'provider instance native_id path');
  if (identity.provider !== 'github' || typeof identity.instance !== 'string' || !identity.instance || identity.instance.length > 2048
      || typeof identity.native_id !== 'string' || !/^[1-9][0-9]*$/.test(identity.native_id) || identity.path !== 'joku-dev/ha-CPsWMS') invalid();
  const { path: ignored, ...nativeIdentity } = identity; void ignored;
  if ('repo_' + await nativeSha512(new TextEncoder().encode(nativeCanonicalJson(nativeIdentity))) !== repository) invalid();
  const context = object(p.recorded_context); exact(context, 'id attempt commit branch event');
  if (typeof context.id !== 'string' || !/^[1-9][0-9]*$/.test(context.id) || !count(context.attempt) || context.attempt < 1
      || typeof context.commit !== 'string' || !/^[a-f0-9]{40}$/.test(context.commit) || context.branch !== 'main' || context.event !== 'push') invalid();
  const coverage = object(p.coverage); exact(coverage, 'technical_controls assurance_rows measured_original_count staging_original_count compose_original_count');
  if (coverage.technical_controls !== 16 || coverage.assurance_rows !== 16 || ![94, 105].includes(coverage.measured_original_count as number)
      || coverage.staging_original_count !== (p.source_kind === 'assess_consolidated' ? 13 : 0)
      || coverage.compose_original_count !== (p.source_kind === 'assess_consolidated' ? 1 : 0)) invalid();
  const technical = rows(p.technical, 16, 16), assurance = rows(p.assurance, 16, 16), technicalRatings = new Map<string, unknown>();
  for (const raw of technical) {
    const row = object(raw); exact(row, 'control_id assessment');
    if (!member(row.control_id, controlIds) || technicalRatings.has(String(row.control_id)) || !member(row.assessment, assessments)) invalid();
    technicalRatings.set(String(row.control_id), row.assessment);
  }
  const seen = new Set<string>(), totals: Record<string, Record<string, number>> = {
    technical: Object.fromEntries(assessments.map(k => [k, 0])), coverage: Object.fromEntries(coverages.map(k => [k, 0])),
    recorded_effective_levels: Object.fromEntries(levels.map(k => [k, 0])) };
  for (const raw of assurance) {
    const row = object(raw); exact(row, 'control_id assessment coverage content_integrity provenance replay custody attestation recorded_effective_level freshness decision_context subject_binding missing_scope_count evidence');
    if (!member(row.control_id, controlIds) || seen.has(String(row.control_id)) || !member(row.assessment, assessments)
        || row.assessment !== technicalRatings.get(String(row.control_id)) || !member(row.coverage, coverages)
        || !member(row.decision_context, ['mainline', 'release', 'runtime'])
        || !member(row.subject_binding, ['commit', 'repository_state', 'artifact', 'release_candidate', 'pipeline_run', 'runtime_environment']) || !count(row.missing_scope_count)) invalid();
    seen.add(String(row.control_id)); ratings(row);
    let ordinal = 0, missing = 0;
    for (const item of rows(row.evidence, 32, 1)) {
      const e = object(item); exact(e, 'ordinal status required content_integrity provenance replay custody attestation recorded_effective_level freshness');
      if (e.ordinal !== ++ordinal || !member(e.status, ['present', 'missing']) || e.required !== true) invalid();
      if (e.status === 'missing') missing++;
      ratings(e);
    }
    // A recorded gap can still have present supporting evidence. Scope and item counts are distinct.
    if ((row.coverage === 'complete') !== (missing === 0)
        || (row.coverage === 'complete') !== (row.missing_scope_count === 0)) invalid();
    totals.technical[String(row.assessment)]++; totals.coverage[String(row.coverage)]++; totals.recorded_effective_levels[String(row.recorded_effective_level)]++;
  }
  const summary = object(p.summary); exact(summary, 'technical coverage recorded_effective_levels');
  for (const category of Object.keys(totals)) {
    const values = object(summary[category]); exact(values, Object.keys(totals[category]).join(' '));
    if (Object.keys(totals[category]).some(k => values[k] !== totals[category][k])) invalid();
  }
}
export async function validateNativeManualMeasuredHistory(value: unknown, repository: string): Promise<NativeManualMeasuredHistory> {
  const v = object(value); exact(v, 'schema_version profile repository_id entries next_cursor scope history_completeness official_latest governance_acceptance blocking_authorized freshness_renewed');
  if (!/^repo_[a-f0-9]{128}$/.test(repository) || v.repository_id !== repository || v.schema_version !== 1
      || v.profile !== 'axiom-native-manual-measured-history-v1' || v.scope !== 'retained_manual_candidates'
      || v.history_completeness !== 'not_established' || v.official_latest !== false || v.governance_acceptance !== false
      || v.blocking_authorized !== false || v.freshness_renewed !== false
      || v.next_cursor !== null && (typeof v.next_cursor !== 'string' || !v.next_cursor || new TextEncoder().encode(v.next_cursor).length > 4096)) invalid();
  const jobs = new Set<string>(), records = new Set<string>();
  for (const raw of rows(v.entries, 20)) {
    const e = object(raw); exact(e, 'entry_kind repository_id intake_job_id record_reference conflict_reference recorded_report_at source_report_job_id source_parent_job_id baseline_id recorded_projection source_graph_verification commitments');
    if (!member(e.entry_kind, ['recorded_manual', 'conflict']) || e.repository_id !== repository || !job(e.intake_job_id)
        || jobs.has(String(e.intake_job_id)) || !job(e.source_report_job_id) || !job(e.source_parent_job_id) || !timestamp(e.recorded_report_at)
        || e.baseline_id !== 'l1-baseline-v1.1.3' || e.source_graph_verification !== 'recorded_at_intake') invalid();
    jobs.add(String(e.intake_job_id)); reference(e.record_reference);
    if (e.entry_kind === 'conflict') { if (e.conflict_reference === null) invalid(); reference(e.conflict_reference); }
    else if (e.conflict_reference !== null) invalid();
    const record = String(object(e.record_reference).id) + ':' + (e.conflict_reference === null ? '' : String(object(e.conflict_reference).id));
    if (records.has(record)) invalid(); records.add(record);
    await validateRecordedMeasuredProjection(e.recorded_projection, repository);
    const p = object(e.recorded_projection), c = object(e.commitments);
    exact(c, 'semantic_digest report_result_digest parent_result_digest native_result_digest assessment_content_digest projection_sha512 input_binding_digest model_source_digest');
    for (const k of Object.keys(c).filter(k => k !== 'assessment_content_digest')) if (!hash(c[k])) invalid();
    contentDigest(c.assessment_content_digest);
    if (c.parent_result_digest !== p.parent_result_digest || c.native_result_digest !== p.native_result_digest
        || object(c.assessment_content_digest).value !== object(p.assessment_content_digest).value) invalid();
    // The authenticated server validates retained receipts/projection bytes. This
    // reader checks the versioned DTO and semantic bindings; it does not claim
    // Python floating-point JSON can be independently reserialized in JS.
  }
  return value as NativeManualMeasuredHistory;
}
