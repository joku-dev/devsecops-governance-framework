/** Synthetic contract fixtures for tests only. The application never imports these. */
export const metaFixture = {
  api_version: '1', mode: 'public_snapshot', read_only: true, live: false,
  loaded_at: '2026-12-03T10:00:00Z', source_revision: 'a'.repeat(40), source_revision_verified: true,
};
export const sourceFixture = { path: 'status/test-only.json', sha256: 'b'.repeat(64), revision: 'a'.repeat(40), url: null };
export const resultFixture = {
  status: 'pass', pipeline_run_id: 'test-run', commit_id: 'c'.repeat(40), generated_at: '2026-10-02T10:00:00Z',
  governance_baseline_ref: 'test-baseline', source: sourceFixture,
  trust: { effective_level: 'integrity_verified', replay: 'fail' },
};
export const measuredFixture = {
  run: { id: 'test-measured-run', attempt: 2, commit: 'd'.repeat(40), updated_at: '2026-10-02T11:00:00Z' },
  reference_baseline: 'test-baseline', profile: 'test-profile', enforcement: 'report-only',
  official_compliance_result: false, production_approval: false, risk_acceptance: false,
  summary: { measured: 0, partial: 1, findings: 0, gap: 0 }, evidence_binding: 'e'.repeat(64), source: sourceFixture,
};
export const controlFixture = {
  control_id: 'TEST-001', title: 'Test-only control', assessment: 'partial', evidence_refs: ['test/junit.xml'],
  observation: 'Synthetic test observation', remaining: 'Synthetic test gap', tools: ['test-tool'],
};
export const repositoryFixture = {
  repository_id: 'test-owner/test-repository', official_results: { devsecops: resultFixture, architecture: null },
  measured_l1: { ...measuredFixture, controls: [controlFixture] },
};
export const controlResponseFixture = {
  meta: metaFixture, repository_id: repositoryFixture.repository_id, assessment: measuredFixture,
  control: controlFixture, evidence_sources: [{ ref: 'test/junit.xml', artifact_id: 'test-artifact', bytes: 42, sha256: 'f'.repeat(64), verification: 'manifest_sha256' }],
  assurance: null, assurance_source: null,
};
