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
