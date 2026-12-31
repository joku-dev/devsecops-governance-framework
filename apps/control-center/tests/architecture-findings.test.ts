import { test } from 'node:test';
import assert from 'node:assert/strict';
import { architectureFindings } from '../src/architecture-findings.ts';
import { architectureFixture } from './architecture-fixture.ts';

test('only the matching finding gets the recorded recommendation and required evidence types', () => {
  const { job, repository } = architectureFixture();
  const view = architectureFindings(job, repository, 'example/one');
  assert.ok(view && view !== 'invalid');
  assert.deepEqual(view.rows.map(row => row.actions.map(a => a.id)), [['REM-OBSERVABILITY'], []]);
  assert.deepEqual(view.rows[0].actions[0].evidence, ['runtime_metric', 'health_indicator']);
  assert.equal(view.rows[0].gate, 'Betrieb');
  assert.equal(view.revision, 'a'.repeat(40));
  assert.equal(architectureFindings(job, 'repo_' + '2'.repeat(128), 'example/one'), null);
  assert.equal(architectureFindings({ ...job, state: 'failed' }, repository, 'example/one'), null);
  assert.equal(architectureFindings(job, repository, 'example/other'), 'invalid');
});

test('reject mixed snapshots, contradictory counts, unsupported authority and unrelated recommendations', () => {
  for (const mutate of [
    (j) => j.payload.binding.revision = 'b'.repeat(40),
    (j) => j.result.evaluation.target.commit = 'b'.repeat(40),
    (j) => j.result.blocking_authorized = true,
    (j) => j.result.evaluation.governance_acceptance = true,
    (j) => j.result.evaluation.requested_enforcement = 'blocking',
    (j) => j.result.evaluation.summary.finding_count++,
    (j) => j.result.evaluation.gates[0].status = 'findings',
    (j) => j.result.evaluation.gates[1].id = 'operation_readiness',
    (j) => j.result.evaluation.findings[0].message = 'different',
    (j) => j.result.evaluation.gates[2].remediations[0].match = 'marker E6',
    (j) => j.result.evaluation.gates[2].remediations[0].match = '',
    (j) => j.result.evaluation.gates[2].remediations[0].evidence = [null],
    (j) => j.result.evaluation.gates[2].remediations.push(j.result.evaluation.gates[2].remediations[0]),
    (j) => j.result.evaluation.gates[2].remediations[0].approved = true,
  ]) {
    const { job, repository } = architectureFixture();
    mutate(job);
    assert.equal(architectureFindings(job, repository, 'example/one'), 'invalid', String(mutate));
  }
});

test('supports the 64-character revision contract and clears a previous finding when no gates have findings', () => {
  const { job, repository } = architectureFixture();
  const e = job.result.evaluation;
  e.target.commit = e.binding.revision = job.payload.binding.revision = 'b'.repeat(64);
  e.gates[2] = { ...e.gates[2], findings: [], remediations: [], status: 'pass' };
  e.findings = [];
  e.decision = 'no_findings_in_declared_input';
  e.summary = { gate_count: 4, with_findings: 0, passed: 4, finding_count: 0 };
  assert.deepEqual(architectureFindings(job, repository, 'example/one'), { rows: [], revision: e.target.commit });
});

test('released L1 recommendations require the recorded architecture baseline, even if both bindings agree', () => {
  const { job, repository } = architectureFixture();
  const e = job.result.evaluation;
  const { lineage, ...binding } = e.binding;
  const released = { ...binding, version: 1, profile: 'released-l1', authority: 'released_snapshot',
    baseline: { id: 'architecture-baseline-l1-v0.1.0', manifest_sha256: 'f'.repeat(64),
      authority: 'integrity_bound_release_snapshot_not_runtime_approval' } };
  const makeJob = () => ({ ...job, payload: { ...job.payload, binding: structuredClone(released) },
    result: { ...job.result, evaluation: { ...e, binding: released, profile: released.profile } } });
  const view = architectureFindings(makeJob(), repository, 'example/one');
  assert.ok(view && view !== 'invalid');
  assert.deepEqual(view.rows.map(row => row.actions.map(a => a.id)), [['REM-OBSERVABILITY'], []]);
  released.baseline.id = 'l1-baseline-v1.1.3';
  assert.equal(architectureFindings(makeJob(), repository, 'example/one'), 'invalid');
});
