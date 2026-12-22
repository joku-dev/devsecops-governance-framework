export const nativeManualProfile = 'native-manual-devsecops-l1-intake-v1';
type Control = { control_id: string; status: 'pass' | 'fail' | 'not_tested' | 'not_applicable' };
type Reference = { profile: 'axiom-evidence-v1'; id: string; content_digest: { algorithm: 'sha512'; value: string }; receipt_digest: string };
export type NativeManualEntry = {
  entry_kind: 'recorded_manual' | 'conflict'; repository_id: string; intake_job_id: string;
  record_reference: Reference; conflict_reference: Reference | null; recorded_report_at: string;
  source_report_job_id: string; source_parent_job_id: string; baseline_id: 'l1-baseline-v1.1.3';
  domain: 'devsecops'; profile: 'released-l1'; controls: Control[];
  summary: Record<'total_controls' | 'pass' | 'fail' | 'not_tested' | 'not_applicable' | 'applicable_controls' | 'tested_controls', number>;
  decision: 'findings' | 'no_findings_in_declared_input'; requested_enforcement: 'report-only';
  commitments: { semantic_digest: string; report_result_digest: string; parent_result_digest: string; evaluation_digest: string; projection_sha512: string; result_content_digest: { algorithm: 'sha512'; value: string } };
  source_graph_verification: 'recorded_at_intake';
};
export type NativeManualHistory = {
  schema_version: 1; profile: 'axiom-native-manual-result-history-v1'; repository_id: string;
  entries: NativeManualEntry[]; next_cursor: string | null; scope: 'retained_manual_candidates';
  history_completeness: 'not_established'; official_latest: false; governance_acceptance: false;
  blocking_authorized: false; freshness_renewed: false;
};
function invalid(): never { throw new Error('Die gespeicherten manuellen Ergebnisse sind nicht vollständig gebunden.'); }
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return invalid();
  return value as Record<string, unknown>;
}
function exact(value: Record<string, unknown>, names: string) {
  const expected = names.split(' ');
  if (Object.keys(value).length !== expected.length || expected.some(name => !Object.hasOwn(value, name))) invalid();
}
const digest = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);
const job = (v: unknown) => typeof v === 'string' && /^job_[a-f0-9]{32}$/.test(v);
function contentDigest(value: unknown) { const v = object(value); exact(v, 'algorithm value'); if (v.algorithm !== 'sha512' || !digest(v.value)) invalid(); }
function reference(value: unknown) {
  const v = object(value); exact(v, 'profile id content_digest receipt_digest');
  if (v.profile !== 'axiom-evidence-v1' || typeof v.id !== 'string' || !/^[a-f0-9]{32}$/.test(v.id) || !digest(v.receipt_digest)) invalid();
  contentDigest(v.content_digest);
}
export function validateNativeManualHistory(value: unknown, repository: string): NativeManualHistory {
  const v = object(value); exact(v, 'schema_version profile repository_id entries next_cursor scope history_completeness official_latest governance_acceptance blocking_authorized freshness_renewed');
  if (!/^repo_[a-f0-9]{128}$/.test(repository) || v.repository_id !== repository || v.schema_version !== 1
    || v.profile !== 'axiom-native-manual-result-history-v1' || v.scope !== 'retained_manual_candidates'
    || v.history_completeness !== 'not_established' || v.official_latest !== false || v.governance_acceptance !== false
    || v.blocking_authorized !== false || v.freshness_renewed !== false || !Array.isArray(v.entries) || v.entries.length > 20
    || v.next_cursor !== null && (typeof v.next_cursor !== 'string' || !v.next_cursor || new TextEncoder().encode(v.next_cursor).length > 4096)) invalid();
  const jobs = new Set<string>();
  for (const raw of v.entries as unknown[]) {
    const e = object(raw); exact(e, 'entry_kind repository_id intake_job_id record_reference conflict_reference recorded_report_at source_report_job_id source_parent_job_id baseline_id domain profile controls summary decision requested_enforcement commitments source_graph_verification');
    if (!['recorded_manual','conflict'].includes(String(e.entry_kind)) || e.repository_id !== repository
      || !job(e.intake_job_id) || jobs.has(e.intake_job_id as string) || !job(e.source_report_job_id) || !job(e.source_parent_job_id)
      || typeof e.recorded_report_at !== 'string' || !/^\d{4}-\d{2}-\d{2}T/.test(e.recorded_report_at) || !Number.isFinite(Date.parse(e.recorded_report_at))
      || e.baseline_id !== 'l1-baseline-v1.1.3' || e.domain !== 'devsecops' || e.profile !== 'released-l1'
      || e.requested_enforcement !== 'report-only' || e.source_graph_verification !== 'recorded_at_intake'
      || !['findings','no_findings_in_declared_input'].includes(String(e.decision)) || !Array.isArray(e.controls) || e.controls.length !== 16) invalid();
    jobs.add(e.intake_job_id as string); reference(e.record_reference);
    if (e.entry_kind === 'conflict') { if (e.conflict_reference === null) invalid(); reference(e.conflict_reference); }
    else if (e.conflict_reference !== null) invalid();
    const counts: Record<string, number> = { pass: 0, fail: 0, not_tested: 0, not_applicable: 0 }, ids = new Set<string>();
    for (const rawControl of e.controls as unknown[]) {
      const c = object(rawControl); exact(c, 'control_id status');
      if (typeof c.control_id !== 'string' || !/^DSCB-L1-REQ-0(0[1-9]|1[0-6])$/.test(c.control_id) || ids.has(c.control_id)
        || typeof c.status !== 'string' || !Object.hasOwn(counts, c.status)) invalid();
      ids.add(c.control_id as string); counts[c.status as string]++;
    }
    const summary = object(e.summary); exact(summary, 'total_controls pass fail not_tested not_applicable applicable_controls tested_controls');
    for (const [status, count] of Object.entries(counts)) if (summary[status] !== count) invalid();
    if (summary.total_controls !== 16 || summary.applicable_controls !== 16-counts.not_applicable
      || summary.tested_controls !== counts.pass+counts.fail || counts.fail > 0 && e.decision !== 'findings') invalid();
    const c = object(e.commitments); exact(c, 'semantic_digest report_result_digest parent_result_digest evaluation_digest projection_sha512 result_content_digest');
    for (const name of ['semantic_digest','report_result_digest','parent_result_digest','evaluation_digest','projection_sha512']) if (!digest(c[name])) invalid();
    contentDigest(c.result_content_digest);
  }
  return value as NativeManualHistory;
}
