import { expect, test } from '@playwright/test';

test('synthetic reader replays two stored histories, rejects truncation and loses the selection', async ({ page }) => {
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'History', exact: true }).click();
  const select = page.getByRole('combobox', { name: 'Repository', exact: true });
  await select.selectOption({ label: 'Lifecycle Test · github' });
  const panel = page.getByRole('region', { name: 'Synthetische Befundverläufe' });
  const buttons = panel.getByRole('button', { name: /Verlauf .* · Beleg/ });
  await expect(buttons).toHaveCount(3);
  await expect(panel.getByRole('article')).toHaveCount(0);
  const seen: string[] = [];
  let reopen = -1;
  for (let i = 0; i < 3; i++) {
    const read = page.waitForResponse(r => r.url().endsWith('/lifecycle'));
    await buttons.nth(i).click();
    const response = await read;
    expect(response.request().method()).toBe('GET');
    if (response.status() === 409) {
      await expect(panel).toContainText('Der Verlauf ist nicht bestätigt.');
      await expect(panel.getByRole('article')).toHaveCount(0);
      seen.push('invalid');
      continue;
    }
    expect(response.status()).toBe(200);
    const record = panel.getByRole('article');
    await expect(record).toContainText('test-human:remediation-owner');
    await expect(record).toContainText('Investigate and restore');
    await expect(record).toContainText('14.09.2026');
    await expect(record).toContainText('12:00:00 UTC');
    await expect(record).toContainText('Zugestimmt');
    await expect(record).toContainText('Offen');
    await expect(record.getByRole('listitem')).toHaveCount(9);
    const data = await response.json();
    if (data.coverage === 'full') {
      await expect(record).toContainText('Vollständig');
      const grant = record.getByRole('listitem').nth(4);
      const withdrawal = record.getByRole('listitem').nth(7);
      await expect(grant.locator('summary')).toContainText('Ausnahme · Zugestimmt');
      await expect(grant.locator('summary')).toContainText('16:00:00 UTC');
      await grant.locator('summary').click();
      await expect(grant.getByText('Status am Stichtag · Widerrufen')).toBeVisible();
      await expect(withdrawal.locator('summary')).toContainText('Ausnahme · Widerruf erfasst');
      await expect(withdrawal.locator('summary')).toContainText('16:30:00 UTC');
      await expect(record).not.toContainText('Abschluss bestätigt');
      seen.push('waiver');
    } else {
      await expect(record).toContainText('Ausgeführt');
      await expect(record).toContainText('Abschluss bestätigt');
      await expect(record).toContainText('Befund wieder geöffnet');
      await record.getByText('Zuordnung und Prüfsummen').click();
      await expect(record.getByText(data.head_digest, { exact: true }).last()).toBeVisible();
      reopen = i;
      seen.push('reopen');
    }
  }
  expect(seen.sort()).toEqual(['invalid', 'reopen', 'waiver']);
  await select.selectOption({ label: 'V2.1 Runtime Test · github' });
  await expect(panel).toHaveCount(0);
  await select.selectOption({ label: 'Lifecycle Test · github' });
  await expect(buttons).toHaveCount(3);
  await expect(panel.getByRole('article')).toHaveCount(0);
  await buttons.nth(reopen).click();
  await expect(panel.getByRole('article')).toContainText('Befund wieder geöffnet');
  await page.locator('.header-account').getByRole('button', { name: 'Abmelden', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Abgemeldet', exact: true })).toBeVisible();
  await expect(panel).toHaveCount(0);
});
