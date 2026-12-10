import fs from 'node:fs'
import https from 'node:https'
import { expect, test, type Page } from '@playwright/test'

const BASE = process.env.LIVE_CENTRAL_URL ?? ''
const EXAM = process.env.LIVE_EXAM ?? ''
const CA = process.env.LIVE_CA ?? ''
const SHEET = JSON.parse(fs.readFileSync(process.env.LIVE_CREDENTIALS ?? '', 'utf8')) as {
  accounts: Array<{ username: string; password: string }>
}
const pw = (u: string) => SHEET.accounts.find((a) => a.username === u)!.password

/** Direct API call from the test (TLS verified against the LAN CA) to cross-check what the UI renders. */
function api<T>(method: string, path: string, token?: string, body?: unknown): Promise<{ status: number; json: T }> {
  return new Promise((resolve, reject) => {
    const u = new URL(path, BASE)
    const req = https.request(
      u,
      {
        method,
        ca: fs.readFileSync(CA),
        headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      },
      (res) => {
        let d = ''
        res.on('data', (c) => (d += c))
        res.on('end', () => resolve({ status: res.statusCode ?? 0, json: JSON.parse(d || '{}') as T }))
      }
    )
    req.on('error', reject)
    if (body) req.write(JSON.stringify(body))
    req.end()
  })
}

async function uiLogin(page: Page, roleLabel: string, user: string, password: string) {
  await page.goto('/login')
  await page.getByRole('button', { name: new RegExp(roleLabel) }).first().click()
  await page.getByRole('button', { name: new RegExp(`Continue as ${roleLabel}`) }).click()
  await page.getByPlaceholder('username').fill(user)
  await page.locator('input[type="password"]').fill(password)
  await page.getByRole('button', { name: /Verify Credential/ }).click()
}

test.describe('Live backend acceptance (no mock services)', () => {
  test('host serves an explicit live runtime configuration', async ({ request }) => {
    const r = await request.get('/runtime-config.json')
    expect(r.status()).toBe(200)
    expect((await r.json()).data_mode).toBe('live')
  })

  test('invalid credentials are rejected by the real backend and no demo controls exist', async ({ page }) => {
    await page.goto('/login')
    await expect(page.getByText(/Demo Account Directory/)).toHaveCount(0)
    await uiLogin(page, 'Central Authority', 'authority.01', 'definitely-wrong-password')
    await expect(page.getByText(/invalid|incorrect|rejected/i).first()).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
  })

  test('R28: compliance dashboard shows all 28 requirements exactly as the backend reports them', async ({ page }) => {
    const login = await api<{ session: { access_token: string } }>('POST', '/api/v1/auth/login', undefined, {
      identifier: 'authority.01', password: pw('authority.01'), selected_role_hint: 'exam_authority',
    })
    expect(login.status).toBe(200)
    const backend = await api<{ checks: Array<{ requirement_id: string; status: string; description: string }> }>(
      'GET', `/api/v1/exams/${EXAM}/compliance`, login.json.session.access_token
    )
    expect(backend.status).toBe(200)
    expect(backend.json.checks).toHaveLength(28)

    await uiLogin(page, 'Central Authority', 'authority.01', pw('authority.01'))
    await expect(page).toHaveURL(/\/command/)
    await expect(page.getByRole('button', { name: /Demo Panel/ })).toHaveCount(0)
    // in-app navigation: a full page load would drop the in-memory session (by design)
    await page.getByRole('link', { name: /^Compliance$/ }).first().click()
    const table = page.getByTestId('compliance-table')
    await expect(table).toBeVisible({ timeout: 30_000 })
    const rows = table.locator('tbody tr')
    await expect(rows).toHaveCount(28)
    for (const c of backend.json.checks) {
      const row = page.getByTestId(`req-${c.requirement_id}`)
      await expect(row).toHaveAttribute('data-status', c.status)
      await expect(row).toContainText(c.description.slice(0, 30))
    }
    await page.screenshot({ path: 'test-results/live-compliance.png', fullPage: true })
  })

  test('live dashboards render backend state for authority, investigator and trustee', async ({ page }) => {
    await uiLogin(page, 'Central Authority', 'authority.01', pw('authority.01'))
    await expect(page.getByText('Lifecycle').first()).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText(/RELEASED|CLOSED/).first()).toBeVisible()
    await page.getByRole('link', { name: /GhostLedger/ }).first().click()
    await expect(page.getByText(/on-chain root matches signed root/)).toBeVisible({ timeout: 30_000 })

    await page.goto('/login')
    await uiLogin(page, 'Investigator', 'investigator.01', pw('investigator.01'))
    await page.getByRole('link', { name: /^GhostBrain$/ }).first().click()
    await expect(page.getByText(/INC-/).first()).toBeVisible({ timeout: 30_000 })

    await page.goto('/login')
    await uiLogin(page, 'Exam Trustee', 'trustee.01', pw('trustee.01'))
    await expect(page.getByText(/Verified approvals/).first()).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText('verified').first()).toBeVisible()
  })

  // D051: centre superintendent signs in to THIS centre server (HttpOnly session); no operator token is pasted.
  // Needs LIVE_CENTRE_URL and LIVE_CENTRE_OPERATOR (path to {"username","password"} created with operator-add).
  test('centre superintendent uses a centre-local sign-in, not a pasted token', async ({ browser }) => {
    const centreUrl = process.env.LIVE_CENTRE_URL
    const opFile = process.env.LIVE_CENTRE_OPERATOR
    test.skip(!centreUrl || !opFile, 'LIVE_CENTRE_URL / LIVE_CENTRE_OPERATOR not set')
    const op = JSON.parse(fs.readFileSync(opFile!, 'utf8')) as { username: string; password: string }
    const ctx = await browser.newContext({ baseURL: centreUrl, ignoreHTTPSErrors: true })
    const page = await ctx.newPage()
    await uiLogin(page, 'Centre Superintendent', 'supt.c001', pw('supt.c001'))
    await page.getByRole('link', { name: /^Offline Operations$/ }).first().click()
    await expect(page.getByText('Centre superintendent sign-in')).toBeVisible({ timeout: 30_000 })
    await expect(page.getByPlaceholder('operator token')).toHaveCount(0)
    await page.getByPlaceholder('username').last().fill(op.username)
    await page.getByPlaceholder('password').last().fill('wrong-password-xyz')
    await page.getByRole('button', { name: /^Sign in$/ }).click()
    await expect(page.getByText(/invalid username or password/)).toBeVisible()
    await page.getByPlaceholder('password').last().fill(op.password)
    await page.getByRole('button', { name: /^Sign in$/ }).click()
    await expect(page.getByText(/Centre session:/)).toBeVisible({ timeout: 15_000 })
    await expect(page.getByText(op.username).first()).toBeVisible()
    const cookies = await ctx.cookies()
    const sess = cookies.find((c) => c.name === 'gp_op')
    expect(sess?.httpOnly).toBe(true)
    expect(sess?.sameSite).toBe('Strict')
    expect(await page.evaluate(() => document.cookie)).not.toContain('gp_op')
    await ctx.close()
  })
})
