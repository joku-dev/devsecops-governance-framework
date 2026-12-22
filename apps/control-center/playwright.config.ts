import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/browser',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  reporter: 'list',
  outputDir: 'test-results',
  use: {
    baseURL: 'https://localhost:9443',
    browserName: 'chromium',
    ignoreHTTPSErrors: true, // Ephemeral localhost test certificate only.
    viewport: { width: 1440, height: 1000 },
    locale: 'de-DE',
    timezoneId: 'Europe/Berlin',
    trace: 'off', // Do not persist authentication headers/cookies in artifacts.
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'node tests/browser-server.mjs',
    url: 'https://localhost:9443/api/v1/auth/session',
    ignoreHTTPSErrors: true,
    reuseExistingServer: false,
    timeout: 60_000,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5_000 },
  },
});
