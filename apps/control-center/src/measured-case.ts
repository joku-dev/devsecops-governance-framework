import type { RuntimeJob, RuntimeRepository } from './runtime-types.ts';

const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const sha512 = (v: unknown): v is string => typeof v === 'string' && /^[a-f0-9]{128}$/.test(v);
const runId = (v: unknown): v is string => typeof v === 'string' && /^[1-9][0-9]{0,19}$/.test(v);
const revision = (v: unknown): v is string => typeof v === 'string' && /^[a-f0-9]{40}$/.test(v);
const control = 'DSCB-L1-REQ-010';

export function scanSelection(repo: RuntimeRepository | undefined, job: RuntimeJob) {
  if (repo?.provider !== 'github' || repo.instance !== 'https://github.com' || repo.native_id !== '1236254434'
      || repo.path !== 'joku-dev/ha-CPsWMS' || (repo.id ?? repo.repository_id) !== job.repository_id
      || !/^repo_[a-f0-9]{128}$/.test(job.repository_id) || !/^job_[a-f0-9]{32}$/.test(job.id)
      || job.kind !== 'assess_measured' || job.state !== 'succeeded' || job.recovery) return null;
  const assessment = job.result?.assessment;
  const result = object(assessment) && assessment.measured_result;
  if (!object(result) || !sha512(result.result_digest) || !object(result.repository)
      || result.repository.id !== job.repository_id || result.enforcement !== 'report-only') return null;
  const measured = result.measured_assessment;
  if (!object(measured) || measured.profile !== 'ha-cpswms-l1-measured-v2'
      || measured.repository_id !== repo.path || measured.enforcement !== 'report-only'
      || !Array.isArray(measured.controls) || !object(measured.run)) return null;
  const matches = measured.controls.filter(item => object(item) && item.control_id === control);
  const run = measured.run;
  if (matches.length !== 1 || matches[0].assessment !== 'findings' || !runId(run.id)
      || run.attempt !== 1 || !revision(run.commit) || run.branch !== 'main' || run.event !== 'push') return null;
  return { job: job.id, repository: job.repository_id, digest: result.result_digest, run: run.id, commit: run.commit };
}

export type ScanSelection = NonNullable<ReturnType<typeof scanSelection>>;
const absentAuthorities = ['official_state', 'action_authorized', 'closure_authorized', 'blocking_authorized', 'risk_acceptance'];
const fields = ['profile', 'job_id', 'repository_id', 'run_id', 'attempt', 'revision', 'control_id', 'assessment',
  'assessment_digest', 'required_scan_refs', 'recorded_freshness', 'enforcement', 'current_freshness',
  'producer_provenance', ...absentAuthorities];
const time = (v: unknown) => v === null || (typeof v === 'string' && v.length <= 40
  && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)$/.test(v) && Number.isFinite(Date.parse(v)));

export function validateMeasuredCase(data: unknown, selected: ScanSelection) {
  if (!object(data) || Object.keys(data).length !== fields.length || !fields.every(k => Object.hasOwn(data, k))
      || data.profile !== 'axiom-measured-case-summary-v1' || data.job_id !== selected.job
      || data.repository_id !== selected.repository || data.assessment_digest !== selected.digest
      || data.run_id !== selected.run || data.revision !== selected.commit || data.attempt !== 1
      || data.control_id !== control || data.assessment !== 'findings' || data.required_scan_refs !== 6
      || data.enforcement !== 'report_only' || data.current_freshness !== 'not_evaluated'
      || data.producer_provenance !== 'unverified' || absentAuthorities.some(k => data[k] !== false)) {
    throw new Error('measured_case_invalid');
  }
  const f = data.recorded_freshness;
  if (!object(f) || Object.keys(f).length !== 4 || f.maximum_age_seconds !== 86400
      || !time(f.produced_at) || !time(f.evaluated_at)
      || (f.result !== 'pass' && f.result !== 'fail' && f.result !== 'not_evaluated')) throw new Error('measured_case_freshness_invalid');
  return { run: selected.run, commit: selected.commit, references: data.required_scan_refs, freshness: f.result } as const;
}
