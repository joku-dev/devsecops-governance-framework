import assert from 'node:assert/strict';
import test from 'node:test';
import { scanSelection, validateMeasuredCase } from '../src/measured-case.ts';

// Synthetic report and response. The scan is not an authorized action.
const repository = { id: 'repo_' + '1'.repeat(128), provider: 'github', instance: 'https://github.com',
  path: 'joku-dev/ha-CPsWMS', native_id: '1236254434' };
const run = { id: '42', commit: 'a'.repeat(40), attempt: 1, branch: 'main', event: 'push' };
const measured = { profile: 'ha-cpswms-l1-measured-v2', repository_id: repository.path, run, enforcement: 'report-only',
  controls: [{ control_id: 'DSCB-L1-REQ-010', assessment: 'findings' }] };
const result = { repository: { id: repository.id }, result_digest: 'b'.repeat(128), enforcement: 'report-only', measured_assessment: measured };
const job = { id: 'job_' + 'a'.repeat(32), repository_id: repository.id, kind: 'assess_measured', state: 'succeeded',
  actor: 'synthetic', plan_digest: '', created_at: '', updated_at: '', error: null, cancellation_requested: false,
  result: { assessment: { measured_result: result } } };

test('only an eligible measured finding on the selected consumer can request details', () => {
  assert.ok(scanSelection(repository, job));
  assert.equal(scanSelection({ ...repository, native_id: '9' }, job), null);
  for (const change of [{ state: 'running' }, { repository_id: 'other' }, { kind: 'evaluate' }, { result: null }]) {
    assert.equal(scanSelection(repository, { ...job, ...change }), null);
  }
  for (const change of [{ run: { ...run, attempt: 2 } }, { controls: [] },
    { controls: [...measured.controls, ...measured.controls] }, { enforcement: 'blocking' }]) {
    const next = { ...result, measured_assessment: { ...measured, ...change } };
    assert.equal(scanSelection(repository, { ...job, result: { assessment: { measured_result: next } } }), null);
  }
});

test('rejects mismatched evidence, elevated authority or unexpected fields', () => {
  const target = scanSelection(repository, job)!;
  const summary = { profile: 'axiom-measured-case-summary-v1', job_id: job.id, repository_id: repository.id,
    run_id: run.id, revision: run.commit, attempt: 1, control_id: 'DSCB-L1-REQ-010', assessment: 'findings',
    assessment_digest: result.result_digest, required_scan_refs: 6, enforcement: 'report_only',
    recorded_freshness: { result: 'pass', produced_at: '2026-12-10T00:01:00Z', evaluated_at: '2026-12-10T00:02:00Z', maximum_age_seconds: 86400 },
    current_freshness: 'not_evaluated', producer_provenance: 'unverified', official_state: false,
    action_authorized: false, closure_authorized: false, risk_acceptance: false, blocking_authorized: false };
  assert.equal(validateMeasuredCase(summary, target).freshness, 'pass');
  for (const key of Object.keys(summary)) {
    const wrong = { ...summary, [key]: true };
    assert.throws(() => validateMeasuredCase(wrong, target));
  }
  for (const change of [{ assessment_digest: 'e'.repeat(128) }, { required_scan_refs: 5 }, { consent: true },
    { recorded_freshness: { ...summary.recorded_freshness, result: 'current' } }, { run_id: '41' }, { attempt: 2 }]) {
    assert.throws(() => validateMeasuredCase({ ...summary, ...change }, target));
  }
});
