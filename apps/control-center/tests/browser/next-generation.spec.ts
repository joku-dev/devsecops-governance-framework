import { expect, test, type Page } from '@playwright/test';
import { lineageFixture } from '../lineage-fixture.ts';

async function login(page: Page, hash: string) {
  await page.goto('/#' + hash);
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
}
async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
}

test('snapshot shortcut preserves history, keyboard focus and the selected measurement on small screens', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await login(page, 'repositories');
  await expect(page.locator('#repository-title')).toHaveText('ha-CPsWMS');
  const overview = page.locator('.repository-overview');
  await expect(overview).toContainText('historisch');
  await expect(overview).toContainText('keine Live-Daten');
  await fits(page);
  const initial = page.url();
  const button = overview.getByRole('button', { name: /L1-Controls öffnen/ });
  await button.focus();
  await button.press('Enter');
  await expect(page.locator('#measurement-title')).toBeFocused();
  await expect(page).toHaveURL(/\/controls$/);
  const control = page.locator('.control-select').filter({ hasText: 'DSCB-L1-REQ-001' });
  const detail = page.waitForResponse(r => r.url().endsWith('/controls/DSCB-L1-REQ-001'));
  await control.press('Enter');
  await expect(page.locator('#control-detail-title')).toBeFocused();
  await expect(page).toHaveURL(/\/controls\/DSCB-L1-REQ-001$/);
  await page.locator('.evidence-button').first().press('Enter');
  const recorded = (await (await detail).json()).evidence_sources[0];
  expect(recorded.sha256).toMatch(/^[a-f0-9]{64}$/);
  await expect(page.locator('.evidence-metadata')).toContainText(recorded.sha256);
  await fits(page);
  await page.goBack();
  await expect(page.locator('#control-detail-title')).toHaveCount(0);
  await page.goBack();
  await expect(page).toHaveURL(initial);
  await page.goForward();
  await expect(control).toBeVisible();
  await page.goForward();
  await expect(page.locator('#control-detail-title')).toBeFocused();
  await page.getByRole('button', {name:'Detail schließen'}).click();
  await expect(control).toBeFocused();
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0]);
});

// Synthetic, isolated read model. No real job, provider access or lifecycle action.
test('bound trace and recorded history stay local to a single selection', async ({ page }) => {
  const { job, repository, id, response } = lineageFixture();
  const other = 'repo_' + '2'.repeat(128);
  const writes: string[] = [];
  let reads = 0;
  await page.route('**/api/runtime/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname.slice('/api/runtime/v1'.length);
    if (request.method() !== 'GET') { writes.push(path); return route.abort(); }
    if (path === '/session') {
      const session = await route.fetch();
      if (!session.ok()) return route.fulfill({ response: session });
      return route.fulfill({ response: session, json: { ...await session.json(),
        repository_roles: { [repository]: ['viewer'], [other]: ['viewer'] } } });
    }
    if (path === '/repositories') return route.fulfill({ json: { repositories: [
      { id: repository, path: 'example/one' }, { id: other, path: 'example/two' },
    ] } });
    if (path.endsWith('/jobs')) return route.fulfill({ json: { jobs: [job] } });
    if (path.endsWith('/evidence')) return route.fulfill({ json: { evidence: [] } });
    if (path === `/repositories/${repository}/evidence/${id}`) return route.fulfill({ json: response });
    if (path === `/jobs/${job.id}/events`) {
      reads++;
      if (reads === 2) return route.fulfill({ status: 503, json: { detail: { code: 'private-test-error' } } });
      return route.fulfill({json: {events: [
        {sequence: 1, timestamp: job.created_at, kind: 'submitted', actor: 'synthetic', data: {}},
        {sequence: 2, timestamp: job.updated_at, kind: 'succeeded', actor: 'synthetic', data: {}},
      ]}});
    }
    return route.continue();
  });
  await login(page, 'runtime');
  const open = page.getByRole('button', { name: 'Verlauf öffnen', exact: true });
  await expect(open).toBeVisible();
  await page.getByRole('button', {name:'Einzelne Zuordnungen prüfen'}).click();
  const trace = page.getByRole('navigation', {name:'Nachweiskette'});
  await expect(trace).toBeVisible();
  await expect(page.getByRole('region', {name:'Quellenzuordnung'})).toContainText('GRQ-000001@rev3');
  await page.setViewportSize({width:390,height:844});
  await fits(page);
  const origin = trace.getByRole('link', {name: /Quelle/});
  await origin.press('Enter');
  await expect(page.locator('.ax-trace summary')).toBeFocused();
  await expect(page.getByText(/Fundstelle · § 2/)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(origin).toBeFocused();
  await expect(page).toHaveURL(/#runtime$/);
  await page.locator('.runtime-lineage select').selectOption('1');
  await expect(trace.getByRole('link', {name: /Quelle|Anforderung/})).toHaveCount(0);
  await expect(trace.locator('.ax-trace-gap').first()).toContainText('Fehlt');
  await expect(page.locator('.ax-trace')).not.toContainText('SYNTHETIC-SOURCE');
  expect(reads).toBe(0);
  await open.press('Enter');
  const history = page.locator('.observed-history');
  await expect(page.locator('#history-title')).toBeFocused();
  await expect(history.locator('ol > li')).toHaveCount(2);
  await history.locator('ol > li > details > summary').first().press('Enter');
  await fits(page);
  await page.keyboard.press('Escape');
  await expect(open).toBeFocused();
  await expect(history).toHaveCount(0);
  await open.press('Enter');
  await expect(page.getByText('Vorgang nicht bestätigt')).toBeVisible();
  await expect(page.getByText('private-test-error')).toHaveCount(0);
  await expect(history).toHaveCount(0);
  await open.click();
  await expect(history).toBeVisible();
  await page.getByRole('combobox', { name: 'Repository', exact: true }).selectOption(other);
  await expect(history).toHaveCount(0);
  await expect(trace).toHaveCount(0);
  await expect(open).toHaveCount(0);
  expect(writes).toEqual([]);
  expect(reads).toBe(3);
});
