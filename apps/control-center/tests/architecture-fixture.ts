import { lineageFixture } from './lineage-fixture.ts';

// Synthetic stored job, with a matching suggestion and an uncovered finding at the same gate.
export function architectureFixture() {
  const { job, repository } = lineageFixture(true);
  const gates = ['architecture_readiness', 'integration_readiness', 'operation_readiness', 'release_readiness'].map(id => ({
    id, title: id, status: 'pass', findings: [] as string[],
    remediations: [] as { id: string; match: string; title: string; action: string; evidence: string[] }[],
  }));
  const gate = gates[2];
  gate.status = 'findings';
  gate.findings = ['Missing marker P11', 'Missing runtime evidence'];
  gate.remediations.push({ id: 'REM-OBSERVABILITY', match: 'marker P11', title: 'Verify observability evidence',
    action: 'Add runtime metrics.', evidence: ['runtime_metric', 'health_indicator'] });
  const binding = { ...job.payload.binding, revision: 'a'.repeat(40), input_digest: 'b'.repeat(128), source_digest: 'c'.repeat(128) };
  const evaluation = { ...job.result.evaluation, binding, target: { path: 'example/one', commit: binding.revision },
    decision: 'findings', full_baseline_assessment: false, gates,
    scope_coverage: { ...job.result.evaluation.scope_coverage, executed_gates: 4, all_v1_gates_executed: true, full_baseline_assessment: false },
    findings: gate.findings.map(message => ({ gate_id: gate.id, message })),
    summary: { gate_count: 4, with_findings: 1, passed: 3, finding_count: 2 } };
  return { repository, job: { ...job, payload: { ...job.payload, binding: structuredClone(binding) },
    result: { ...job.result, provenance: 'declared_input', evaluation } } };
}
