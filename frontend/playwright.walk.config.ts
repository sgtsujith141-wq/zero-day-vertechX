import { defineConfig } from '@playwright/test'

/**
 * Live walkthrough (e2e-live/walkthrough.spec.ts). Same as playwright.live.config.ts, except:
 * - trace OFF: Playwright traces record typed values (passwords, PINs, tokens); this run must never store them;
 * - a fake camera (LIVE_FAKE_CAM = path of a .y4m file) so the QR camera path is exercised by a real decoder.
 */
const cam = process.env.LIVE_FAKE_CAM
export default defineConfig({
  testDir: './e2e-live',
  testMatch: /walkthrough\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 240_000,
  reporter: [['line']],
  outputDir: process.env.LIVE_SHOTS ? `${process.env.LIVE_SHOTS}/pw-output` : 'test-results',
  use: {
    baseURL: process.env.LIVE_CENTRAL_URL,
    headless: true,
    ignoreHTTPSErrors: true,
    viewport: { width: 1440, height: 900 },
    actionTimeout: 20_000,
    trace: 'off',
    screenshot: 'off',
    video: 'off',
    launchOptions: cam
      ? { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-video-capture=${cam}`] }
      : {},
  },
})
