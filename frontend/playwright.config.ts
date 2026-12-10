import fs from 'node:fs'
import { defineConfig } from '@playwright/test'

const systemChromePath = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const hasSystemChrome = fs.existsSync(systemChromePath)

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45_000,
  reporter: [['list']],
  use: {
    baseURL: 'http://localhost:5176',
    headless: true,
    viewport: { width: 1440, height: 900 },
    launchOptions: hasSystemChrome ? { executablePath: systemChromePath } : undefined,
    trace: 'retain-on-failure',
  },
  webServer: {
    command: 'npm run dev -- --port 5176 --strictPort --bypass-lock',
    url: 'http://localhost:5176',
    reuseExistingServer: false,
    timeout: 30_000,
  },
})
