import { expect, test } from '@playwright/test';

test('one HTTPS login reaches the durable worker and logout closes both workspaces', async ({ page, context }) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  await expect(page).toHaveURL(/#runtime$/);
  await expect(page.getByRole('heading', { name: 'Aufträge und Evidenz' })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Repository', exact: true })).toContainText('V2.1 Runtime Test');
  await page.getByLabel('Evidenzpaket (JSON)').setInputFiles({
    name: 'test-evidence.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ tool: 'test-only-browser', revision: 'a'.repeat(40) })),
  });
  await page.getByRole('button', { name: 'Auftrag anlegen' }).click();
  await expect(page.getByText('Ausführung abgeschlossen', { exact: true })).toBeVisible();
  const results = await page.request.get('/api/runtime/v1/session');
  expect(results.status()).toBe(200);
  const session = await results.json();
  expect(session.subject).toBe('test-reader');
  expect(session).not.toHaveProperty('access_token');
  const repository = Object.keys(session.repository_roles)[0];
  const jobs = await page.request.get(`/api/runtime/v1/repositories/${repository}/jobs`);
  expect(jobs.status()).toBe(200);
  expect((await jobs.json()).jobs.some((job: { state: string }) => job.state === 'succeeded')).toBe(true);
  expect((await page.request.get('/api/v1/repositories/joku-dev/ha-CPsWMS')).status()).toBe(200);
  const second = await context.newPage();
  await second.goto('/#runtime');
  await expect(second.getByRole('heading', { name: 'Aufträge und Evidenz' })).toBeVisible();
  await page.locator('.header-account').getByRole('button', { name: 'Abmelden', exact: true }).click();
  for (const tab of [page, second]) {
    await expect(tab.getByRole('heading', { name: 'Abgemeldet', exact: true })).toBeVisible();
    await expect(tab.locator('.runtime-workspace')).toHaveCount(0);
  }
  expect((await page.request.get('/api/runtime/v1/repositories')).status()).toBe(401);
  expect((await page.request.get('/api/v1/repositories')).status()).toBe(401);
  expect(errors).toEqual([]);
  await second.close();
});

test('synthetic recorded evidence shows missing items and refuses inconsistent control ratings', async ({ page }) => {
  const { fixture } = await import('../native-result-fixture.ts');
  const valid = fixture('measured');
  const invalid = fixture('measured', false, p => { p.technical[0].assessment = 'findings'; });
  let current = valid;
  const repo = valid.job.repository_id;
  // Exercise the real HTTPS login and UI with synthetic, read-only report responses.
  await page.route('**/api/runtime/v1/**', async route => {
    const path = new URL(route.request().url()).pathname.slice('/api/runtime/v1'.length);
    if (path === '/session') {
      const session = await route.fetch();
      if (!session.ok()) return route.fulfill({ response: session });
      return route.fulfill({ response: session, json: { ...await session.json(), repository_roles: { [repo]: ['viewer'] } } });
    }
    if (path === '/repositories') return route.fulfill({ json: { repositories: [{ id: repo, path: 'joku-dev/ha-CPsWMS' }] } });
    if (path === '/repositories/' + repo + '/jobs') return route.fulfill({ json: { jobs: [current.job] } });
    if (path === '/repositories/' + repo + '/evidence') return route.fulfill({ json: { evidence: [] } });
    if (path === '/jobs/' + current.job.id + '/native-result') return route.fulfill({ json: current.model });
    return route.continue();
  });
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  const report = page.getByRole('region', { name: 'Gespeicherte Bewertung ansehen' });
  await report.getByRole('button', { name: 'Bewertung ansehen' }).click();
  const gap = report.locator('details').filter({ hasText: 'Teilweise · Pflichtbelege 1/2' });
  await gap.locator('summary').click();
  await expect(gap.getByText('Pflichtbeleg 1 · Vorhanden')).toBeVisible();
  await expect(gap.getByText('Pflichtbeleg 2 · Fehlt')).toBeVisible();
  await expect(gap.getByText('Offene Prüfumfänge im Bericht · 1')).toBeVisible();
  await expect(gap.getByText('Nicht bewertet', { exact: true }).first()).toBeVisible();
  current = invalid;
  await page.reload();
  await report.getByRole('button', { name: 'Bewertung ansehen' }).click();
  await expect(report.getByText(/konnte für diese Sitzung nicht/)).toBeVisible();
  await expect(report.locator('table')).toHaveCount(0);
});
