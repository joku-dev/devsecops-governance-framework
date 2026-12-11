import type { NativeManualEntry } from './native-manual-result-types.ts';
import { nativeCanonicalJson, nativeSha512 } from './runtime-types.ts';

export const nativeManualDomainProfile = 'native-manual-domain-intake-v1';
type Control = NativeManualEntry['controls'][number];
type Policy = { id: string; status: 'pass' | 'fail'; deny_count: number };
type Gate = { id: string; status: 'pass' | 'findings'; finding_count: number; remediation_ids: string[] };
type Advice = { severity: 'info'; evidence_type: string; coarse_type: string };
type Requirement = { requirement_id: string; status: 'not_individually_assessed' };
type Catalog = { domain: 'devsecops' | 'architecture'; source_profile: 'released-l1' | 'repository-model';
  model_source_digest: string; ids: string[]; catalog_digest: string };
type Common = Omit<NativeManualEntry, 'domain' | 'profile' | 'baseline_id' | 'controls' | 'summary'> & {
  controls: Control[]; policies: Policy[]; gates: Gate[]; advice: Advice[]; requirements: Requirement[];
  release_gate: { id: 'devsecops_release_readiness'; status: 'pass' | 'findings'; finding_count: number } | null; catalog: Catalog;
};
export type NativeManualDomainEntry = Common & (
  { domain: 'devsecops'; profile: 'repository-model'; baseline_id: null; summary: NativeManualEntry['summary'] }
  | { domain: 'architecture'; profile: 'released-l1' | 'repository-model';
      baseline_id: 'architecture-baseline-l1-v0.1.0' | null;
      summary: { gate_count: number; passed: number; with_findings: number; finding_count: number } }
);
export type NativeManualDomainHistory = {
  schema_version: 1; profile: 'axiom-native-manual-domain-history-v1'; repository_id: string;
  entries: NativeManualDomainEntry[]; next_cursor: string | null; scope: 'retained_manual_candidates';
  history_completeness: 'not_established'; official_latest: false; governance_acceptance: false;
  blocking_authorized: false; freshness_renewed: false;
};

function invalid(): never { throw new Error('Die gespeicherten Fachbewertungen sind nicht vollständig gebunden.'); }
function object(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return invalid();
  return v as Record<string, unknown>;
}
function exact(v: Record<string, unknown>, fields: string) {
  const keys = fields.split(' ');
  if (Object.keys(v).length !== keys.length || keys.some(k => !Object.hasOwn(v, k))) invalid();
}
const hash = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);
const job = (v: unknown) => typeof v === 'string' && /^job_[a-f0-9]{32}$/.test(v);
const count = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0 && v <= 1_000_000;
const gateIds = ['architecture_readiness', 'integration_readiness', 'operation_readiness', 'release_readiness'];
const adviceTypes: Record<string, string> = { threat_model: 'security_evidence', interface_contract: 'release_compatibility_declaration',
  deployment_manifest: 'deployment_evidence', model_based_architecture: 'solution_baseline' };
function contentDigest(value: unknown) {
  const v = object(value); exact(v, 'algorithm value');
  if (v.algorithm !== 'sha512' || !hash(v.value)) invalid();
}
function reference(value: unknown) {
  const v = object(value); exact(v, 'profile id content_digest receipt_digest');
  if (v.profile !== 'axiom-evidence-v1' || typeof v.id !== 'string' || !/^[a-f0-9]{32}$/.test(v.id) || !hash(v.receipt_digest)) invalid();
  contentDigest(v.content_digest);
}
function rows(value: unknown, maximum: number): unknown[] {
  if (!Array.isArray(value) || value.length > maximum) return invalid();
  return value;
}
function identifiers(values: string[], pattern: RegExp, expected: number) {
  if (values.length !== expected || values.some(v => !pattern.test(v)) || new Set(values).size !== values.length) invalid();
}
export async function validateNativeManualDomainHistory(value: unknown, repository: string): Promise<NativeManualDomainHistory> {
  const v = object(value); exact(v, 'schema_version profile repository_id entries next_cursor scope history_completeness official_latest governance_acceptance blocking_authorized freshness_renewed');
  if (!/^repo_[a-f0-9]{128}$/.test(repository) || v.repository_id !== repository || v.schema_version !== 1
      || v.profile !== 'axiom-native-manual-domain-history-v1' || v.scope !== 'retained_manual_candidates'
      || v.history_completeness !== 'not_established' || v.official_latest !== false || v.governance_acceptance !== false
      || v.blocking_authorized !== false || v.freshness_renewed !== false
      || v.next_cursor !== null && (typeof v.next_cursor !== 'string' || !v.next_cursor || new TextEncoder().encode(v.next_cursor).length > 4096)) invalid();
  const jobs = new Set<string>();
  for (const raw of rows(v.entries, 20)) {
    const e = object(raw);
    exact(e, 'entry_kind repository_id intake_job_id record_reference conflict_reference recorded_report_at source_report_job_id source_parent_job_id baseline_id domain profile controls policies release_gate gates advice requirements summary decision requested_enforcement catalog commitments source_graph_verification');
    if (!['recorded_manual', 'conflict'].includes(String(e.entry_kind)) || e.repository_id !== repository
        || !job(e.intake_job_id) || jobs.has(e.intake_job_id as string) || !job(e.source_report_job_id) || !job(e.source_parent_job_id)
        || typeof e.recorded_report_at !== 'string' || !/^\d{4}-\d{2}-\d{2}T/.test(e.recorded_report_at) || !Number.isFinite(Date.parse(e.recorded_report_at))
        || e.requested_enforcement !== 'report-only' || e.source_graph_verification !== 'recorded_at_intake'
        || !['findings', 'no_findings_in_declared_input'].includes(String(e.decision))) invalid();
    jobs.add(e.intake_job_id as string); reference(e.record_reference);
    if (e.entry_kind === 'conflict') { if (e.conflict_reference === null) invalid(); reference(e.conflict_reference); }
    else if (e.conflict_reference !== null) invalid();
    const commitments = object(e.commitments);
    exact(commitments, 'semantic_digest report_result_digest parent_result_digest evaluation_digest projection_sha512 result_content_digest');
    for (const name of ['semantic_digest', 'report_result_digest', 'parent_result_digest', 'evaluation_digest', 'projection_sha512']) if (!hash(commitments[name])) invalid();
    contentDigest(commitments.result_content_digest);
    const catalog = object(e.catalog); exact(catalog, 'domain source_profile model_source_digest ids catalog_digest');
    if (!['devsecops', 'architecture'].includes(String(catalog.domain)) || !['released-l1', 'repository-model'].includes(String(catalog.source_profile))
        || catalog.domain !== e.domain || catalog.source_profile !== e.profile || !hash(catalog.model_source_digest) || !hash(catalog.catalog_digest)) invalid();
    const ids = rows(catalog.ids, 46);
    if (ids.some(id => typeof id !== 'string' || id.length > 64 || !/^(?:DSCB-(?:L[123]|GOV)|ARCH-L[123])-REQ-[0-9]{3}$/.test(id))
        || ids.some((id, i) => i > 0 && String(ids[i - 1]) >= String(id))) invalid();
    const { catalog_digest: claimed, ...catalogBody } = catalog;
    if (await nativeSha512(new TextEncoder().encode(nativeCanonicalJson(catalogBody))) !== claimed) invalid();
    const controls = rows(e.controls, 46), policies = rows(e.policies, 32), gates = rows(e.gates, 4),
      advice = rows(e.advice, 4), requirements = rows(e.requirements, 11), summary = object(e.summary);
    let knownFindings = 0;
    if (e.domain === 'devsecops') {
      if (e.profile !== 'repository-model' || e.baseline_id !== null || gates.length || advice.length || requirements.length) invalid();
      const names: string[] = [], counts: Record<string, number> = { pass: 0, fail: 0, not_tested: 0, not_applicable: 0 };
      for (const rawControl of controls) {
        const c = object(rawControl); exact(c, 'control_id status');
        if (typeof c.control_id !== 'string' || typeof c.status !== 'string' || !Object.hasOwn(counts, c.status)) invalid();
        names.push(c.control_id as string); counts[c.status as string]++;
      }
      identifiers(names, /^DSCB-(L[123]|GOV)-REQ-[0-9]{3}$/, 46);
      if (JSON.stringify([...names].sort()) !== JSON.stringify(ids)) invalid();
      exact(summary, 'total_controls pass fail not_tested not_applicable applicable_controls tested_controls');
      if (Object.values(summary).some(n => !count(n)) || summary.total_controls !== 46
          || summary.applicable_controls !== 46 - counts.not_applicable || summary.tested_controls !== counts.pass + counts.fail) invalid();
      for (const status of Object.keys(counts)) if (summary[status] !== counts[status]) invalid();
      const policyIds = new Set<string>();
      for (const rawPolicy of policies) {
        const policy = object(rawPolicy); exact(policy, 'id status deny_count');
        if (typeof policy.id !== 'string' || !/^[a-z][a-z0-9_]{0,80}$/.test(policy.id) || policyIds.has(policy.id)
            || !count(policy.deny_count) || policy.status !== (policy.deny_count ? 'fail' : 'pass')) invalid();
        policyIds.add(policy.id as string); knownFindings += policy.deny_count as number;
      }
      if (e.release_gate !== null) {
        const gate = object(e.release_gate); exact(gate, 'id status finding_count');
        if (gate.id !== 'devsecops_release_readiness' || !count(gate.finding_count)
            || gate.status !== (gate.finding_count ? 'findings' : 'pass')) invalid();
        knownFindings += gate.finding_count as number;
      }
      knownFindings += counts.fail;
    } else if (e.domain === 'architecture') {
      if (!['released-l1', 'repository-model'].includes(String(e.profile)) || controls.length || policies.length || e.release_gate !== null
          || e.baseline_id !== (e.profile === 'released-l1' ? 'architecture-baseline-l1-v0.1.0' : null)) invalid();
      const names: string[] = []; let findingCount = 0, withFindings = 0;
      for (const rawGate of gates) {
        const gate = object(rawGate); exact(gate, 'id status finding_count remediation_ids');
        if (typeof gate.id !== 'string' || !gateIds.includes(gate.id) || !count(gate.finding_count)
            || gate.status !== (gate.finding_count ? 'findings' : 'pass')) invalid();
        const remedies = rows(gate.remediation_ids, 64);
        if (remedies.some(id => typeof id !== 'string' || !/^REM-[A-Z0-9-]{1,80}$/.test(id)) || new Set(remedies).size !== remedies.length) invalid();
        names.push(gate.id as string); findingCount += gate.finding_count as number; if (gate.finding_count) withFindings++;
      }
      identifiers(names, /^[a-z_]+$/, 4);
      exact(summary, 'gate_count passed with_findings finding_count');
      if (Object.values(summary).some(n => !count(n)) || summary.gate_count !== 4 || summary.passed !== 4 - withFindings
          || summary.with_findings !== withFindings || summary.finding_count !== findingCount) invalid();
      const requirementIds: string[] = [];
      for (const rawRequirement of requirements) {
        const requirement = object(rawRequirement); exact(requirement, 'requirement_id status');
        if (typeof requirement.requirement_id !== 'string' || requirement.status !== 'not_individually_assessed') invalid();
        requirementIds.push(requirement.requirement_id as string);
      }
      identifiers(requirementIds, /^ARCH-L[123]-REQ-[0-9]{3}$/, e.profile === 'released-l1' ? 4 : 11);
      if (JSON.stringify([...requirementIds].sort()) !== JSON.stringify(ids)) invalid();
      for (const rawAdvice of advice) {
        const entry = object(rawAdvice); exact(entry, 'severity evidence_type coarse_type');
        if (entry.severity !== 'info' || typeof entry.evidence_type !== 'string' || !Object.hasOwn(adviceTypes, entry.evidence_type)
            || entry.coarse_type !== adviceTypes[entry.evidence_type as string]) invalid();
      }
      knownFindings = findingCount;
    } else invalid();
    // Findings can come from additional policy checks even when all controls pass.
    if (knownFindings > 0 && e.decision !== 'findings') invalid();
  }
  return value as NativeManualDomainHistory;
}
