/**
 * Full pipeline through the BROWSER UI, every role, against a RUNNING deployment (no mocks).
 * Run it only against an ISOLATED deployment: it creates the exam and moves it all the way to release.
 *
 *   LIVE_CENTRAL_URL=https://127.0.0.1:9443 LIVE_C001_URL=https://127.0.0.1:9444 LIVE_C002_URL=https://127.0.0.1:9445 \
 *   LIVE_EXAM=EX-DEMO01 LIVE_CREDENTIALS=.../credentials.json LIVE_OPERATORS=.../centre_operators.json \
 *   LIVE_CA=.../ca.crt LIVE_KEYDIR=/tmp/keys LIVE_CENTRE_PUBLIC_DIR=.../isolated \
 *   npx playwright test -c playwright.live.config.ts pipeline
 *
 * Each role works in its own browser context (separate cookies), like separate devices. Sessions live in memory,
 * so navigation is by clicking the app's own links. Secrets (PINs, tokens) are read from the DOM and never logged.
 */
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test, type Browser, type BrowserContext, type Page } from '@playwright/test'

const E = (k: string) => {
  const v = process.env[k]
  if (!v) throw new Error(`${k} is required`)
  return v
}
const CENTRAL = E('LIVE_CENTRAL_URL')
const C_URL: Record<string, string> = { C001: E('LIVE_C001_URL'), C002: E('LIVE_C002_URL') }
const EXAM = E('LIVE_EXAM')
const CA = E('LIVE_CA')
const CREDS = E('LIVE_CREDENTIALS')
const KEYDIR = E('LIVE_KEYDIR')
const PUBDIR = E('LIVE_CENTRE_PUBLIC_DIR')
const T_MIN = Number(process.env.LIVE_T_MINUTES ?? '7')
const SHEET = JSON.parse(fs.readFileSync(CREDS, 'utf8')) as { accounts: Array<{ username: string; password: string }> }
const OPS = JSON.parse(fs.readFileSync(E('LIVE_OPERATORS'), 'utf8')) as Record<string, { username: string; password: string }>
const pw = (u: string) => SHEET.accounts.find((a) => a.username === u)!.password
const HERE = path.dirname(fileURLToPath(import.meta.url))
const PY = path.resolve(HERE, '../../.venv/bin/python')
const HELPER = path.resolve(HERE, 'trustee_helper.py')

const timings: Array<[string, number]> = []
async function timed<T>(label: string, fn: () => Promise<T>): Promise<T> {
  const t0 = Date.now()
  try {
    return await fn()
  } finally {
    timings.push([label, Date.now() - t0])
  }
}

async function ctxPage(browser: Browser, baseURL: string): Promise<[BrowserContext, Page]> {
  const ctx = await browser.newContext({ baseURL, ignoreHTTPSErrors: true, viewport: { width: 1440, height: 900 } })
  return [ctx, await ctx.newPage()]
}

async function login(page: Page, roleLabel: string, user: string, password: string, centre?: string) {
  await page.goto('/login')
  await page.getByRole('button', { name: new RegExp(roleLabel) }).first().click()
  await page.getByRole('button', { name: new RegExp(`Continue as ${roleLabel}`) }).click()
  if (centre) await page.getByPlaceholder('e.g. C001').fill(centre)
  await page.getByPlaceholder(roleLabel === 'Candidate' ? 'Candidate ID' : 'username').fill(user)
  await page.locator('input[type="password"]').fill(password)
  await page.getByRole('button', { name: /Verify Credential/ }).click()
  await expect(page).not.toHaveURL(/\/login/, { timeout: 20_000 })
}

async function nav(page: Page, label: string) {
  await page.getByRole('link', { name: new RegExp(`^${label}$`) }).first().click()
}

/** Toasts carry the backend's verdict; fail loudly with its text if an action was rejected.
 * Matches the toast TITLE exactly ("<label>" or "<label> rejected"), not words inside page content. */
async function expectToast(page: Page, title: RegExp) {
  const label = title.source
  const ok = page.getByText(new RegExp(`^${label}$`)).first()
  const bad = page.getByText(new RegExp(`^${label} rejected$`)).first()
  await expect(ok.or(bad)).toBeVisible({ timeout: 120_000 })
  if (await bad.isVisible()) {
    const txt = await bad.locator('xpath=..').innerText()
    throw new Error(`UI action rejected: ${txt}`)
  }
}

/** D055: the single sign-in at the centre portal already carries the centre-server session: no second gate. */
async function centreSignIn(page: Page, _cid: string) {
  await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
  await expect(page.getByText('Centre superintendent sign-in')).toHaveCount(0)
}

async function confirmStep(page: Page, label: string) {
  await page.getByRole('button', { name: new RegExp(label) }).first().click()
  const dlg = page.getByRole('dialog')
  await dlg.getByRole('button').filter({ hasNotText: /Cancel/ }).last().click()
  await expectToast(page, new RegExp(label))
}

const S: Record<string, Page> = {}
const ctxs: BrowserContext[] = []
const pins: Record<string, string> = {}

test.describe.serial(`Full pipeline in the browser (${EXAM})`, () => {
  test.setTimeout(4 * 60_000)

  test.beforeAll(async ({ browser }) => {
    for (const [k, url] of [['auth', CENTRAL], ['setter', CENTRAL], ['inv', CENTRAL], ['trustee', CENTRAL],
      ['s1', C_URL.C001!], ['s2', C_URL.C002!], ['cand1', C_URL.C001!], ['cand2', C_URL.C002!]] as const) {
      const [c, p] = await ctxPage(browser, url)
      ctxs.push(c)
      S[k] = p
    }
  })
  // eslint-disable-next-line no-empty-pattern
  test.afterEach(async ({}, info) => {
    if (info.status === info.expectedStatus) return
    for (const [k, p] of Object.entries(S)) {
      await p.screenshot({ path: `test-results/fail-${k}.png`, fullPage: true }).catch(() => undefined)
      fs.writeFileSync(`test-results/fail-${k}.txt`, await p.locator('body').innerText().catch(() => ''))
    }
  })
  test.afterAll(async () => {
    for (const c of ctxs) await c.close()
    console.log('STEP TIMINGS (ms)\n' + timings.map(([l, ms]) => `  ${l.padEnd(42)} ${ms}`).join('\n'))
  })

  test('1 authority creates the exam with T in local time', async () => {
    const p = S.auth!
    await timed('authority login', () => login(p, 'Central Authority', 'authority.01', pw('authority.01')))
    await nav(p, 'Examinations')
    await p.getByRole('button', { name: /Create examination/i }).first().click()
    await p.getByPlaceholder('EX-DEMO01').fill('EX-BAD-ID-1')
    await expect(p.getByText(/is not valid: use EX-/)).toBeVisible()
    await p.getByPlaceholder('EX-DEMO01').fill(EXAM)
    const d = new Date(Date.now() + T_MIN * 60_000)
    const pad = (n: number) => String(n).padStart(2, '0')
    await p.locator('input[type="datetime-local"]').fill(
      `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`)
    await expect(p.getByTestId('release-preview')).toContainText('UTC (sent)')
    await timed('create exam', async () => {
      await p.getByRole('button', { name: /Create on backend/ }).click()
      await expectToast(p, /Create examination/)
    })
    await expect(p.getByText(EXAM).first()).toBeVisible()
  })

  test('2 authority registers both centres', async () => {
    const p = S.auth!
    await nav(p, 'Centres')
    for (const cid of ['C001', 'C002']) {
      await p.locator('input[type="file"]').first().setInputFiles(path.join(PUBDIR, `${cid}-data`, `${cid}.public.json`))
      await timed(`register ${cid}`, async () => {
        await p.getByRole('button', { name: new RegExp(`Register ${cid}`) }).click()
        await expectToast(p, /Register centre/)
      })
    }
  })

  test('3 setter authors, submits and finalises', async () => {
    const p = S.setter!
    await login(p, 'Question Setter', 'setter.s01', pw('setter.s01'))
    await nav(p, 'Create Question')
    await p.getByPlaceholder('Question stem (at least 15 characters)').fill('SYNTHETIC demo: which gas makes up most of dry air by volume?')
    const opts = p.locator('label:has(input[type="radio"]) input:not([type="radio"])')
    for (const [i, t] of ['Nitrogen', 'Oxygen', 'Argon', 'Carbon dioxide'].entries()) await opts.nth(i).fill(t)
    await timed('setter save draft', async () => {
      await p.getByRole('button', { name: /Save draft/ }).click()
      await expectToast(p, /Save draft/)
    })
    await nav(p, 'My Questions')
    await p.getByRole('button', { name: /^Submit$/ }).first().click()
    await expectToast(p, /Submit question/)
    await nav(p, 'Submission Review')
    await p.getByRole('button', { name: /Finalise portfolio/ }).click()
    await p.getByRole('dialog').getByRole('button', { name: /^Finalise$/ }).click()
    await expectToast(p, /Finalise portfolio/)
  })

  test('4 superintendents register candidates (PIN shown once)', async () => {
    for (const [k, cid] of [['s1', 'C001'], ['s2', 'C002']] as const) {
      const p = S[k]!
      // D055: ONE sign-in, on this centre's server, with the centre-local superintendent account.
      await login(p, 'Centre Superintendent', OPS[cid]!.username, OPS[cid]!.password)
      await expect(p.getByText('Centre superintendent sign-in')).toHaveCount(0)
      await nav(p, 'Candidates')
      const cand = `CAND-${cid}1`
      await p.getByPlaceholder('CAND-0001 (synthetic id)').fill(cand)
      await p.getByPlaceholder('HALL-A').fill('HALL-A')
      await p.getByRole('button', { name: /^Register$/ }).click()
      await expectToast(p, /Register candidate/)
      const card = await p.getByText(/· PIN \d+/).innerText()
      pins[cand] = card.match(/PIN (\d+)/)![1]!
      await p.getByRole('button', { name: /Clear from screen/ }).click()
    }
  })

  test('5 authority generates, checks fairness, allocates', async () => {
    const p = S.auth!
    await nav(p, 'GhostForge')
    await timed('GhostForge generate (registered centres)', async () => {
      await p.getByRole('button', { name: /^Generate$/ }).click()
      await expectToast(p, /GhostForge generation/)
    })
    await nav(p, 'Fairness')
    await expect(p.getByText(/PASS/).first()).toBeVisible({ timeout: 30_000 })
    await nav(p, 'Examinations')
    await timed('allocate', () => confirmStep(p, 'Allocate candidate groups'))
  })

  test('6 superintendents blind-select on the centre server', async () => {
    for (const [k, cid, label] of [['s1', 'C001', 'A'], ['s2', 'C002', 'B']] as const) {
      const p = S[k]!
      await nav(p, 'Paper Selection')
      await centreSignIn(p, cid)
      await p.getByRole('button', { name: new RegExp(`^Paper ${label}$`) }).click()
      await timed(`select ${cid}`, async () => {
        await p.getByRole('button', { name: /Sign & submit selection/ }).click()
        await expectToast(p, /Sign & submit selection/)
      })
      await expect(p.getByText(/Selection confirmed/)).toBeVisible()
    }
  })

  test('7 authority finalises, freezes, anchors, distributes; ledger verifies', async () => {
    const p = S.auth!
    for (const step of ['Finalize selection', 'Freeze assignments', 'Anchor root on blockchain', 'Distribute encrypted packages']) {
      await timed(step, () => confirmStep(p, step))
    }
    await nav(p, 'GhostLedger')
    await expect(p.getByText(/on-chain root matches signed root/)).toBeVisible({ timeout: 30_000 })
  })

  test('8 centres fetch and verify their packages', async () => {
    for (const [k, cid] of [['s1', 'C001'], ['s2', 'C002']] as const) {
      const p = S[k]!
      await nav(p, 'Packages')
      await centreSignIn(p, cid)
      await timed(`fetch ${cid}`, async () => {
        await p.getByRole('button', { name: /Fetch from central/ }).click()
        await expectToast(p, /Fetch bundle/)
      })
      await expect(p.getByText(/bundle staged and verified/)).toBeVisible()
    }
  })

  test('9 trustees: keys enrolled by the authority, 3 of 5 approve', async () => {
    const p = S.auth!
    await nav(p, 'Secure Release')
    for (const tid of [1, 2, 3, 4]) {
      const out = JSON.parse(execFileSync(PY, [HELPER, 'init', KEYDIR, String(tid), CENTRAL, CA]).toString()) as { public_key_b64: string }
      await p.locator('select').filter({ has: p.locator('option[value="5"]') }).first().selectOption(String(tid))
      await p.getByPlaceholder('public_key_b64 from the trustee device').fill(out.public_key_b64)
      await p.getByRole('button', { name: /Enrol/ }).click()
      await expectToast(p, /Enrol trustee key/)
    }
    for (const tid of [1, 2, 3]) {
      await timed(`trustee ${tid} approve`, async () => {
        execFileSync(PY, [HELPER, 'approve', KEYDIR, String(tid), EXAM, CENTRAL, CA, CREDS])
      })
    }
    const t = S.trustee!
    await login(t, 'Exam Trustee', 'trustee.01', pw('trustee.01'))
    await expect(t.getByText(/Verified approvals/).first()).toBeVisible({ timeout: 30_000 })
  })

  test('10 release at T: C001 online, C002 offline by token', async () => {
    test.setTimeout((T_MIN + 8) * 60_000)
    // Wait for T (the time service is authoritative; the centre refuses early release).
    const s1 = S.s1!
    await nav(s1, 'Offline Operations')
    await centreSignIn(s1, 'C001')
    await s1.getByRole('button', { name: /Request online release/ }).click()
    const early = s1.getByText(/rejected/).first()
    await expect(early.or(s1.getByText(/Online release/).first())).toBeVisible({ timeout: 30_000 })
    const deadline = Date.now() + (T_MIN + 3) * 60_000
    await timed('C001 online release (incl. wait for T)', async () => {
      for (;;) {
        const st = await s1.request.get('/local/v1/status').then((r) => r.json()) as { paper_in_memory: boolean }
        if (st.paper_in_memory) break
        if (Date.now() > deadline) throw new Error('T passed but C001 never released')
        await s1.waitForTimeout(10_000)
        const btn = s1.getByRole('button', { name: /Request online release/ })
        if (await btn.isEnabled()) await btn.click()
      }
    })
    // C002: authority issues the offline token, superintendent pastes it.
    const a = S.auth!
    await nav(a, 'Secure Release')
    await a.locator('select').filter({ hasText: 'Select centre' }).selectOption('C002')
    await timed('issue offline token C002', async () => {
      await a.getByRole('button', { name: /Issue token/ }).click()
      await expectToast(a, /Issue offline token/)
    })
    const token = await a.locator('textarea[readonly]').inputValue()
    expect(token.length).toBeLessThanOrEqual(200)
    await a.getByRole('button', { name: /Clear from screen/ }).click()
    const s2 = S.s2!
    await nav(s2, 'Offline Operations')
    await centreSignIn(s2, 'C002')
    await s2.getByPlaceholder(/132-character Base64 token/).fill(token)
    await timed('C002 offline release', async () => {
      await s2.getByRole('button', { name: /Release with token/ }).click()
      await expectToast(s2, /Offline release/)
    })
  })

  test('11 candidates sit the exam and get receipts', async () => {
    for (const [k, cid] of [['cand1', 'C001'], ['cand2', 'C002']] as const) {
      const p = S[k]!
      const cand = `CAND-${cid}1`
      await timed(`candidate ${cid} login`, () => login(p, 'Candidate', cand, pins[cand]!))
      await p.getByRole('button', { name: /Begin examination/ }).click()
      await p.getByRole('radio').first().click()
      await expect(p.getByRole('radio').first()).toHaveAttribute('aria-checked', 'true')
      await p.getByRole('button', { name: /^Next/ }).click()
      await p.getByRole('radio').nth(1).click()
      await p.getByRole('button', { name: /Submit examination/ }).click()
      await p.getByRole('dialog').getByRole('button', { name: /^Submit$/ }).click()
      await expect(p.getByTestId('candidate-receipt')).toBeVisible({ timeout: 30_000 })
      await expect(p.getByTestId('candidate-receipt')).toContainText('Manifest SHA-256')
    }
  })

  test('12 C002 reconnects and synchronises', async () => {
    const p = S.s2!
    await nav(p, 'Offline Operations')
    await p.getByRole('button', { name: /Reconnect/ }).click()
    await expectToast(p, /Reconnect/)
    await timed('C002 sync', async () => {
      await p.getByRole('button', { name: /Synchronize/ }).click()
      await expectToast(p, /Synchronize/)
    })
  })

  test('13 investigator runs GhostTrace on a leak and GhostBrain records the incident', async () => {
    const p = S.inv!
    await login(p, 'Investigator', 'investigator.01', pw('investigator.01'))
    await nav(p, 'GhostTrace')
    await p.getByRole('button', { name: /Build rehearsal leak from a released paper/ }).click()
    await expect(p.getByText(/Synthetic leak for the rehearsal/)).toBeVisible({ timeout: 30_000 })
    await timed('GhostTrace investigate', async () => {
      await p.getByRole('button', { name: /Store evidence & investigate/ }).click()
      await expectToast(p, /Leak investigation/)
    })
    await nav(p, 'GhostBrain')
    await expect(p.getByText(/INC-/).first()).toBeVisible({ timeout: 30_000 })
  })
})
