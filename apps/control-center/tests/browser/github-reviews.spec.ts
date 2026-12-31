import { expect, test } from '@playwright/test';

test('synthetic GitHub review status follows the selected runtime repository and clears on logout', async ({ page }) => {
  const ids = ['a', 'b', 'c'].map(key => 'repo_' + key.repeat(128));
  const requests: string[] = [];
  let status = 200;
  await page.route('**/api/runtime/v1/**', async route => {
    const path = new URL(route.request().url()).pathname.slice('/api/runtime/v1'.length);
    if (path === '/session') {
      const session = await route.fetch();
      if (!session.ok()) return route.fulfill({ response: session });
      const repository_roles = Object.fromEntries(ids.map(id => [id, ['viewer']]));
      return route.fulfill({ response: session, json: { ...await session.json(), repository_roles } });
    }
    if (path === '/repositories') return route.fulfill({ json: { repositories: ids.map((id, index) => ({
      id, path: 'example/repo-' + index, provider: 'github', instance: 'https://github.com', github_reviews: index !== 1,
    })) } });
    if (path.endsWith('/jobs')) return route.fulfill({ json: { jobs: [] } });
    if (path.endsWith('/evidence')) return route.fulfill({ json: { evidence: [] } });
    if (!path.endsWith('/github-reviews')) return route.continue();
    expect(route.request().method()).toBe('GET');
    const id = path.split('/')[2];
    requests.push(id);
    if (status !== 200) return route.fulfill({ status, json: { detail: { code: 'sensitive-test-error' } } });
    return route.fulfill({ json: {
      repository_id: id, checked_at: new Date().toISOString(), partial: true,
      rows: [{ number: id === ids[0] ? 33 : 38, draft: true, base: 'b'.repeat(40), head: 'a'.repeat(40),
        states: { APPROVED: 2, COMMENTED: 1 }, participants: 1 }],
    } });
  });
  await page.goto('/#runtime');
  await page.getByRole('button', { name: 'Mit Organisationskonto anmelden' }).click();
  await page.getByRole('button', { name: 'Reader', exact: true }).click();
  const panel = page.getByRole('region', { name: 'GitHub-Reviews' });
  const repository = page.getByRole('combobox', { name: 'Repository', exact: true });
  await expect(panel.getByRole('link', { name: 'PR #33' })).toHaveAttribute('href', 'https://github.com/example/repo-0/pull/33');
  await expect(panel).toContainText('1 Zustimmung zum Commit');
  await expect(panel).toContainText('Die Auswahl ist unvollständig');
  await expect(panel).toContainText('keine Mergefreigabe');
  await repository.selectOption(ids[1]);
  await expect(panel).toHaveCount(0);
  await repository.selectOption(ids[2]);
  await expect(panel.getByRole('link', { name: 'PR #38' })).toBeVisible();
  await expect(panel).not.toContainText('PR #33');
  expect(requests).not.toContain(ids[1]);
  status = 503;
  await repository.selectOption(ids[0]);
  await expect(panel).toContainText('Keine aktuellen Reviewdaten');
  await expect(panel).not.toContainText('sensitive-test-error');
  await expect(panel.getByRole('link')).toHaveCount(0);
  status = 404;
  await repository.selectOption(ids[2]);
  await expect(panel).toHaveCount(0);
  status = 200;
  await repository.selectOption(ids[0]);
  await expect(panel.getByRole('link', { name: 'PR #33' })).toBeVisible();
  await page.locator('.header-account').getByRole('button', { name: 'Abmelden', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Abgemeldet', exact: true })).toBeVisible();
  await expect(panel).toHaveCount(0);
});
