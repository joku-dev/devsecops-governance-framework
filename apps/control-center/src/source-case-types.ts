import type { RuntimeJob } from './runtime-types.ts';

type OriginalBinding = { job_id: string; result_digest: string; original_evidence_id: string; receipt_digest: string; content_digest: { algorithm: 'sha512'; value: string } };
export type SourceCase = {
  schema_version: 1; profile: 'axiom-source-case-support-v1'; classification: 'current_decision_support'; generated_at: string;
  graph: { repository_id: string; review_job_id: string; review_result_digest: string; comparison_job_id: string;
    comparison_result_digest: string; comparison_digest: string; originals: { before: OriginalBinding; after: OriginalBinding } };
  recorded_review: { decision: string; review_digest: string; comparison_digest: string; review_semantics: 'recommendation_only' };
  current_context: { profile: string; source_kind: string; register_sha256: string; catalog_sha256: string; inventory_digest: string;
    registered_sources_scanned: number; source_bytes_scanned: number; helper_digest: string; schema_digest: string;
    git: { availability: string; reviewed_commit: string | null }; observation_boundary: 'before_after_not_atomic_snapshot'; package_manifest_sha256: string | null };
  registrations: { side: 'before' | 'after'; source_id: string; version: string | null; sha256: string; state: string; version_state: string;
    matches: { registered_source_id: string; version: string; status: string; sha256: string }[]; formal_grq_import_eligible: boolean; owner_decision_verified: false }[];
  grq: { execution: 'performed'; active_revision_count: number; comparisons: number; matching_text_work: number; rows: {
    delta_index: number; delta_status: string; side: 'before' | 'after'; source_requirement_id: string; statement: string; strength: string;
    declared_strength: string | null; context: string; hierarchy: string[]; source_locator: string;
    analysis: { suggested_classification: string; confidence: number; candidate_matches: { requirement_id: string; similarity: number }[]; method: string };
  }[] };
  dcr: { execution: 'performed' | 'not_run'; reason: string | null; selected_ids: string[]; report: null | {
    report_version: string; reviewed_commit: string | null; scope: { source_ids: string[]; source_count: number }; overall_status: string;
    semantic_review: 'not_run'; rules: { rule_id: string; status: string; details: string[] }[]; limitations: string[];
  } };
  operator_readiness: { source_owner_decision_required: true; semantic_review: 'not_run'; formal_case_creation: 'not_performed'; grq_activation: 'not_performed';
    per_side: { side: 'before' | 'after'; formal_grq_import_eligible: boolean; reason: string }[] };
  source_register_updated: false; formal_grq_case_created: false; source_adoption_verified: false;
  derivation_authorized: false; blocking_authorized: false; governance_acceptance: false;
};

// Only the already-known review result is canonicalized for identity binding.
// Current advice is server-computed and is not a retained, previously signed report.
function canonical(value: unknown): string {
  const compare = (a: string, b: string) => {
    const left = Array.from(a), right = Array.from(b);
    for (let i = 0; i < Math.min(left.length, right.length); i++) {
      const diff = left[i].codePointAt(0)! - right[i].codePointAt(0)!; if (diff) return diff;
    }
    return left.length - right.length;
  };
  const order = (v: unknown, depth = 0): unknown => {
    if (depth > 64) throw new Error('source_case_known_result_invalid');
    if (v === null || typeof v === 'string' || typeof v === 'boolean') return v;
    if (typeof v === 'number' && Number.isSafeInteger(v)) return v;
    if (Array.isArray(v)) return v.map(item => order(item, depth + 1));
    if (v && typeof v === 'object') return Object.fromEntries(Object.keys(v).sort(compare).map(key => [key, order((v as Record<string, unknown>)[key], depth + 1)]));
    throw new Error('source_case_known_result_invalid');
  };
  return JSON.stringify(order(value));
}

export async function validateSourceCase(input: unknown, job: RuntimeJob): Promise<SourceCase> {
  const invalid = (): never => { throw new Error('Die Quellenprüfung ist nicht vollständig an diesen Review gebunden.'); };
  const obj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
  const text = (v: unknown): v is string => typeof v === 'string' && v.length <= 1024 * 1024;
  const hash = (v: unknown, length = 128): v is string => typeof v === 'string' && new RegExp(`^[a-f0-9]{${length}}$`).test(v);
  const integer = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) >= 0;
  const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(text);
  const side = (v: unknown) => v === 'before' || v === 'after';
  if (!obj(input) || input.schema_version !== 1 || input.profile !== 'axiom-source-case-support-v1'
      || input.classification !== 'current_decision_support' || !text(input.generated_at) || !Number.isFinite(Date.parse(input.generated_at))
      || job.kind !== 'record_source_review' || job.state !== 'succeeded' || !obj(job.result) || !obj(job.result.review)) return invalid();
  const graph = input.graph, review = input.recorded_review, known = job.result.review;
  if (!obj(graph) || !obj(review) || graph.repository_id !== job.repository_id || graph.review_job_id !== job.id
      || !text(graph.comparison_job_id) || !/^job_[a-f0-9]{32}$/.test(graph.comparison_job_id)
      || !hash(graph.review_result_digest) || !hash(graph.comparison_result_digest) || !hash(graph.comparison_digest)
      || graph.comparison_digest !== known.comparison_digest || review.comparison_digest !== known.comparison_digest
      || review.review_digest !== known.review_digest || review.decision !== known.decision
      || review.review_semantics !== 'recommendation_only' || !obj(graph.originals)) return invalid();
  const bytes = new TextEncoder().encode(canonical(job.result));
  if (bytes.length > 2 * 1024 * 1024) return invalid();
  const actual = [...new Uint8Array(await crypto.subtle.digest('SHA-512', bytes))].map(x => x.toString(16).padStart(2, '0')).join('');
  if (actual !== graph.review_result_digest) return invalid();
  for (const name of ['before', 'after']) {
    const original = graph.originals[name], source = known[name];
    if (!obj(original) || !obj(source) || !text(original.job_id) || !/^job_[a-f0-9]{32}$/.test(original.job_id)
        || !hash(original.result_digest) || !hash(original.receipt_digest) || !text(original.original_evidence_id)
        || !obj(original.content_digest) || original.content_digest.algorithm !== 'sha512' || !hash(original.content_digest.value)
        || !obj(source.source_digest) || original.content_digest.value !== source.source_digest.value) return invalid();
  }
  if ((graph.originals.before as Record<string, unknown>).job_id === (graph.originals.after as Record<string, unknown>).job_id) return invalid();
  for (const key of ['source_register_updated', 'formal_grq_case_created', 'source_adoption_verified', 'derivation_authorized', 'blocking_authorized', 'governance_acceptance']) if (input[key] !== false) return invalid();
  const context = input.current_context;
  if (!obj(context) || context.profile !== 'axiom-governance-context-observation-v1' || !text(context.source_kind)
      || context.observation_boundary !== 'before_after_not_atomic_snapshot' || !obj(context.git)
      || !['available', 'unavailable', 'unavailable_or_dirty'].includes(String(context.git.availability))
      || !(context.git.reviewed_commit === null || typeof context.git.reviewed_commit === 'string' && /^[a-f0-9]{40,64}$/.test(context.git.reviewed_commit))
      || !integer(context.registered_sources_scanned) || context.registered_sources_scanned > 256 || !integer(context.source_bytes_scanned)
      || !(context.package_manifest_sha256 === null || hash(context.package_manifest_sha256, 64))) return invalid();
  for (const key of ['register_sha256', 'catalog_sha256', 'inventory_digest', 'helper_digest', 'schema_digest']) if (!hash(context[key], 64)) return invalid();
  if (!Array.isArray(input.registrations) || input.registrations.length !== 2 || new Set(input.registrations.map(r => obj(r) ? r.side : null)).size !== 2) return invalid();
  for (const r of input.registrations) {
    if (!obj(r) || !side(r.side) || !text(r.source_id) || !(r.version === null || text(r.version)) || !hash(r.sha256, 64)
        || !['unknown', 'ambiguous', 'matched', 'version_mismatch'].includes(String(r.state)) || !['unspecified', 'unmatched', 'equal', 'different'].includes(String(r.version_state))
        || !Array.isArray(r.matches) || r.matches.length > 256 || typeof r.formal_grq_import_eligible !== 'boolean' || r.owner_decision_verified !== false) return invalid();
    const source = known[r.side as string];
    if (!obj(source) || !obj(source.source) || source.source.source_id !== r.source_id || source.source.version !== r.version || source.source_sha256 !== r.sha256) return invalid();
    for (const match of r.matches) if (!obj(match) || !text(match.registered_source_id) || !text(match.version) || !text(match.status) || match.sha256 !== r.sha256) return invalid();
    if (r.formal_grq_import_eligible && (r.state !== 'matched' || r.matches.length !== 1 || r.matches[0].status !== 'approved')) return invalid();
  }
  const grq = input.grq, dcr = input.dcr, readiness = input.operator_readiness;
  if (!obj(grq) || grq.execution !== 'performed' || !integer(grq.active_revision_count) || !integer(grq.comparisons) || grq.comparisons > 100000
      || !integer(grq.matching_text_work) || grq.matching_text_work > 100000000 || !Array.isArray(grq.rows) || grq.rows.length > 5000) return invalid();
  for (const row of grq.rows) {
    if (!obj(row) || !side(row.side) || !integer(row.delta_index) || !text(row.delta_status) || !text(row.source_requirement_id)
        || !text(row.statement) || !text(row.strength) || !(row.declared_strength === null || text(row.declared_strength)) || !text(row.context)
        || !strings(row.hierarchy) || !text(row.source_locator) || !obj(row.analysis) || !text(row.analysis.suggested_classification)
        || typeof row.analysis.confidence !== 'number' || !Number.isFinite(row.analysis.confidence) || row.analysis.confidence < 0 || row.analysis.confidence > 1
        || !text(row.analysis.method) || !Array.isArray(row.analysis.candidate_matches) || row.analysis.candidate_matches.length > 5) return invalid();
    for (const candidate of row.analysis.candidate_matches) if (!obj(candidate) || !text(candidate.requirement_id) || !/^GRQ-[0-9]{6}$/.test(candidate.requirement_id)
      || typeof candidate.similarity !== 'number' || !Number.isFinite(candidate.similarity) || candidate.similarity < 0 || candidate.similarity > 1) return invalid();
  }
  if (!obj(dcr) || !['performed', 'not_run'].includes(String(dcr.execution)) || !strings(dcr.selected_ids) || dcr.selected_ids.length > 2) return invalid();
  if (dcr.execution === 'not_run') { if (dcr.report !== null || !text(dcr.reason)) return invalid(); }
  else {
    const report = dcr.report;
    if (dcr.reason !== null || !obj(report) || report.semantic_review !== 'not_run' || !['pass', 'partial', 'fail'].includes(String(report.overall_status))
        || report.reviewed_commit !== context.git.reviewed_commit || !Array.isArray(report.rules) || report.rules.length !== 10 || !strings(report.limitations)) return invalid();
    for (let i = 0; i < 10; i++) {
      const rule = report.rules[i];
      if (!obj(rule) || rule.rule_id !== `DCR-${String(i + 1).padStart(3, '0')}` || !['pass', 'fail', 'not_in_scope'].includes(String(rule.status)) || !strings(rule.details)) return invalid();
    }
    const statuses = report.rules.map(rule => (rule as Record<string, unknown>).status);
    const expected = statuses.includes('fail') ? 'fail' : statuses.includes('not_in_scope') ? 'partial' : 'pass';
    if (report.overall_status !== expected) return invalid();
  }
  if (!obj(readiness) || readiness.source_owner_decision_required !== true || readiness.semantic_review !== 'not_run'
      || readiness.formal_case_creation !== 'not_performed' || readiness.grq_activation !== 'not_performed' || !Array.isArray(readiness.per_side)
      || readiness.per_side.length !== 2) return invalid();
  for (const r of readiness.per_side) if (!obj(r) || !side(r.side) || typeof r.formal_grq_import_eligible !== 'boolean' || !text(r.reason)) return invalid();
  return input as unknown as SourceCase;
}
