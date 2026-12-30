import { nativeCanonicalJson } from './native-report-bytes.ts';
import { validAssessmentScope } from './assessment-lineage.ts';
import type { RuntimeJob } from './runtime-types.ts';

const gates = new Map([
  ['architecture_readiness', 'Architektur'], ['integration_readiness', 'Integration'],
  ['operation_readiness', 'Betrieb'], ['release_readiness', 'Freigabe'],
]);

type Suggestion = { id: string; match: string; title: string; action: string; evidence: string[] };
type Row = { gate: string; message: string; actions: Suggestion[] };
const record = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown, limit: number): v is string =>
  typeof v === 'string' && v.length <= limit && !!v.trim() && !/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/.test(v);
const digest = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);

function suggestion(v: unknown): v is Suggestion {
  return record(v) && Object.keys(v).length === 5 && text(v.id, 96) && /^REM-[A-Z0-9-]+$/.test(v.id)
    && text(v.match, 256) && text(v.title, 256) && text(v.action, 2048)
    && Array.isArray(v.evidence) && v.evidence.length > 0 && v.evidence.length <= 32
    && v.evidence.every((ref: unknown) => text(ref, 128) && /^[a-z0-9_]+$/.test(ref))
    && new Set(v.evidence).size === v.evidence.length;
}

// Use only the gate's recorded suggestions. Match exactly as match_remediations
// did for this snapshot, without asking today's catalogue to fill in missing links.
export function architectureFindings(job: RuntimeJob, repository: string, path: string) {
  const result = job.result;
  const value = result?.evaluation;
  if (job.repository_id !== repository || job.kind !== 'assess_evidence' || job.state !== 'succeeded'
      || !result || !record(value) || value.domain !== 'architecture') return null;
  try {
    const { binding, target, scope_coverage: scope, summary } = value;
    if (!validAssessmentScope(job, repository) || !record(binding) || !record(scope) || !record(summary)
        || !/^repo_[a-f0-9]{128}$/.test(repository) || !path || !record(target) || target.path !== path
        || !text(binding.revision, 64) || !/^[a-f0-9]{40}(?:[a-f0-9]{24})?$/.test(binding.revision) || target.commit !== binding.revision
        || !digest(binding.input_digest) || !digest(binding.source_digest)
        || !text(job.payload?.evidence_id, 32) || !/^[a-f0-9]{32}$/.test(job.payload.evidence_id)
        || nativeCanonicalJson(job.payload.binding) !== nativeCanonicalJson(binding)
        || result.provenance !== 'declared_input' || result.evidence_trust !== 'unverified'
        || result.governance_acceptance !== false || result.blocking_authorized !== false
        || value.governance_acceptance !== false || value.requested_enforcement !== 'report-only'
        || value.full_baseline_assessment !== false || scope.full_baseline_assessment !== false
        || scope.all_v1_gates_executed !== true || scope.executed_gates !== gates.size
        || !Array.isArray(value.gates) || value.gates.length !== gates.size
        || !Array.isArray(value.findings) || value.findings.length > 256) return 'invalid' as const;

    const rows: Row[] = [];
    const remaining = new Map(gates);
    const definitions = new Map<string, string>();
    let affected = 0;
    for (const gate of value.gates) {
      if (!record(gate) || typeof gate.id !== 'string') return 'invalid' as const;
      const label = remaining.get(gate.id);
      if (!label || !Array.isArray(gate.findings) || gate.findings.length > 256 - rows.length
          || gate.status !== (gate.findings.length ? 'findings' : 'pass')
          || !Array.isArray(gate.remediations) || gate.remediations.length > 64
          || !gate.remediations.every(suggestion)) return 'invalid' as const;
      remaining.delete(gate.id);
      if (gate.findings.length) affected++;
      const actions: Suggestion[] = gate.remediations;
      const matched = new Set<string>();
      for (const message of gate.findings) {
        const entry = value.findings[rows.length];
        if (!text(message, 4096) || !record(entry) || entry.message !== message || entry.gate_id !== gate.id) return 'invalid' as const;
        const normalized = message.toLowerCase();
        const related = actions.filter(item => normalized.includes(item.match.toLowerCase()));
        for (const item of related) matched.add(item.id);
        rows.push({ gate: label, message, actions: related });
      }
      if (matched.size !== actions.length) return 'invalid' as const;
      for (const item of actions) {
        const definition = nativeCanonicalJson(item);
        if (definitions.has(item.id) && definitions.get(item.id) !== definition) return 'invalid' as const;
        definitions.set(item.id, definition);
      }
    }
    if (value.findings.length !== rows.length || summary.finding_count !== rows.length || summary.gate_count !== gates.size
        || summary.with_findings !== affected || summary.passed !== gates.size - affected
        || value.decision !== (rows.length ? 'findings' : 'no_findings_in_declared_input')) return 'invalid' as const;
    return { rows, revision: binding.revision };
  } catch {
    return 'invalid' as const;
  }
}
