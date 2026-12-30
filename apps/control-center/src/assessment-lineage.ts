import { nativeCanonicalJson, nativeSha512 } from './native-report-bytes.ts';
import type { SourceCase } from './source-case-types.ts';
import type { RuntimeJob } from './runtime-types.ts';

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

const unavailable = 'Quellenzuordnung nicht auswertbar.';

// Describe the recorded assessment only. Never infer signed coverage from a count
// or consult current source data to fill gaps in a historical result.
export function assessmentLineage(job: RuntimeJob, repository: string): string | null {
  if (job.kind !== 'assess_evidence' || job.state !== 'succeeded' || !repository || job.repository_id !== repository) return null;
  const assessment = job.result?.evaluation;
  if (!record(assessment) || assessment.schema_version !== 1 || assessment.execution !== 'complete') return unavailable;
  const { domain, profile, binding, scope_coverage: scope } = assessment;
  if (!record(binding) || !record(scope) || binding.repository_id !== repository ||
      binding.domain !== domain || binding.profile !== profile ||
      (domain !== 'architecture' && domain !== 'devsecops')) return unavailable;

  const architecture = domain === 'architecture';
  const items = architecture ? assessment.requirements : assessment.controls;
  const total = binding.selected_item_count;
  if (!Array.isArray(items) || items.length !== total || total < 1 || total > 256 ||
      (architecture ? scope.selected_requirements : scope.selected_controls) !== total ||
      (architecture && scope.individually_assessed_requirements !== 0)) return unavailable;

  const limit = architecture
    ? 'Die Architektur-Gates bewerten die Anforderungen nicht einzeln.'
    : 'Die Zuordnung sagt nichts über das Prüfergebnis der Controls aus.';
  if (profile === 'released-l1') {
    const id = architecture ? 'architecture-baseline-l1-v0.1.0' : 'l1-baseline-v1.1.3';
    if (binding.version !== 1 || 'lineage' in binding || !record(binding.baseline) ||
        binding.baseline.id !== id || binding.authority !== 'released_snapshot') return unavailable;
    return 'L1-Paket ' + id + ' · Keine Zuordnungsquote für das Repository-Modell. ' + limit;
  }
  if (profile !== 'repository-model' || binding.baseline !== null ||
      binding.authority !== 'repository_source_snapshot_not_released_baseline') return unavailable;
  if (binding.version === 1 && !('lineage' in binding)) {
    return 'Repository-Modell · Quellenzuordnung bei dieser Bewertung nicht erfasst. ' + limit;
  }
  const link = binding.lineage;
  if (binding.version !== 2 || !record(link) || Object.keys(link).length !== 7 ||
      link.profile !== 'axiom-native-source-lineage-v1' ||
      typeof link.manifest_reference !== 'string' || !/^[a-f0-9]{32}$/.test(link.manifest_reference) ||
      typeof link.manifest_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(link.manifest_sha256) ||
      link.lineage_digest !== link.manifest_sha256 || link.selected_items !== total) return unavailable;
  const { mapped_items: mapped, completeness } = link;
  if (typeof mapped !== 'number' || !Number.isInteger(mapped) || mapped < 0 || mapped > total ||
      (completeness !== 'incomplete' && completeness !== 'complete') ||
      (completeness === 'complete' && mapped !== total)) return unavailable;

  const status = completeness === 'complete' ? 'vollständig' : 'unvollständig';
  const unit = architecture ? 'Anforderungen' : 'Controls';
  return `Repository-Modell · Quellenzuordnung ${status}. ${mapped} von ${total} ${unit} mit registrierter Zuordnung. ${limit} Die Zuordnung erteilt keine Freigabe.`;
}

export function validAssessmentScope(job: RuntimeJob, repository: string): boolean {
  const summary = assessmentLineage(job, repository);
  return !!summary && summary !== unavailable;
}

const itemStatus = {
  pass: 'Erfüllt', fail: 'Nicht erfüllt', not_applicable: 'Nicht anwendbar', not_tested: 'Nicht geprüft',
  not_individually_assessed: 'Nicht einzeln bewertet',
};
export const linkStatus = {
  signed_formal: 'Formal signierte Zuordnung', legacy_unsigned: 'Altbestand ohne Signatur',
  signed_derivation_legacy_requirement: 'Signierte Ableitung einer Altanforderung',
};
export const versionBasis = {
  signed_admission: 'Signierte Aufnahme', content_digest: 'Inhaltsprüfsumme',
  legacy_declared: 'Historische Angabe', unrecorded: 'Nicht erfasst',
};

function requireValue(valid: unknown): asserts valid {
  if (!valid) throw new Error(unavailable);
}
const matches = (value: unknown, pattern: RegExp): value is string => typeof value === 'string' && pattern.test(value);
const idPattern = /^[A-Za-z0-9._:-]{1,128}$/;
const referencePattern = /^[a-f0-9]{32}$/;
const bounded = (value: unknown): value is string => typeof value === 'string' && value.length > 0 &&
  value.length <= 256 && !/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/.test(value);

// The count remains usable for older jobs. Drill-down requires the original
// submission and the same binding on the completed, report-only assessment.
export function lineageRequest(job: RuntimeJob, repository: string) {
  const assessment = job.result?.evaluation;
  if (!validAssessmentScope(job, repository) || !record(assessment) || !record(assessment.binding) ||
      assessment.binding.version !== 2 || !record(assessment.binding.lineage)) return null;
  try {
    const { binding, domain } = assessment;
    const link = binding.lineage as Record<string, unknown>;
    const input = job.payload?.evidence_id;
    requireValue(matches(repository, /^repo_[a-f0-9]{128}$/) && matches(input, referencePattern) &&
      nativeCanonicalJson(job.payload?.binding) === nativeCanonicalJson(binding) &&
      job.result?.governance_acceptance === false && job.result.blocking_authorized === false &&
      job.result.evidence_trust === 'unverified' && assessment.governance_acceptance === false &&
      assessment.requested_enforcement === 'report-only' && matches(link.manifest_reference, referencePattern));
    const architecture = domain === 'architecture';
    const items = architecture ? assessment.requirements : assessment.controls;
    requireValue(Array.isArray(items));
    const rows = items.map(item => {
      requireValue(record(item));
      const id = architecture ? item.requirement_id : item.control_id;
      const rule = architecture ? item.mapped_policy : item.policy_rule;
      const policy = architecture ? null : item.policy_id;
      requireValue(matches(id, idPattern) && typeof item.status === 'string' && Object.hasOwn(itemStatus, item.status) &&
        architecture === (item.status === 'not_individually_assessed') &&
        (rule === null || matches(rule, /^(policies\/opa\/[A-Za-z0-9_-]+\.rego|scripts\/validate_runtime_governance\.py)$/)) &&
        (policy === null || matches(policy, idPattern)));
      const policyDecision = !!policy && ['pass', 'fail'].includes(item.status) &&
        Array.isArray(item.decision_basis) && item.decision_basis.includes(policy);
      return { id, rule, policy, policyDecision, result: itemStatus[item.status as keyof typeof itemStatus] };
    });
    requireValue(new Set(rows.map(row => row.id)).size === rows.length);
    return { repository, domain, input, reference: link.manifest_reference, digest: link.manifest_sha256,
      mapped: link.mapped_items, completeness: link.completeness, rows };
  } catch { return null; }
}

export type LineageRequest = NonNullable<ReturnType<typeof lineageRequest>>;

function origin(value: unknown) {
  requireValue(record(value) && bounded(value.source_id) && bounded(value.locator) &&
    (value.source_version === null || bounded(value.source_version)) &&
    typeof value.version_basis === 'string' && Object.hasOwn(versionBasis, value.version_basis) &&
    matches(value.source_sha256, /^[a-f0-9]{64}$/));
  return { source: value.source_id, locator: value.locator, version: value.source_version,
    basis: versionBasis[value.version_basis as keyof typeof versionBasis], sha256: value.source_sha256 };
}

// The authenticated single-receipt handler reopens and verifies all retained
// documents. Re-bind its metadata to this specific job before projecting fields.
export async function readLineage(request: LineageRequest, response: unknown) {
  requireValue(record(response) && record(response.evidence));
  const receipt = response.evidence;
  const { repository, reference, digest, rows } = request;
  const metadata = receipt.metadata;
  requireValue(receipt.schema_version === 1 && receipt.id === reference && receipt.repository_id === repository &&
    record(metadata) && metadata.profile === 'axiom-native-source-lineage-v1' && metadata.kind === 'manifest' &&
    record(metadata._deterministic_receipt) && record(metadata.lineage) && record(receipt.content_digest));
  const reserved = metadata._deterministic_receipt;
  const manifest = metadata.lineage;
  const ids = rows.map(row => row.id).sort();
  requireValue(reserved.version === 1 && reserved.repository_id === repository && reserved.key === digest &&
    reserved.profile === metadata.profile && reserved.purpose === 'native-source-lineage-manifest-v1' &&
    manifest.profile === metadata.profile && manifest.schema_version === 1 && manifest.repository_id === repository &&
    manifest.domain === request.domain && manifest.authority === 'recorded_source_lineage_not_governance_acceptance' &&
    manifest.completeness === request.completeness && nativeCanonicalJson(manifest.selected_ids) === JSON.stringify(ids) &&
    Array.isArray(manifest.edges) && manifest.edges.length <= 256);
  const bytes = new TextEncoder().encode(nativeCanonicalJson(manifest) + '\n');
  requireValue(bytes.length <= 96 * 1024 && receipt.size_bytes === bytes.length && receipt.content_digest.algorithm === 'sha512');
  const identity = nativeCanonicalJson(['AXIOM-DETERMINISTIC-RECEIPT-ID-v1', reserved.purpose, repository, digest]);
  requireValue((await nativeSha512(new TextEncoder().encode(identity))).slice(0, 32) === reference);
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  requireValue([...hash].map(byte => byte.toString(16).padStart(2, '0')).join('') === digest &&
    await nativeSha512(bytes) === receipt.content_digest.value);

  const seen = new Set<string>();
  const edges = manifest.edges.map(edge => {
    requireValue(record(edge) && matches(edge.id, /^RTA-[0-9]{6}$/) && !seen.has(edge.id) &&
      matches(edge.requirement_ref, /^GRQ-[0-9]{6}@rev[1-9][0-9]*$/) && bounded(edge.artifact_path) &&
      (edge.item_id === null || typeof edge.item_id === 'string' && ids.includes(edge.item_id)) &&
      typeof edge.status === 'string' && Object.hasOwn(linkStatus, edge.status) &&
      Array.isArray(edge.origins) && edge.origins.length <= 256 && (edge.status === 'legacy_unsigned' || edge.origins.length));
    seen.add(edge.id);
    return { id: edge.id, item: edge.item_id, requirement: edge.requirement_ref, artifact: edge.artifact_path,
      status: edge.status as keyof typeof linkStatus, sources: edge.origins.map(origin) };
  });
  const result = rows.map(row => {
    const links = edges.filter(edge => edge.item === row.id);
    return { ...row, links, complete: links.some(edge => edge.status === 'signed_formal') };
  });
  const complete = result.filter(row => row.complete).map(row => row.id).sort();
  requireValue(result.filter(row => row.links.length).length === request.mapped &&
    nativeCanonicalJson(manifest.complete_items) === JSON.stringify(complete) &&
    (complete.length === rows.length) === (request.completeness === 'complete'));
  return result;
}

type Registration = SourceCase['registrations'][number];
export type RegisteredOriginal = Registration['matches'][number];

// This is an identity comparison, independent of the GRQ similarity suggestions.
export function registeredOriginal(row: Registration): RegisteredOriginal | null {
  const [match] = row.matches;
  if (row.state !== 'matched' || row.version_state !== 'equal' || row.matches.length !== 1 ||
      match.status !== 'approved' || !bounded(row.source_id) || !bounded(row.version) ||
      !matches(row.sha256, /^[a-f0-9]{64}$/) || match.registered_source_id !== row.source_id ||
      match.version !== row.version || match.sha256 !== row.sha256) return null;
  return match;
}

// Always validate the entire manifest with readLineage before narrowing it.
// A signature on another source must not upgrade a legacy link in this view.
export function forOriginal(rows: Awaited<ReturnType<typeof readLineage>>, original: RegisteredOriginal) {
  return rows.flatMap(row => {
    const links = row.links.flatMap(link => {
      const sources = link.sources.filter(source => source.source === original.registered_source_id &&
        source.version === original.version && source.sha256 === original.sha256);
      return sources.length ? [{ ...link, sources }] : [];
    });
    return links.length ? [{ ...row, links, complete: links.some(link => link.status === 'signed_formal') }] : [];
  });
}
