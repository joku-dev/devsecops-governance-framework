import { expect, test } from '@playwright/test';
import { architectureFixture } from '../architecture-fixture.ts';

test('synthetic architecture findings distinguish a suggestion from missing evidence and stay in the selected repository', async ({ page }) => {
  const { job, repository } = architectureFixture();
  const other = 'repo_' + '2'.repeat(128);
  await page.route('**/api/runtime/v1/**', async route => {
    const path = new URL(route.request().url()).pathname.slice('/api/runtime/v1'.length);
    if (path === '/session') {
      const session = await route.fetch();
      if (!session.ok()) return route.fulfill({ response: session });
      return route.fulfill({ response: session, json: { ...await session.json(),
        repository_roles: { [repository]: ['viewer'], [other]: ['viewer'] } } });
    }
    if (path === '/repositories') return route.fulfill({ json: { repositories: [
      { id: repository, path: 'example/one' }, { id: other, path: 'example/two' },
    ] } });
    // The second repository deliberately receives a foreign job.
    if (path.endsWith('/jobs')) return route.fulfill({ json: { jobs: [job] } });
    if (path.endsWith('/evidence')) return route.fulfill({ json: { evidence: [] } });
    return route.continue();
  });
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  const panel = page.getByRole('region', { name: 'Architekturbefunde und Empfehlungen' });
  await panel.getByRole('button').click();
  await expect(panel).toContainText('1 von 2 Befunden');
  await expect(panel).toContainText('Report-only');
  await expect(panel).toContainText('nicht belegt');
  const matched = panel.locator('details').filter({ hasText: 'Missing marker P11' });
  await matched.locator('summary').click();
  await expect(matched.getByText('REM-OBSERVABILITY')).toBeVisible();
  await expect(matched.getByText('runtime_metric')).toBeVisible();
  const uncovered = panel.locator('details').filter({ hasText: 'Missing runtime evidence' });
  await uncovered.locator('summary').click();
  await expect(uncovered).toContainText('keine passende Empfehlung');
  await expect(uncovered).not.toContainText('REM-OBSERVABILITY');
  const foreign = page.waitForResponse(r => r.url().endsWith('/' + other + '/jobs'));
  await page.getByRole('combobox', { name: 'Repository', exact: true }).selectOption(other);
  await foreign;
  await expect(panel).toHaveCount(0);
  await expect(page.getByText('Keine Aufträge erfasst.')).toBeVisible();
  await expect(page.getByText(job.id, { exact: true })).toHaveCount(0);
  await expect(page.locator('.runtime-job')).toHaveCount(0);
});
