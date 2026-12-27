import { expect, test } from '@playwright/test';

test('synthetic operator requests recorded scan facts without inferring an action', async ({ page }) => {
  const repo = 'repo_' + '1'.repeat(128);
  const job = 'job_' + 'b'.repeat(32);
  const digest = 'c'.repeat(128);
  const commit = 'd'.repeat(40);
  const path = 'joku-dev/ha-CPsWMS';
  const measured = { repository: { id: repo }, result_digest: digest, enforcement: 'report-only',
    measured_assessment: { profile: 'ha-cpswms-l1-measured-v2', repository_id: path, enforcement: 'report-only',
      run: { id: '42', commit, branch: 'main', event: 'push', attempt: 1 },
      controls: [{ control_id: 'DSCB-L1-REQ-010', assessment: 'findings' }] } };
  let reads = 0;
  await page.route('**/api/runtime/v1/**', async route => {
    const url = new URL(route.request().url()).pathname.slice('/api/runtime/v1'.length);
    if (url === '/session') {
      const session = await route.fetch();
      if (!session.ok()) return route.fulfill({ response: session });
      return route.fulfill({ response: session, json: { ...await session.json(), repository_roles: { [repo]: ['operator'] } } });
    }
    if (url === '/repositories') return route.fulfill({ json: { repositories: [{ id: repo, path, provider: 'github',
      instance: 'https://github.com', native_id: '1236254434' }] } });
    if (url.endsWith('/jobs')) return route.fulfill({ json: { jobs: [{ id: job, repository_id: repo, kind: 'assess_measured',
      state: 'succeeded', actor: 'synthetic', result: { assessment: { measured_result: measured } } }] } });
    if (url.endsWith('/evidence')) return route.fulfill({ json: { evidence: [] } });
    if (url !== '/jobs/' + job + '/measured-case') return route.continue();
    expect(route.request().method()).toBe('GET');
    reads++;
    return route.fulfill({ json: { profile: 'axiom-measured-case-summary-v1', job_id: job, repository_id: repo,
      run_id: '42', attempt: 1, revision: commit, assessment_digest: reads === 1 ? digest : 'a'.repeat(128),
      control_id: 'DSCB-L1-REQ-010', assessment: 'findings', required_scan_refs: 6, enforcement: 'report_only',
      recorded_freshness: { result: 'not_evaluated', produced_at: null, evaluated_at: null, maximum_age_seconds: 86400 },
      current_freshness: 'not_evaluated', producer_provenance: 'unverified',
      official_state: false, action_authorized: false, closure_authorized: false, risk_acceptance: false, blocking_authorized: false } });
  });
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  const panel = page.getByRole('region', { name: 'Scanbefund DSCB-L1-REQ-010' });
  await expect(panel).toBeVisible();
  expect(reads).toBe(0);
  await panel.getByRole('button', { name: /Scanbefund 010/ }).click();
  await expect(panel).toContainText('6 Scanverweise');
  await expect(panel).toContainText('Zuständigkeit und Frist sind unbekannt');
  await expect(panel).toContainText('keine Freigabe');
  await panel.getByRole('button', { name: /schließen/ }).click();
  await expect(panel).not.toContainText('Scanverweise');
  await panel.getByRole('button', { name: /Scanbefund 010/ }).click();
  await expect(panel).toContainText('derzeit nicht bestätigen');
  await expect(panel).not.toContainText('Scanverweise');
  expect(reads).toBe(2);
});
