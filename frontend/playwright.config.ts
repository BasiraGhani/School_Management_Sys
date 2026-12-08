import { defineConfig, devices } from '@playwright/test'

import { ADMIN_PASSWORD, API_PORT, WEB_PORT } from './e2e/api'

/**
 * End-to-end tests (P9-05, NFR-MNT-2): the built frontend (`vite preview`) against the real
 * backend on a new database. `npm run e2e` builds, starts both servers, seeds the school
 * through the API (e2e/global-setup.ts) and runs the flows headless.
 */
export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  // The flows share one seeded school: run them one after another.
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  outputDir: 'test-results',
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    locale: 'en-US',
    // A device where English was chosen (a new device starts in Dari, the app's default).
    storageState: {
      cookies: [],
      origins: [
        {
          origin: `http://127.0.0.1:${WEB_PORT}`,
          localStorage: [{ name: 'sayeq.language', value: 'en' }],
        },
      ],
    },
    timezoneId: 'Asia/Kabul',
    // A failure keeps its trace and a screenshot (uploaded by CI).
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: 'e2e/start-backend.sh',
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      env: { E2E_API_PORT: String(API_PORT), E2E_ADMIN_PASSWORD: ADMIN_PASSWORD },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npm run build && npx vite preview --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: { VITE_API_PROXY_TARGET: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
})
