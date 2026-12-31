import { expect, test } from '@playwright/test';
import { lineageFixture } from '../lineage-fixture.ts';

test('synthetic per-item lineage uses the protected receipt and drops stale data on close and repository change', async ({ page }) => {
  const { job, repository, id, response } = lineageFixture();
  const other = 'repo_' + '2'.repeat(128);
  let requests = 0;
  let resume = () => {};
  const wait = new Promise<void>(resolve => { resume = resolve; });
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
    if (path.endsWith('/jobs')) return route.fulfill({ json: { jobs: path.includes(repository) ? [job] : [] } });
    if (path.endsWith('/evidence')) return route.fulfill({ json: { evidence: [] } });
    if (path !== `/repositories/${repository}/evidence/${id}`) return route.continue();
    expect(route.request().method()).toBe('GET');
    requests++;
    if (requests === 2) return route.fulfill({ status: 403, json: { detail: { code: 'sensitive-test-error' } } });
    if (requests === 3) await wait;
    return route.fulfill({ json: response });
  });
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  const panel = page.getByRole('region', { name: 'Quellenzuordnung' });
  const button = panel.getByRole('button');
  await expect(button).toBeVisible();
  expect(requests).toBe(0);
  await button.click();
  await expect(panel).toContainText('GRQ-000001@rev3 · RTA-000001');
  await expect(panel).toContainText('SYNTHETIC-001 · Nicht erfüllt');
  await expect(panel).toContainText('Policy laut Einzelentscheidung');
  await panel.locator('summary').click();
  await expect(panel).toContainText('Fundstelle · § 2');
  await panel.getByRole('combobox').selectOption('1');
  await expect(panel).toContainText('SYNTHETIC-002 · Nicht geprüft');
  await expect(panel).toContainText('keine Zuordnung im Manifest');
  await expect(panel).not.toContainText('SYNTHETIC-SOURCE');
  await button.click();
  await button.click();
  await expect(panel).toContainText('Zuordnung nicht verfügbar');
  await expect(panel).not.toContainText('sensitive-test-error');
  await button.click();
  await button.click();
  await expect.poll(() => requests).toBe(3);
  await page.getByRole('combobox', { name: 'Repository', exact: true }).selectOption(other);
  resume();
  await expect(panel).toHaveCount(0);
  await expect(page.getByText('SYNTHETIC-SOURCE')).toHaveCount(0);
});
