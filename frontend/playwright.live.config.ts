import { defineConfig } from '@playwright/test'

/**
 * Live-backend acceptance (R28 and live workflow views). NO mock services and NO dev server: the tests
 * drive the production build served by a RUNNING central backend (deploy/start_main.sh).
 *   LIVE_CENTRAL_URL=https://127.0.0.1:8443 LIVE_EXAM=EX-LIVE01 LIVE_CREDENTIALS=/path/credentials.json \
 *   LIVE_CA=/path/ca.crt npx playwright test -c playwright.live.config.ts
 * ignoreHTTPSErrors: the private-LAN CA is not installed in the throwaway test browser profile. API
 * calls made by the test itself verify TLS against LIVE_CA.
 */
export default defineConfig({
  testDir: './e2e-live',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  reporter: [['list']],
  use: {
    baseURL: process.env.LIVE_CENTRAL_URL,
    headless: true,
    ignoreHTTPSErrors: true,
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
})
