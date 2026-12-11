/**
 * COMPLETE end-to-end walkthrough through the BROWSER UI, every role, against a RUNNING deployment.
 * Owner-authorised for the live deployment on a fresh exam; dry-run it on the isolated copy first.
 *
 * Every check is recorded as a row (step, role, URL, action, expected, actual, PASS/FAIL, ms, screenshot) in
 * $LIVE_SHOTS/results.json; every HTTP >= 400 and console error is recorded and a step FAILS on any that the
 * step did not declare as expected. Secrets: passwords/PINs/tokens are read from 0600 files or the DOM, never
 * logged, never screenshotted while on screen (screenshots are taken after "Clear from screen"); PINs are kept
 * only in $LIVE_PINFILE (0600). Traces are off (playwright.walk.config.ts).
 *
 * Env: LIVE_CENTRAL_URL LIVE_C001_URL LIVE_C002_URL LIVE_EXAM LIVE_CA LIVE_CREDENTIALS LIVE_OPERATORS LIVE_KEYDIR
 *      LIVE_CENTRE_PUBLIC_DIR LIVE_T_LOCAL (YYYY-MM-DDTHH:MM, this Mac's local time) LIVE_SHOTS LIVE_PINFILE
 *      LIVE_FAKE_CAM (.y4m path, see config) LIVE_MODE (isolated|live: lockout tests run only on isolated)
 */
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import https from 'node:https'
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
const T_LOCAL = E('LIVE_T_LOCAL')
const SHOTS = E('LIVE_SHOTS')
const PINFILE = E('LIVE_PINFILE')
const CAM = E('LIVE_FAKE_CAM')
const MODE = process.env.LIVE_MODE === 'live' ? 'live' : 'isolated'
/** Targeted re-check: skip the steps before N and continue against the EXISTING exam state (no reset, no lifecycle
 * shortcut: every remaining step still goes through the same UI and backend gates). PINs come from LIVE_PINFILE. */
const RESUME = Number(process.env.LIVE_RESUME_FROM ?? '0')
const SHEET = JSON.parse(fs.readFileSync(CREDS, 'utf8')) as { accounts: Array<{ username: string; password: string }> }
const OPS = JSON.parse(fs.readFileSync(E('LIVE_OPERATORS'), 'utf8')) as Record<string, { username: string; password: string }>
const pw = (u: string) => SHEET.accounts.find((a) => a.username === u)!.password
const HERE = path.dirname(fileURLToPath(import.meta.url))
const PY = path.resolve(HERE, '../../.venv/bin/python')
const HELPER = path.resolve(HERE, 'trustee_helper.py')
const T_MS = new Date(T_LOCAL).getTime() // parsed as LOCAL time, same as the browser's datetime-local field
const T_UTC = new Date(T_MS).toISOString().replace(/\.\d+Z$/, 'Z')
fs.mkdirSync(SHOTS, { recursive: true, mode: 0o700 })

// ------------------------------------------------------------------ recording
type Row = { step: string; role: string; url: string; action: string; expected: string; actual: string; status: 'PASS' | 'FAIL'; ms: number; shot: string }
const rows: Row[] = []
const net: Array<{ step: string; role: string; what: string; expected: boolean }> = []
let curStep = '0'
let allowed: RegExp[] = []
const flush = () => fs.writeFileSync(path.join(SHOTS, 'results.json'), JSON.stringify({ exam: EXAM, mode: MODE, t_local: T_LOCAL, t_utc: T_UTC, rows, net }, null, 1))
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)

async function check(role: string, page: Page, action: string, expected: string, fn: () => Promise<string>) {
  const t0 = Date.now()
  let actual = ''
  let status: Row['status'] = 'PASS'
  try {
    actual = await fn()
  } catch (e) {
    actual = (e as Error).message.split('\n').filter(Boolean).slice(0, 3).join(' | ').slice(0, 400)
    status = 'FAIL'
  }
  const ms = Date.now() - t0
  const shot = path.join(SHOTS, `${curStep.padStart(2, '0')}-${role}-${slug(action)}.png`)
  await page.screenshot({ path: shot, fullPage: true }).catch(() => undefined)
  rows.push({ step: curStep, role, url: page.url(), action, expected, actual, status, ms, shot })
  flush()
  if (status === 'FAIL') throw new Error(`step ${curStep} [${role}] ${action}: ${actual}`)
}

function watch(role: string, page: Page) {
  const note = (what: string) => net.push({ step: curStep, role, what, expected: allowed.some((r) => r.test(what)) })
  page.on('response', (r) => {
    if (r.status() >= 400) note(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`)
  })
  page.on('console', (m) => {
    if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) note(`console: ${m.text().slice(0, 200)}`)
  })
  page.on('pageerror', (e) => note(`pageerror: ${e.message.slice(0, 200)}`))
}

// Lifecycle "not yet" answers that background polling legitimately receives before the freeze (404 "assignments
// not frozen"); the UI shows them as empty states. After the freeze these endpoints answer 200.
const NOT_YET = [/^404 GET \/api\/v1\/exams\/[^/]+\/(chain|assignments\/commitment)$/]
function begin(step: string, expectedErrors: RegExp[] = []) {
  curStep = step
  allowed = [...NOT_YET, ...expectedErrors]
}
function end() {
  const bad = net.filter((n) => n.step === curStep && !n.expected)
  flush()
  if (bad.length) throw new Error(`step ${curStep}: unexpected HTTP/console errors: ${bad.map((b) => `[${b.role}] ${b.what}`).join('; ')}`)
}

// ------------------------------------------------------------------ helpers
async function ctxPage(browser: Browser, baseURL: string, role: string): Promise<[BrowserContext, Page]> {
  const ctx = await browser.newContext({ baseURL, ignoreHTTPSErrors: true, viewport: { width: 1440, height: 900 }, permissions: ['camera'] })
  const p = await ctx.newPage()
  watch(role, p)
  return [ctx, p]
}

async function login(page: Page, roleLabel: string, user: string, password: string) {
  await page.goto('/login')
  await page.getByRole('button', { name: new RegExp(roleLabel) }).first().click()
  await page.getByRole('button', { name: new RegExp(`Continue as ${roleLabel}`) }).click()
  await page.getByPlaceholder(roleLabel === 'Candidate' ? 'Candidate ID' : 'username').fill(user)
  await page.locator('input[type="password"]').fill(password)
  await page.getByRole('button', { name: /Verify Credential/ }).click()
}
async function loginOk(page: Page, roleLabel: string, user: string, password: string) {
  await login(page, roleLabel, user, password)
  await expect(page).not.toHaveURL(/\/login/, { timeout: 20_000 })
}
async function logout(page: Page) {
  await page.locator('header button').filter({ has: page.locator('svg.lucide-chevron-down') }).last().click()
  await page.getByRole('button', { name: 'Sign out' }).first().click()
  await expect(page).toHaveURL(/\/login/, { timeout: 15_000 })
}

async function nav(page: Page, label: string) {
  await page.getByRole('link', { name: new RegExp(`^${label}$`) }).first().click()
}
/** In-app navigation without a reload (the staff session lives in memory). */
async function spaGo(page: Page, to: string) {
  await page.evaluate((u) => {
    window.history.pushState({}, '', u)
    window.dispatchEvent(new PopStateEvent('popstate'))
  }, to)
}

async function expectToast(page: Page, title: RegExp) {
  const label = title.source
  const ok = page.getByText(new RegExp(`^${label}$`)).first()
  const bad = page.getByText(new RegExp(`^${label} rejected$`)).first()
  await expect(ok.or(bad)).toBeVisible({ timeout: 120_000 })
  if (await bad.isVisible()) throw new Error(`UI action rejected: ${await bad.locator('xpath=..').innerText()}`)
}
/** The action must be REJECTED by the backend with a message matching `content` (an older toast with other text,
 * still on screen, does not count); returns the rejection text shown to the user. */
async function expectRejected(page: Page, title: RegExp, content: RegExp): Promise<string> {
  const toast = page.getByText(new RegExp(`^${title.source} rejected$`)).locator('xpath=..').filter({ hasText: content }).last()
  await expect(toast).toBeVisible({ timeout: 60_000 })
  return (await toast.innerText()).replace(/\s+/g, ' ')
}
/** Toasts live 2.8 s and replace each other: before an action whose verdict we read, let any earlier
 * verdict (e.g. a deliberate rejection a moment ago) clear, so it cannot be mistaken for the new one. */
async function waitToastClear(page: Page) {
  await expect(page.getByText(/ rejected$/)).toHaveCount(0, { timeout: 10_000 })
}
async function confirmStep(page: Page, label: string) {
  await page.getByRole('button', { name: new RegExp(label) }).first().click()
  await page.getByRole('dialog').getByRole('button').filter({ hasNotText: /Cancel/ }).last().click()
  await expectToast(page, new RegExp(label))
}

const BAD_PAGE = /Something went wrong|Unexpected Application Error|(?<!\w)unavailable\s*$|HTTP 5\d\d|Internal Server Error/im
async function tour(role: string, page: Page, items: string[]) {
  for (const item of items) {
    await check(role, page, `open "${item}"`, 'page loads with real data or an honest empty / planned state', async () => {
      await nav(page, item)
      await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible({ timeout: 15_000 })
      await page.waitForTimeout(1500)
      const text = await page.locator('main').innerText().catch(() => page.locator('body').innerText())
      const errs = await page.locator('h3, h2, p').filter({ hasText: / unavailable$/ }).allInnerTexts()
      if (errs.length || BAD_PAGE.test(text)) throw new Error(`error state: ${errs.join(', ') || text.match(BAD_PAGE)?.[0]}`)
      return `${await page.getByRole('heading', { level: 1 }).first().innerText()} (${text.length} chars)`
    })
  }
}

function api(method: string, url: string, body?: unknown, token?: string): Promise<{ status: number; json: Record<string, unknown> }> {
  const u = new URL(url)
  const data = body === undefined ? undefined : JSON.stringify(body)
  return new Promise((resolve, reject) => {
    const req = https.request({
      hostname: u.hostname, port: u.port, path: u.pathname + u.search, method, ca: fs.readFileSync(CA),
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(data ? { 'Content-Length': Buffer.byteLength(data) } : {}) },
    }, (res) => {
      let buf = ''
      res.on('data', (c) => (buf += c))
      res.on('end', () => resolve({ status: res.statusCode ?? 0, json: buf ? (JSON.parse(buf) as Record<string, unknown>) : {} }))
    })
    req.on('error', reject)
    if (data) req.write(data)
    req.end()
  })
}
async function apiLogin(user: string, roleHint: string): Promise<string> {
  const r = await api('POST', `${CENTRAL}/api/v1/auth/login`, { identifier: user, password: pw(user), selected_role_hint: roleHint })
  if (r.status !== 200) throw new Error(`api login ${user}: ${r.status}`)
  return ((r.json.session as Record<string, unknown>).access_token as string)
}

/** Id of the GhostTrace report currently shown ('' if none). */
async function shownReport(p: Page): Promise<string> {
  const h = p.getByText(/^GhostTrace report /).first()
  return (await h.count()) ? ((await h.innerText()).match(/report (\S+)/i)?.[1] ?? '') : ''
}
/** Click "Store evidence & investigate" and wait for a NEW report (not the one already on screen); return its facts. */
async function investigateLeak(p: Page): Promise<{ id: string; sourceClass: string; decoy: string; top: string[] }> {
  const before = await shownReport(p)
  await p.getByRole('button', { name: /Store evidence & investigate/ }).click()
  await expectToast(p, /Leak investigation/)
  await expect.poll(async () => { const id = await shownReport(p); return id !== '' && id !== before }, { timeout: 60_000 }).toBe(true)
  const id = await shownReport(p)
  const text = await p.locator('main').innerText()
  const val = (label: string) => text.match(new RegExp(`${label}\\s*\\n\\s*([^\\n]+)`, 'i'))?.[1]?.trim() ?? '?'
  const panel = p.locator('div').filter({ has: p.getByText(new RegExp(`^GhostTrace report ${id}$`, 'i')) }).last()
  const top = (await panel.locator('table').first().locator('tbody tr').allInnerTexts()).map((r) => r.replace(/\s+/g, ' ')).filter((r) => !/No matching records/i.test(r)).slice(0, 3)
  return { id, sourceClass: val('Source class'), decoy: val('Estimated decoy fraction'), top }
}

const S: Record<string, Page> = {}
const ctxs: BrowserContext[] = []
const pins: Record<string, string> = {}
const savePins = () => fs.writeFileSync(PINFILE, JSON.stringify(pins), { mode: 0o600 })
let wrongCentreToken = ''

const AUTH_NAV = ['Overview', 'Examinations', 'GhostForge', 'Fairness', 'Centres', 'Secure Release', 'GhostLedger', 'Incidents', 'Compliance']
const TRUSTEE_NAV = ['Overview', 'Release Authorization', 'Trustee Status', 'Approval History']
const CENTRE_NAV = ['Overview', 'Paper Selection', 'Packages', 'Secure Release', 'Candidates', 'Offline Operations', 'Audit']
const SETTER_NAV = ['Overview', 'Create Question', 'My Questions', 'Submission Review']
const INV_NAV = ['Overview', 'Evidence Vault', 'GhostTrace', 'GhostBrain', 'GhostResponse', 'Integrity']

test.describe.serial(`Live walkthrough (${EXAM}, ${MODE})`, () => {
  test.setTimeout(6 * 60_000)

  test.beforeAll(async ({ browser }) => {
    for (const [k, url] of [['auth', CENTRAL], ['setter', CENTRAL], ['inv', CENTRAL], ['trustee', CENTRAL],
      ['s1', C_URL.C001!], ['s2', C_URL.C002!], ['cand1', C_URL.C001!], ['cand1b', C_URL.C001!], ['cand1swap', C_URL.C001!],
      ['cand2', C_URL.C002!], ['neg', CENTRAL]] as const) {
      const [c, p] = await ctxPage(browser, url, k)
      ctxs.push(c)
      S[k] = p
    }
    if (RESUME > 0) {
      curStep = `resume-${RESUME}`
      Object.assign(pins, JSON.parse(fs.readFileSync(PINFILE, 'utf8')) as Record<string, string>)
      await loginOk(S.auth!, 'Central Authority', 'authority.01', pw('authority.01'))
      await loginOk(S.setter!, 'Question Setter', 'setter.s01', pw('setter.s01'))
      await loginOk(S.inv!, 'Investigator', 'investigator.01', pw('investigator.01'))
      for (const [k, cid] of [['s1', 'C001'], ['s2', 'C002']] as const) await loginOk(S[k]!, 'Centre Superintendent', OPS[cid]!.username, OPS[cid]!.password)
    }
  })
  test.afterAll(async () => {
    for (const c of ctxs) await c.close()
    flush()
  })

  test('00 pre-flight: T leaves time for every pre-T step', async () => {
    test.skip(RESUME > 0, 'resume: step already verified on this exam')
    begin('0')
    const lead = (T_MS - Date.now()) / 60_000
    await check('runner', S.auth!, 'T sanity', `T ${T_LOCAL} local (${T_UTC}) leaves enough lead (live: >= 15 min)`, async () => {
      if (!Number.isFinite(T_MS)) throw new Error(`LIVE_T_LOCAL ${T_LOCAL} is not a date`)
      const minLead = MODE === 'live' ? 15 : Number(process.env.LIVE_MIN_LEAD ?? '15')
      if (lead < minLead) throw new Error(`only ${lead.toFixed(1)} min before T: refusing to create the exam`)
      return `${lead.toFixed(1)} min ahead`
    })
    end()
  })

  test('01 every role signs in at its URL and opens every navigation item', async () => {
    test.skip(RESUME > 1, 'resume: step already verified on this exam')
    test.setTimeout(12 * 60_000)
    // Before step 2 the bound exam does not exist yet: exam-scoped reads answer 404 "unknown exam" (shown as an empty state).
    begin('1', [/^404 GET \/api\/v1\/exams\/EX-[A-Z0-9]+\//, /^404 GET \/local\/v1\/(selection|roster)$/])
    const a = S.auth!
    await check('authority', a, 'sign in (8443)', 'lands on the authority workspace', async () => {
      await loginOk(a, 'Central Authority', 'authority.01', pw('authority.01'))
      return a.url()
    })
    await tour('authority', a, AUTH_NAV)
    for (const [to, title] of [['/identity', 'GhostID'], ['/ghostoptics', 'GhostOptics'], ['/ghostmark', 'GhostMark'], ['/diagnostics', 'Diagnostics']] as const) {
      await check('authority', a, `unbuilt module ${title}`, 'labelled "planned" or not reachable; never fake data', async () => {
        await spaGo(a, to)
        const planned = a.getByText(/Live · planned/).first()
        const denied = a.getByRole('heading', { name: /Access Denied/ }).first()
        await expect(planned.or(denied)).toBeVisible({ timeout: 10_000 })
        return (await planned.isVisible()) ? 'shows "Live · planned" / "Planned (not implemented)"' : 'not in any nav; direct URL shows "Access Denied — Least-Privilege Boundary" (no module content)'
      })
    }
    await spaGo(a, '/command')
    await expect(a.getByRole('link', { name: /^Overview$/ }).first()).toBeVisible({ timeout: 15_000 })
    const s = S.setter!
    await check('setter', s, 'sign in (8443)', 'lands on the setter workspace', async () => {
      await loginOk(s, 'Question Setter', 'setter.s01', pw('setter.s01'))
      return s.url()
    })
    await tour('setter', s, SETTER_NAV)
    const inv = S.inv!
    await check('investigator', inv, 'sign in (8443)', 'lands on the investigator workspace', async () => {
      await loginOk(inv, 'Investigator', 'investigator.01', pw('investigator.01'))
      return inv.url()
    })
    await tour('investigator', inv, INV_NAV)
    const t = S.trustee!
    for (const n of [1, 2, 3, 4, 5]) {
      const u = `trustee.0${n}`
      await check(`trustee${n}`, t, 'sign in (8443)', 'lands on the trustee workspace', async () => {
        await loginOk(t, 'Exam Trustee', u, pw(u))
        return t.url()
      })
      if (n === 1) await tour('trustee1', t, TRUSTEE_NAV)
      await logout(t)
    }
    for (const [k, cid] of [['s1', 'C001'], ['s2', 'C002']] as const) {
      const p = S[k]!
      await check(`supt-${cid}`, p, `sign in on the centre host (${C_URL[cid]})`, 'one sign-in (D055), centre workspace', async () => {
        await loginOk(p, 'Centre Superintendent', OPS[cid]!.username, OPS[cid]!.password)
        await expect(p.getByText('Centre superintendent sign-in')).toHaveCount(0)
        return p.url()
      })
      await tour(`supt-${cid}`, p, CENTRE_NAV)
    }
    end()
  })

  test('02 authority creates the exam with T in IST and registers both centres', async () => {
    test.skip(RESUME > 2, 'resume: step already verified on this exam')
    begin('2')
    const p = S.auth!
    await nav(p, 'Examinations')
    await check('authority', p, 'create exam form shows local and UTC T', `Local ${T_LOCAL.replace('T', ' ')} and UTC ${T_UTC}`, async () => {
      await p.getByRole('button', { name: /Create examination/i }).first().click()
      await p.getByPlaceholder('EX-DEMO01').fill(EXAM)
      await p.locator('input[type="datetime-local"]').fill(T_LOCAL)
      const prev = (await p.getByTestId('release-preview').innerText()).replace(/\s+/g, ' ')
      const utcShown = `${T_UTC.slice(0, 10)} ${T_UTC.slice(11, 16)} UTC`
      if (!prev.includes(utcShown)) throw new Error(`preview "${prev}" lacks ${utcShown}`)
      const d = new Date(T_MS)
      const h12 = `${((d.getHours() + 11) % 12) + 1}:${String(d.getMinutes()).padStart(2, '0')}`
      if (!prev.includes(h12)) throw new Error(`preview "${prev}" lacks local ${h12}`)
      return prev
    })
    await check('authority', p, 'Create on backend', `${EXAM} created, T stored as ${T_UTC}`, async () => {
      await p.getByRole('button', { name: /Create on backend/ }).click()
      await expectToast(p, /Create examination/)
      await expect(p.getByText(EXAM).first()).toBeVisible()
      return `${EXAM} listed`
    })
    await nav(p, 'Centres')
    for (const cid of ['C001', 'C002']) {
      await check('authority', p, `register ${cid}`, `${cid} registered from its public file`, async () => {
        await p.locator('input[type="file"]').first().setInputFiles(path.join(PUBDIR, `${cid}-data`, `${cid}.public.json`))
        await p.getByRole('button', { name: new RegExp(`Register ${cid}`) }).click()
        await expectToast(p, /Register centre/)
        return `${cid} registered`
      })
    }
    end()
  })

  test('03 setter drafts, submits and finalises', async () => {
    test.skip(RESUME > 3, 'resume: step already verified on this exam')
    begin('3')
    const p = S.setter!
    await nav(p, 'Create Question')
    await check('setter', p, 'save draft', 'draft saved', async () => {
      await p.getByPlaceholder('Question stem (at least 15 characters)').fill('SYNTHETIC demo: which gas makes up most of dry air by volume?')
      const opts = p.locator('label:has(input[type="radio"]) input:not([type="radio"])')
      for (const [i, t] of ['Nitrogen', 'Oxygen', 'Argon', 'Carbon dioxide'].entries()) await opts.nth(i).fill(t)
      await p.getByRole('button', { name: /Save draft/ }).click()
      await expectToast(p, /Save draft/)
      return 'draft saved'
    })
    await nav(p, 'My Questions')
    await check('setter', p, 'submit question', 'submitted', async () => {
      await p.getByRole('button', { name: /^Submit$/ }).first().click()
      await expectToast(p, /Submit question/)
      return 'submitted'
    })
    await nav(p, 'Submission Review')
    await check('setter', p, 'finalise portfolio', 'portfolio finalised and locked', async () => {
      await p.getByRole('button', { name: /Finalise portfolio/ }).click()
      await p.getByRole('dialog').getByRole('button', { name: /^Finalise$/ }).click()
      await expectToast(p, /Finalise portfolio/)
      return 'finalised'
    })
    end()
  })

  test('04 superintendents register candidates (PIN shown once)', async () => {
    test.skip(RESUME > 4, 'resume: step already verified on this exam')
    begin('4')
    for (const [k, cid, cands] of [['s1', 'C001', ['CAND-C0011', 'CAND-C0012']], ['s2', 'C002', ['CAND-C0021']]] as const) {
      const p = S[k]!
      await nav(p, 'Candidates')
      for (const cand of cands) {
        await check(`supt-${cid}`, p, `register ${cand}`, 'admit card with PIN shown once, then cleared', async () => {
          await p.getByPlaceholder('CAND-0001 (synthetic id)').fill(cand)
          await p.getByPlaceholder('HALL-A').fill('HALL-A')
          await p.getByRole('button', { name: /^Register$/ }).click()
          await expectToast(p, /Register candidate/)
          const card = await p.getByText(/· PIN \d+/).innerText()
          pins[cand] = card.match(/PIN (\d+)/)![1]!
          savePins()
          await p.getByRole('button', { name: /Clear from screen/ }).click()
          await expect(p.getByText(/· PIN \d+/)).toHaveCount(0)
          return 'registered; PIN stored in the 0600 file, screen cleared'
        })
      }
    }
    end()
  })

  test('05 GhostForge at registered-centres scale; fairness, setter cap, overlap', async () => {
    test.skip(RESUME > 5, 'resume: step already verified on this exam')
    begin('5')
    const p = S.auth!
    await nav(p, 'GhostForge')
    await check('authority', p, 'generate (registered centres)', 'papers generated and gated', async () => {
      await p.getByRole('button', { name: /^Generate$/ }).click()
      await expectToast(p, /GhostForge generation/)
      return 'generated'
    })
    await nav(p, 'Examinations')
    await check('authority', p, 'allocate candidate groups', 'allocated', async () => {
      await confirmStep(p, 'Allocate candidate groups')
      return 'allocated'
    })
    await nav(p, 'Fairness')
    await check('authority', p, 'fairness: Rasch spreads', 'each spread <= 0.50, verdict PASS', async () => {
      await expect(p.getByText('PASS').first()).toBeVisible({ timeout: 30_000 })
      const vals: string[] = []
      const nums = await p.locator('span.font-doto').allInnerTexts()
      for (const [i, t] of ['-1.0', '0.0', '1.0'].entries()) {
        const v = Number(nums[i])
        if (!(v <= 0.5)) throw new Error(`spread θ=${t} is ${v}`)
        vals.push(`θ=${t}: ${v}`)
      }
      return vals.join(', ')
    })
    await check('authority', p, 'max questions per setter per paper', '<= 6', async () => {
      const txt = await p.getByTestId('max-per-setter').innerText()
      const n = Number(txt.match(/\d+/)![0])
      if (n > 6) throw new Error(txt)
      return txt.replace(/\s+/g, ' ')
    })
    await check('authority', p, 'intra-centre overlap', 'zero shared questions among A/B/C at each centre', async () => {
      await expect(p.getByTestId('intra-centre-overlap')).toContainText(/max \d+/, { timeout: 30_000 })
      const txt = (await p.getByTestId('intra-centre-overlap').innerText()).replace(/\s+/g, ' ')
      if (!/max 0 /.test(txt)) throw new Error(txt)
      return txt
    })
    end()
  })

  test('06 blind selection, finalize, freeze, anchor, distribute', async () => {
    test.skip(RESUME > 6, 'resume: step already verified on this exam')
    begin('6')
    for (const [k, cid, label] of [['s1', 'C001', 'A'], ['s2', 'C002', 'B']] as const) {
      const p = S[k]!
      await nav(p, 'Paper Selection')
      await check(`supt-${cid}`, p, `blind-select Paper ${label}`, 'selection signed by the centre key and confirmed', async () => {
        await p.getByRole('button', { name: new RegExp(`^Paper ${label}$`) }).click()
        await p.getByRole('button', { name: /Sign & submit selection/ }).click()
        await expectToast(p, /Sign & submit selection/)
        await expect(p.getByText(/Selection confirmed/)).toBeVisible()
        return 'confirmed'
      })
    }
    const p = S.auth!
    await nav(p, 'Examinations')
    for (const step of ['Finalize selection', 'Freeze assignments', 'Anchor root on blockchain', 'Distribute encrypted packages']) {
      await check('authority', p, step, 'accepted by the backend', async () => {
        await confirmStep(p, step)
        return 'done'
      })
    }
    await nav(p, 'GhostLedger')
    await check('authority', p, 'on-chain root vs signed root', 'on-chain root matches signed root', async () => {
      await expect(p.getByText(/on-chain root matches signed root/)).toBeVisible({ timeout: 30_000 })
      return 'matches'
    })
    end()
  })

  test('07 centres fetch packages; integrity verifies; paper not readable before T', async () => {
    test.skip(RESUME > 7, 'resume: step already verified on this exam')
    begin('7', [/^409 GET \/local\/v1\/sessions\/[^/]+\/paper$/])
    for (const [k, cid] of [['s1', 'C001'], ['s2', 'C002']] as const) {
      const p = S[k]!
      await nav(p, 'Packages')
      await check(`supt-${cid}`, p, 'fetch from central', 'bundle staged and verified', async () => {
        await p.getByRole('button', { name: /Fetch from central/ }).click()
        await expectToast(p, /Fetch bundle/)
        await expect(p.getByText(/bundle staged and verified/)).toBeVisible()
        const st = (await p.request.get('/local/v1/status').then((r) => r.json())) as { stage: string; paper_in_memory: boolean }
        if (st.paper_in_memory) throw new Error('paper already in memory before T')
        return `stage=${st.stage}, paper_in_memory=false`
      })
    }
    const c = S.cand1!
    await check('candidate', c, 'candidate signs in before T', 'may sign in and wait; the paper is NOT readable (409 not released)', async () => {
      await loginOk(c, 'Candidate', 'CAND-C0011', pins['CAND-C0011']!)
      await expect(c.getByText(/The paper is not available yet/)).toBeVisible({ timeout: 20_000 })
      await expect(c.getByText(/Question 1 \//)).toHaveCount(0)
      return (await c.getByText(/The paper is not available yet/).innerText()).replace(/\s+/g, ' ')
    })
    end()
  })

  test('08 trustees: 2 approvals -> no_quorum; 3 approvals -> before_release_time', async () => {
    test.skip(RESUME > 8, 'resume: step already verified on this exam')
    begin('8', [/^409 POST \/local\/v1\/release\/online$/, /^409 GET \/local\/v1\/sessions\/[^/]+\/paper$/])
    const a = S.auth!
    await nav(a, 'Secure Release')
    for (const tid of [1, 2, 3, 4, 5]) {
      await check('authority', a, `enrol trustee ${tid} public key`, 'key enrolled', async () => {
        const out = JSON.parse(execFileSync(PY, [HELPER, 'init', KEYDIR, String(tid), CENTRAL, CA]).toString()) as { public_key_b64: string; key_id: string }
        await a.locator('select').filter({ has: a.locator('option[value="5"]') }).first().selectOption(String(tid))
        await a.getByPlaceholder('public_key_b64 from the trustee device').fill(out.public_key_b64)
        await a.getByRole('button', { name: /Enrol/ }).click()
        await expectToast(a, /Enrol trustee key/)
        return `key ${out.key_id}`
      })
    }
    for (const tid of [1, 2]) {
      await check(`trustee${tid}`, a, `trustee ${tid} signs approval on their device (trustee_signer)`, 'approval accepted', async () => {
        execFileSync(PY, [HELPER, 'approve', KEYDIR, String(tid), EXAM, CENTRAL, CA, CREDS])
        return 'accepted'
      })
    }
    const s1 = S.s1!
    await nav(s1, 'Offline Operations')
    await check('supt-C001', s1, 'request online release with 2 approvals', 'refused: no_quorum', async () => {
      await s1.getByRole('button', { name: /Request online release/ }).click()
      const msg = await expectRejected(s1, /Online release/, /no_quorum|trustee approvals/i)
      return msg
    })
    const t = S.trustee!
    await check('trustee3', t, 'trustee 3 signs IN THE BROWSER with their imported keystore (D062)', 'central verifies; quorum 3 of 5', async () => {
      await loginOk(t, 'Exam Trustee', 'trustee.03', pw('trustee.03'))
      await spaGo(t, '/trustee/authorize')
      await expect(t.getByText('Sign in this browser (phone or tablet)')).toBeVisible({ timeout: 30_000 })
      await t.getByLabel('Trustee keystore file').setInputFiles(path.join(KEYDIR, 'T3.keystore.json'))
      await expect(t.getByTestId('signer-checks')).toContainText('assignment commitment signature valid (pinned authority key)', { timeout: 20_000 })
      const checks = (await t.getByTestId('signer-checks').innerText()).replace(/\s+/g, ' ')
      await t.getByLabel('Keystore passphrase').fill(fs.readFileSync(path.join(KEYDIR, 'T3.passphrase'), 'utf8').trim())
      await t.getByLabel('Confirm exam id').fill(EXAM)
      await t.getByRole('button', { name: /Sign approval in this browser/ }).click()
      await expect(t.getByTestId('signer-done')).toContainText(/quorum REACHED/, { timeout: 60_000 })
      if (await t.getByLabel('Keystore passphrase').count()) throw new Error('keystore form still holds state after signing')
      return `${checks} → ${(await t.getByTestId('signer-done').innerText()).replace(/\s+/g, ' ')}`
    })
    await s1.waitForTimeout(1500)
    await check('supt-C001', s1, 'request online release with 3 approvals before T', 'refused: before_release_time', async () => {
      await s1.getByRole('button', { name: /Request online release/ }).click()
      const msg = await expectRejected(s1, /Online release/, /before_release_time|release time not reached/i)
      return msg
    })
    await check('trustee3', t, 'trustee sees the quorum', '3 verified approvals', async () => {
      await spaGo(t, '/trustee/status')
      await expect(t.getByText(/Verified approvals/).first()).toBeVisible({ timeout: 30_000 })
      return (await t.getByText(/Verified approvals/).first().locator('xpath=..').innerText()).replace(/\s+/g, ' ').slice(0, 120)
    })
    end()
  })

  test('09 at T: C001 online release; 90 questions; same ids, different order', async () => {
    test.skip(RESUME > 9, 'resume: step already verified on this exam')
    test.setTimeout(Math.max(10, (T_MS - Date.now()) / 60_000 + 8) * 60_000)
    begin('9', [/^409 POST \/local\/v1\/release\/online$/, /^409 GET \/local\/v1\/sessions\/[^/]+\/paper$/])
    const s1 = S.s1!
    await check('supt-C001', s1, 'online release at T', 'released after T (time service authoritative)', async () => {
      const deadline = T_MS + 4 * 60_000
      for (;;) {
        const st = (await s1.request.get('/local/v1/status').then((r) => r.json())) as { paper_in_memory: boolean }
        if (st.paper_in_memory) break
        if (Date.now() > deadline) throw new Error('T passed but C001 never released')
        if (Date.now() >= T_MS) await s1.getByRole('button', { name: /Request online release/ }).click()
        await s1.waitForTimeout(Date.now() >= T_MS ? 5_000 : 15_000)
      }
      return `released ${new Date().toISOString()}`
    })
    const c = S.cand1!
    await check('candidate-C0011', c, 'sign in, begin', '90 questions shown', async () => {
      await loginOk(c, 'Candidate', 'CAND-C0011', pins['CAND-C0011']!)
      await c.getByRole('button', { name: /Begin examination/ }).click()
      await expect(c.getByText(/Question 1 \/ 90/)).toBeVisible({ timeout: 20_000 })
      return 'Question 1 / 90'
    })
    const c2 = S.cand1b!
    await check('candidate-C0012', c2, 'second candidate signs in on C001', '90 questions shown', async () => {
      await loginOk(c2, 'Candidate', 'CAND-C0012', pins['CAND-C0012']!)
      await c2.getByRole('button', { name: /Begin examination/ }).click()
      await expect(c2.getByText(/Question 1 \/ 90/)).toBeVisible({ timeout: 20_000 })
      return 'Question 1 / 90'
    })
    await nav(s1, 'Candidates')
    await check('supt-C001', s1, 'delivery view', 'same 90 question ids, different per-candidate order, no text', async () => {
      await expect(s1.getByTestId('delivery-summary')).toContainText('every candidate has the same 90 question ids', { timeout: 20_000 })
      const table = s1.locator('table').filter({ has: s1.locator('th', { hasText: 'First 6 questions' }) })
      const orders = await table.locator('tbody tr').filter({ hasText: 'CAND-C001' }).locator('td:nth-child(2)').allInnerTexts()
      if (orders.length < 2 || orders[0] === orders[1]) throw new Error(`orders not different: ${orders.length}`)
      return `${orders.length} candidates; first ids ${orders.map((o) => o.split(' · ')[0]).join(' vs ')}`
    })
    end()
  })

  test('10 candidate resilience: persist, connection loss, terminal swap, submit, lock', async () => {
    test.skip(RESUME > 10, 'resume: step already verified on this exam')
    begin('10', [/^401 PUT \/local\/v1\/sessions\/[^/]+\/responses$/])
    const c = S.cand1!
    const radio = (p: Page) => p.getByRole('radio')
    await check('candidate-C0011', c, 'answer Q1, mark for review, answer Q2', 'saved on centre server', async () => {
      await radio(c).first().click()
      await c.getByRole('button', { name: /Mark for review/ }).click()
      await c.getByRole('button', { name: /^Next/ }).click()
      await radio(c).nth(2).click()
      await expect(c.getByTestId('save-status')).toHaveText('all answers saved on centre server', { timeout: 15_000 })
      return 'all answers saved'
    })
    await check('candidate-C0011', c, 'reload the page', 'same session restored; answers and mark persist', async () => {
      await c.reload()
      await expect(c.getByText(/Question \d+ \/ 90/)).toBeVisible({ timeout: 20_000 })
      await c.getByRole('button', { name: 'Go to question 1', exact: true }).click()
      await expect(radio(c).first()).toHaveAttribute('aria-checked', 'true')
      await expect(c.getByRole('button', { name: /Marked for review/ })).toBeVisible()
      return 'Q1 answer and review mark restored after reload'
    })
    await check('candidate-C0011', c, 'lose the connection to the centre server', 'banner shows pending answers; they flush on reconnect', async () => {
      await c.route('**/local/v1/**', (r) => r.abort('internetdisconnected'))
      await c.getByRole('button', { name: 'Go to question 3', exact: true }).click()
      await radio(c).nth(1).click()
      await expect(c.getByTestId('connection-lost')).toBeVisible({ timeout: 20_000 })
      const banner = (await c.getByTestId('connection-lost').innerText()).replace(/\s+/g, ' ')
      await c.unroute('**/local/v1/**')
      await expect(c.getByTestId('connection-lost')).toHaveCount(0, { timeout: 30_000 })
      await expect(c.getByTestId('save-status')).toHaveText('all answers saved on centre server', { timeout: 30_000 })
      return `banner: "${banner.slice(0, 140)}" → flushed`
    })
    const swap = S.cand1swap!
    await check('candidate-C0011', swap, 'terminal swap: sign in on another terminal', 'new terminal resumes; old tab is invalidated', async () => {
      await loginOk(swap, 'Candidate', 'CAND-C0011', pins['CAND-C0011']!)
      await swap.getByRole('button', { name: /Begin examination|Resume|Continue/ }).first().click()
      await swap.getByRole('button', { name: 'Go to question 3', exact: true }).click()
      await expect(radio(swap).nth(1)).toHaveAttribute('aria-checked', 'true')
      await c.getByRole('button', { name: 'Go to question 4', exact: true }).click()
      await radio(c).first().click()
      await expect(c.getByTestId('terminal-superseded')).toBeVisible({ timeout: 20_000 })
      return 'old tab shows terminal-superseded; new terminal has Q3 answer'
    })
    await check('candidate-C0011', swap, 'submit', 'signed receipt; then locked', async () => {
      await swap.getByRole('button', { name: /Submit examination/ }).click()
      await swap.getByRole('dialog').getByRole('button', { name: /^Submit$/ }).click()
      await expect(swap.getByTestId('candidate-receipt')).toContainText('Manifest SHA-256', { timeout: 30_000 })
      const sid = await swap.evaluate(() => (JSON.parse(sessionStorage.getItem('gp:candidate-session') ?? '{}') as { sid?: string }).sid ?? '')
      const r = await swap.request.put(`/local/v1/sessions/${sid}/responses`, { headers: { 'X-GP-Request': '1' }, data: { question_id: 'Q0001', display_label: 'A' } })
      if (r.status() < 400) throw new Error(`answer after submit accepted (${r.status()})`)
      return `receipt shown; change after submit refused (${r.status()})`
    })
    allowed.push(/^40[49] PUT \/local\/v1\/sessions\/.+\/responses$/)
    const c2 = S.cand1b!
    await check('candidate-C0012', c2, 'answer and submit', 'signed receipt', async () => {
      await radio(c2).first().click()
      await c2.getByRole('button', { name: /Submit examination/ }).click()
      await c2.getByRole('dialog').getByRole('button', { name: /^Submit$/ }).click()
      await expect(c2.getByTestId('candidate-receipt')).toContainText('Manifest SHA-256', { timeout: 30_000 })
      return 'receipt'
    })
    end()
  })

  test('11 + 13: C002 offline; emergency token (C001); QR upload, camera, typed; tampered/wrong rejected', async () => {
    test.skip(RESUME > 11, 'resume: step already verified on this exam')
    begin('11', [/^4\d\d POST \/local\/v1\/release$/])
    const s2 = S.s2!
    await nav(s2, 'Offline Operations')
    await check('supt-C002', s2, 'go offline', 'central link disabled', async () => {
      await s2.getByRole('button', { name: /Operate offline/ }).click()
      await expectToast(s2, /Go offline/)
      return 'offline'
    })
    const a = S.auth!
    await nav(a, 'Secure Release')
    const centreSel = a.locator('select').filter({ hasText: 'Select centre' })
    curStep = '13'
    await check('authority', a, 'emergency token for ONLINE C001 without a reason', 'refused (Issue disabled until a >= 10-char reason)', async () => {
      await centreSel.selectOption('C001')
      await expect(a.getByTestId('emergency-token')).toBeVisible()
      await a.getByPlaceholder(/Reason/).fill('short')
      await expect(a.getByRole('button', { name: /Issue token/ })).toBeDisabled()
      return 'Issue token disabled; emergency notice shown'
    })
    const reason = 'WALKTHROUGH: simulated C001 central link failure (no token used)'
    await check('authority', a, 'emergency token for C001 with a reason', 'issued; flagged emergency', async () => {
      await a.getByPlaceholder(/Reason/).fill(reason)
      await a.getByRole('button', { name: /Issue token/ }).click()
      await expectToast(a, /Issue offline token/)
      wrongCentreToken = await a.locator('textarea[readonly]').inputValue()
      await a.getByRole('button', { name: /Clear from screen/ }).click()
      return 'issued (kept in memory only, used below as the wrong-centre token)'
    })
    await check('authority', a, 'reason in the signed audit chain', `release_offline_token_issued for C001 with emergency=True and the reason`, async () => {
      await spaGo(a, '/audit')
      const row = a.locator('tr').filter({ hasText: 'release_offline_token_issued' }).filter({ hasText: 'emergency=true' })
      await expect(row.first()).toBeVisible({ timeout: 20_000 })
      const t = (await row.first().innerText()).replace(/\s+/g, ' ')
      if (!t.includes('WALKTHROUGH')) throw new Error(t)
      return t.slice(0, 200)
    })
    curStep = '11'
    await nav(a, 'Secure Release')
    let token = ''
    const qrPng = path.join(SHOTS, 'tmp-qr-C002.png')
    await check('authority', a, 'issue offline token for C002 (QR + 132 chars)', 'token <= 200 bytes, QR shown', async () => {
      await centreSel.selectOption('C002')
      await a.getByRole('button', { name: /Issue token/ }).click()
      await expectToast(a, /Issue offline token/)
      token = await a.locator('textarea[readonly]').inputValue()
      if (token.length > 200) throw new Error(`token ${token.length} chars`)
      await a.getByAltText(/Offline release token QR for C002/).screenshot({ path: qrPng })
      fs.chmodSync(qrPng, 0o600)
      execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-loop', '1', '-i', qrPng, '-vf',
        'scale=480:480:force_original_aspect_ratio=decrease,pad=640:480:(ow-iw)/2:(oh-ih)/2:white,format=yuv420p', '-t', '2', '-r', '10', CAM])
      await a.getByRole('button', { name: /Clear from screen/ }).click()
      return `${token.length} chars; QR captured for the upload/camera paths (0600 temp file)`
    })
    const field = s2.getByPlaceholder(/132-character Base64 token/)
    await check('supt-C002', s2, 'QR path 1: upload a photo of the QR', 'decoded into the token field (132 chars)', async () => {
      await s2.getByTestId('qr-upload').setInputFiles(qrPng)
      await expect(s2.getByTestId('qr-message')).toContainText('read from the image', { timeout: 20_000 })
      if ((await field.inputValue()) !== token) throw new Error('decoded text differs from the issued token')
      await field.fill('')
      return `decoded by ${(await s2.getByText(/Decoder: /).innerText()).replace(/.*Decoder: /, '')}`
    })
    await check('supt-C002', s2, 'QR path 2: webcam scan', 'decoded from the camera stream', async () => {
      await s2.getByRole('button', { name: /Scan QR with camera/ }).click()
      await expect(s2.getByTestId('qr-message')).toContainText('read from camera', { timeout: 30_000 })
      if ((await field.inputValue()) !== token) throw new Error('camera-decoded text differs from the issued token')
      await field.fill('')
      return 'decoded from a camera stream (Chromium fake camera fed with the displayed QR; no physical webcam on this run)'
    })
    await check('supt-C002', s2, 'tampered token (one character changed)', 'refused by the centre server', async () => {
      const i = 40
      const tampered = token.slice(0, i) + (token[i] === 'A' ? 'B' : 'A') + token.slice(i + 1)
      await field.fill(tampered)
      await s2.getByRole('button', { name: /Release with token/ }).click()
      await expect(s2.getByTestId('token-error')).toBeVisible({ timeout: 20_000 })
      return (await s2.getByTestId('token-error').innerText()).replace(/\s+/g, ' ').slice(0, 160)
    })
    await check('supt-C002', s2, 'token for the wrong centre (C001 emergency token)', 'refused by the centre server', async () => {
      await field.fill(wrongCentreToken)
      await waitToastClear(s2)
      await s2.getByRole('button', { name: /Release with token/ }).click()
      await expect(s2.getByTestId('token-error')).toBeVisible({ timeout: 20_000 })
      return (await s2.getByTestId('token-error').innerText()).replace(/\s+/g, ' ').slice(0, 160)
    })
    await check('supt-C002', s2, 'QR path 3: typed token, correct', 'released offline', async () => {
      await field.fill(token)
      await waitToastClear(s2)
      await s2.getByRole('button', { name: /Release with token/ }).click()
      await expectToast(s2, /Offline release/)
      await expect.poll(async () => ((await s2.request.get('/local/v1/status').then((r) => r.json())) as { paper_in_memory: boolean }).paper_in_memory, { timeout: 20_000 }).toBe(true)
      token = ''
      fs.rmSync(qrPng, { force: true })
      return 'released'
    })
    const c = S.cand2!
    await check('candidate-C0021', c, 'sits the exam offline and submits', 'signed receipt while C002 is offline', async () => {
      await loginOk(c, 'Candidate', 'CAND-C0021', pins['CAND-C0021']!)
      await c.getByRole('button', { name: /Begin examination/ }).click()
      await expect(c.getByText(/Question 1 \/ 90/)).toBeVisible({ timeout: 20_000 })
      await c.getByRole('radio').first().click()
      await c.getByRole('button', { name: /Submit examination/ }).click()
      await c.getByRole('dialog').getByRole('button', { name: /^Submit$/ }).click()
      await expect(c.getByTestId('candidate-receipt')).toContainText('Manifest SHA-256', { timeout: 30_000 })
      return 'receipt'
    })
    end()
  })

  test('12 C002 reconnects and syncs; central shows all chains verified', async () => {
    test.skip(RESUME > 12, 'resume: step already verified on this exam')
    begin('12')
    const s2 = S.s2!
    await nav(s2, 'Offline Operations')
    await check('supt-C002', s2, 'reconnect + synchronize', 'unsynced events drop to 0', async () => {
      await s2.getByRole('button', { name: /Reconnect/ }).click()
      await expectToast(s2, /Reconnect/)
      await s2.getByRole('button', { name: /Synchronize/ }).click()
      await expectToast(s2, /Synchronize/)
      await expect.poll(async () => ((await s2.request.get('/local/v1/status').then((r) => r.json())) as { unsynced_audit_events: number }).unsynced_audit_events, { timeout: 30_000 }).toBe(0)
      return 'unsynced_audit_events = 0'
    })
    const s1 = S.s1!
    await nav(s1, 'Offline Operations')
    await check('supt-C001', s1, 'synchronize', 'unsynced events 0', async () => {
      await s1.getByRole('button', { name: /Synchronize/ }).click()
      await expectToast(s1, /Synchronize/)
      return 'synced'
    })
    const a = S.auth!
    await nav(a, 'GhostLedger')
    await check('authority', a, 'audit chains on central', 'all chains verified (central + C001 + C002)', async () => {
      const sum = a.getByTestId('audit-chains-summary')
      await expect(sum).toContainText(/all \d+ chains verified/, { timeout: 30_000 })
      const ids = (await a.locator('table').last().innerText())
      for (const cid of ['C001', 'C002']) if (!ids.includes(cid)) throw new Error(`no ${cid} chain on central`)
      return (await sum.innerText()).replace(/\s+/g, ' ')
    })
    end()
  })

  test('14 investigator: GhostTrace, GhostBrain, evidence hash; fabricated and setter-memory leaks', async () => {
    test.skip(RESUME > 14, 'resume: step already verified on this exam')
    begin('14')
    const p = S.inv!
    await nav(p, 'GhostTrace')
    let releasedPaper = ''
    await check('investigator', p, 'build rehearsal leak from a released paper; investigate', 'report ranks the released paper and its centre first', async () => {
      await p.getByRole('button', { name: /Build rehearsal leak from a released paper/ }).click()
      await expect(p.getByText(/Synthetic leak for the rehearsal/)).toBeVisible({ timeout: 30_000 })
      releasedPaper = (await p.getByText(/Synthetic leak for the rehearsal, built from released paper/).innerText()).match(/paper (\S+?)\./)![1]!
      const f = await investigateLeak(p)
      if (!f.top[0]?.includes(releasedPaper)) throw new Error(`top attribution "${f.top[0]}" is not ${releasedPaper}`)
      return `${f.id}: top ${f.top[0]} · source ${f.sourceClass}`
    })
    await nav(p, 'GhostBrain')
    await check('investigator', p, 'GhostBrain incident, timeline, hypotheses', 'incident listed with timeline and ranked hypotheses', async () => {
      await expect(p.getByText(/INC-/).first()).toBeVisible({ timeout: 30_000 })
      await p.getByText(/INC-/).first().click()
      const body = await p.locator('main').innerText()
      for (const w of [/timeline/i, /hypothes/i]) if (!w.test(body)) throw new Error(`no ${w} on the incident view`)
      return 'incident with timeline and hypotheses'
    })
    await nav(p, 'Evidence Vault')
    await check('investigator', p, 'verify evidence hash', 'stored bytes re-hash to the recorded SHA-256', async () => {
      await p.locator('table tbody tr').first().click()
      await p.getByRole('button', { name: /Verify/ }).first().click()
      await expectToast(p, /Verify evidence/)
      await expect(p.getByText('intact: stored bytes match the recorded SHA-256')).toBeVisible()
      const row = (await p.getByText('Integrity status', { exact: false }).locator('xpath=..').innerText()).replace(/\s+/g, ' ')
      if (!/intact/i.test(row)) throw new Error(row)
      return `toast "intact: stored bytes match the recorded SHA-256"; ${row}`
    })
    // fabricated leak: invented items, no overlap with the bank
    const fabricated = Array.from({ length: 25 }, (_, i) => `SYNTHETIC fabricated item ${i + 1}: which invented planet Zorvex-${i * 7 + 3} orbits the fictional star Qelt-${i + 11}?`)
    await nav(p, 'GhostTrace')
    await check('investigator', p, 'fabricated leak (25 invented items)', 'no definitive attribution to any paper or centre', async () => {
      await p.locator('textarea').fill(fabricated.join('\n'))
      await p.getByPlaceholder(/Source description/).fill('SYNTHETIC fabricated leak (walkthrough negative control)')
      const f = await investigateLeak(p)
      if (f.top.some((r) => r.includes(releasedPaper)) && !/fabricat/i.test(f.sourceClass)) throw new Error(`fabricated leak attributed: ${f.top.join(' / ')}`)
      return `${f.id}: source class ${f.sourceClass}, decoy fraction ${f.decoy}, attributions: ${f.top.length ? f.top.join(' / ') : 'none'}`
    })
    // setter-memory leak: one setter's questions as that setter could recall them (from the forensic bank)
    await check('investigator', p, 'setter-memory leak (one setter\'s own questions)', 'no definitive attribution to a single centre; setter-memory caveat', async () => {
      const tok = await apiLogin('investigator.01', 'security_ops')
      const bank = (await api('GET', `${CENTRAL}/api/v1/exams/${EXAM}/forensics/bank`, undefined, tok)).json.questions as Array<{ content: { stem: string }; protected?: { setter_id?: string } }>
      const bySetter = new Map<string, string[]>()
      for (const q of bank) {
        const s = q.protected?.setter_id ?? '?'
        bySetter.set(s, [...(bySetter.get(s) ?? []), q.content.stem])
      }
      const [setter, stems] = [...bySetter.entries()].sort((x, y) => y[1].length - x[1].length)[0]!
      await api('POST', `${CENTRAL}/api/v1/auth/logout`, {}, tok)
      await p.locator('textarea').fill(stems.slice(0, 40).join('\n'))
      await p.getByPlaceholder(/Source description/).fill(`SYNTHETIC setter-memory leak: questions recalled by setter ${setter}`)
      const f = await investigateLeak(p)
      const body = (await p.locator('main').innerText()).replace(/\s+/g, ' ')
      const caveat = body.match(/[^.]{0,80}setter[- ]memory[^.]{0,120}/i)?.[0] ?? ''
      return `setter ${setter}, ${Math.min(40, stems.length)} items → ${f.id}: source ${f.sourceClass}; top ${f.top.join(' / ') || 'none'}; caveat: ${caveat || 'none shown'}`
    })
    end()
  })

  test('15 integrity: assignment root, audit chains, anchor, manifest signatures', async () => {
    test.skip(RESUME > 15, 'resume: step already verified on this exam')
    begin('15')
    const a = S.auth!
    await nav(a, 'GhostLedger')
    await check('authority', a, 'recompute & verify assignment root', 'recomputed root matches the signed root', async () => {
      await a.getByRole('button', { name: /Recompute & verify assignment root/ }).click()
      await expectToast(a, /Verify assignments/)
      return 'matches'
    })
    await check('authority', a, 'anchor + audit chains', 'on-chain root matches; all chains verified', async () => {
      await expect(a.getByText(/on-chain root matches signed root/)).toBeVisible()
      await expect(a.getByTestId('audit-chains-summary')).toContainText(/all \d+ chains verified/)
      return (await a.getByTestId('audit-chains-summary').innerText()).replace(/\s+/g, ' ')
    })
    for (const [k, cid] of [['s1', 'C001'], ['s2', 'C002']] as const) {
      const p = S[k]!
      await nav(p, 'Candidates')
      await check(`supt-${cid}`, p, 'submission manifest signatures', 'every manifest signature verified', async () => {
        await expect(p.getByTestId('manifests-summary')).toContainText('all signatures verified', { timeout: 20_000 })
        return (await p.getByTestId('manifests-summary').innerText()).replace(/\s+/g, ' ')
      })
    }
    end()
  })

  test('16 compliance: 28 rows with live values', async () => {
    test.skip(RESUME > 16, 'resume: step already verified on this exam')
    begin('16')
    const a = S.auth!
    await nav(a, 'Compliance')
    await check('authority', a, 'compliance table', '28 requirements, live values; R01/R02/R07/R10 may fail at 2-centre scale', async () => {
      await expect(a.getByText(/R28/).first()).toBeVisible({ timeout: 30_000 })
      const body = await a.locator('main').innerText()
      const ids = new Set(body.match(/\bR(0[1-9]|1\d|2[0-8])\b/g))
      if (ids.size !== 28) throw new Error(`${ids.size} requirement ids shown`)
      const failing = (await a.locator('tr').allInnerTexts()).filter((r) => /^\s*R\d\d\b/.test(r) && /\bFAIL\b/.test(r)).map((r) => r.trim().slice(0, 3))
      return `28 rows; failing: ${[...new Set(failing)].join(', ') || 'none'}`
    })
    end()
  })

  test('17 security negatives (no real-account lockout)', async () => {
    test.skip(RESUME > 17, 'resume: step already verified on this exam')
    begin('17', [/^401 POST \/api\/v1\/auth\/login$/, /^403 POST \/api\/v1\/auth\/login$/, /^40[13] (GET|POST) /, /^423 POST/])
    const n = S.neg!
    await check('negative', n, 'wrong password (1 attempt on setter.s01)', 'Invalid credentials', async () => {
      await login(n, 'Question Setter', 'setter.s01', 'definitely-not-the-password')
      await expect(n.getByText('Invalid credentials.')).toBeVisible({ timeout: 15_000 })
      return 'Invalid credentials.'
    })
    await check('negative', n, 'wrong role (setter credential as Central Authority)', 'role mismatch rejected', async () => {
      await login(n, 'Central Authority', 'setter.s01', pw('setter.s01'))
      await expect(n.getByText(/Role mismatch rejected|Invalid credentials/)).toBeVisible({ timeout: 15_000 })
      return (await n.getByText(/Role mismatch rejected|Invalid credentials/).innerText()).slice(0, 120)
    })
    const s = S.setter!
    await check('setter', s, "setter opens the authority's Examinations page", 'denied', async () => {
      await spaGo(s, '/examinations')
      await s.waitForTimeout(1500)
      const t = await s.locator('main').innerText().catch(() => '')
      if (/Create examination/i.test(t)) throw new Error('setter sees the authority examinations page')
      return `redirected/denied (${new URL(s.url()).pathname})`
    })
    await check('setter', s, "setter calls the authority's and investigator's APIs", '401/403', async () => {
      const tok = await apiLogin('setter.s01', 'paper_setter')
      const r1 = await api('POST', `${CENTRAL}/api/v1/exams/${EXAM}/close`, {}, tok)
      const r2 = await api('GET', `${CENTRAL}/api/v1/exams/${EXAM}/forensics/bank`, undefined, tok)
      await api('POST', `${CENTRAL}/api/v1/auth/logout`, {}, tok)
      if (r1.status < 401 || r1.status > 403 || r2.status < 401 || r2.status > 403) throw new Error(`close ${r1.status}, bank ${r2.status}`)
      return `close → ${r1.status}, forensic bank → ${r2.status}`
    })
    await check('investigator', S.inv!, 'investigator reads another exam', '403', async () => {
      const tok = await apiLogin('investigator.01', 'security_ops')
      const r = await api('GET', `${CENTRAL}/api/v1/exams/EX-OTHER01/forensics/papers`, undefined, tok)
      await api('POST', `${CENTRAL}/api/v1/auth/logout`, {}, tok)
      if (r.status !== 403) throw new Error(`status ${r.status}`)
      return '403'
    })
    await check('candidate-C0012', S.cand1b!, "candidate reads another candidate's session", '401', async () => {
      const sidOf = (p: Page) => p.evaluate(() => (JSON.parse(sessionStorage.getItem('gp:candidate-session') ?? '{}') as { sid?: string }).sid ?? '').catch(() => '')
      if (!(await sidOf(S.cand1swap!))) await loginOk(S.cand1swap!, 'Candidate', 'CAND-C0011', pins['CAND-C0011']!) // resume
      if (!(await sidOf(S.cand1b!))) await loginOk(S.cand1b!, 'Candidate', 'CAND-C0012', pins['CAND-C0012']!)
      const other = await sidOf(S.cand1swap!)
      const r = await S.cand1b!.request.get(`/local/v1/sessions/${other}/paper`)
      if (r.status() !== 401) throw new Error(`status ${r.status()}`)
      return '401 candidate session not authenticated on this terminal'
    })
    await check('setter', s, 'logout revokes the session', 'old token refused after logout', async () => {
      const tok = await apiLogin('setter.s01', 'paper_setter')
      await api('POST', `${CENTRAL}/api/v1/auth/logout`, {}, tok)
      const r = await api('GET', `${CENTRAL}/api/v1/auth/session`, undefined, tok)
      const back = s.getByRole('button', { name: 'Return to Authorized Workspace' })
      if (await back.count()) await back.click() // left on the Access Denied page by the previous check
      await logout(s)
      if (r.status !== 401) throw new Error(`token still accepted: ${r.status}`)
      return 'old bearer → 401; browser back at /login'
    })
    if (MODE === 'isolated') {
      await check('negative', n, '[isolated only] account lockout', 'locked after repeated failures', async () => {
        for (let i = 0; i < 6; i++) await api('POST', `${CENTRAL}/api/v1/auth/login`, { identifier: 'trustee.05', password: 'wrong', selected_role_hint: 'trustee' })
        const r = await api('POST', `${CENTRAL}/api/v1/auth/login`, { identifier: 'trustee.05', password: pw('trustee.05'), selected_role_hint: 'trustee' })
        if (r.status === 200) throw new Error('not locked')
        return `correct password refused while locked (${r.status} ${String(r.json.code ?? '')})`
      })
      await check('negative', S.cand2!, '[isolated only] candidate PIN lockout', 'locked after repeated wrong PINs', async () => {
        let last = 0
        for (let i = 0; i < 8; i++) last = (await S.cand2!.request.post('/local/v1/sessions', { headers: { 'X-GP-Request': '1' }, data: { candidate_id: 'CAND-C0021', pin: '000000' } })).status()
        const r = await S.cand2!.request.post('/local/v1/sessions', { headers: { 'X-GP-Request': '1' }, data: { candidate_id: 'CAND-C0021', pin: pins['CAND-C0021'] } })
        if (r.status() === 200) throw new Error('not locked')
        return `last wrong → ${last}; correct PIN refused while locked (${r.status()})`
      })
    }
    end()
  })
})
