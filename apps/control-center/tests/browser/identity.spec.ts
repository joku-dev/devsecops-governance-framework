import { expect, test } from '@playwright/test';

const repo = 'joku-dev/ha-CPsWMS';
const controlId = 'DSCB-L1-REQ-001';
const hash = `#repository/${encodeURIComponent(repo)}/controls/${controlId}`;

test('real OIDC login preserves a deep link, scopes data and closes the local session', async ({ page, context }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', error => pageErrors.push(error.message));
  const anonymousDataRequests: string[] = [];
  const collectAnonymous = (request: { url(): string }) => { if (request.url().includes('/api/v1/repositories')) anonymousDataRequests.push(request.url()); };
  page.on('request', collectAnonymous);
  await page.goto(`/${hash}`);
  await expect(page.getByRole('heading', { name: 'Anmelden', exact: true })).toBeVisible();
  expect(anonymousDataRequests).toEqual([]);
  page.off('request', collectAnonymous);
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await expect(page).toHaveURL(/^https:\/\/127\.0\.0\.1:9444\//);
  expect((await context.cookies('https://127.0.0.1:9444')).filter(cookie => cookie.name.startsWith('__Host-'))).toEqual([]);
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  await expect(page.locator('#control-detail-title')).toBeVisible();
  expect(new URL(page.url()).hash).toBe(hash);
  await expect(page.locator('.repository-button')).toHaveCount(1);
  await expect(page.locator('#repository-title')).toHaveText('ha-CPsWMS');
  await expect(page.locator('.account-name')).toBeVisible();
  await expect(page.locator('#control-detail-title')).toBeFocused();
  await expect(page.locator('.evidence-button').first()).toBeVisible();
  await page.locator('.evidence-button').first().click();
  await expect(page.locator('.evidence-metadata')).toContainText('SHA-256');
  expect(await page.evaluate(() => Object.keys(sessionStorage))).toEqual([]);
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([]);
  const cookies = await context.cookies('https://localhost:9443');
  const sessionCookie = cookies.find(cookie => cookie.name.startsWith('__Host-'));
  expect(sessionCookie).toMatchObject({ secure: true, httpOnly: true, sameSite: 'Lax', path: '/' });
  expect(await page.evaluate(() => document.cookie)).not.toContain(sessionCookie!.name);
  expect((await context.cookies('https://127.0.0.1:9444')).filter(cookie => cookie.name.startsWith('__Host-'))).toEqual([]);

  // Server authorization is exercised directly, independently of hidden UI links.
  const denied = await page.request.get('/api/v1/repositories/joku-dev/governance-framework-demo-consumer');
  expect(denied.status()).toBe(404);
  const deniedControl = await page.request.get('/api/v1/repositories/joku-dev/governance-framework-demo-consumer/controls/TEST-001');
  expect(deniedControl.status()).toBe(404);
  const csrfDenied = await page.request.post('/api/v1/auth/logout', { headers: { Origin: 'https://localhost:9443' } });
  expect(csrfDenied.status()).toBe(403);

  const secondTab = await context.newPage();
  await secondTab.goto('/');
  await expect(secondTab.locator('#repository-title')).toHaveText('ha-CPsWMS');
  await page.bringToFront();

  // Header controls remain available on a narrow screen.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole('button', { name: 'Abmelden', exact: true })).toBeInViewport();
  await page.getByRole('button', { name: 'Abmelden', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Abgemeldet', exact: true })).toBeVisible();
  await expect(page.locator('.repository-navigator')).toHaveCount(0);
  await expect(page.locator('#control-detail-title')).toHaveCount(0);
  await expect(page.locator('.account-name')).toHaveCount(0);
  await expect(secondTab.getByRole('heading', { name: 'Abgemeldet', exact: true })).toBeVisible();
  await expect(secondTab.locator('.repository-navigator')).toHaveCount(0);
  await secondTab.close();
  expect((await page.request.get('/api/v1/repositories')).status()).toBe(401);
  expect(pageErrors).toEqual([]);
});

test('a valid login without repository grants has a distinct empty state', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'No access', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Keine Repositories freigegeben', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Abmelden', exact: true })).toBeVisible();
  await expect(page.locator('.repository-button')).toHaveCount(0);
  const listing = await page.request.get('/api/v1/repositories');
  expect(listing.status()).toBe(200);
  expect((await listing.json()).repositories).toEqual([]);
  expect((await page.request.get('/api/v1/repositories/joku-dev/ha-CPsWMS')).status()).toBe(404);
});

test('an unbound callback stays closed and reports a safe login error', async ({ page }) => {
  await page.goto('/api/v1/auth/callback?state=unbound&code=invalid');
  await expect(page.getByText('Anmeldung nicht abgeschlossen', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Mit Organisationskonto anmelden' })).toBeVisible();
  await expect(page.locator('.repository-button')).toHaveCount(0);
  expect(new URL(page.url()).searchParams.has('auth_error')).toBe(false);
});
