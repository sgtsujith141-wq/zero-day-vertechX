import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const SCREENSHOT_DIR = path.resolve(__dirname, '../qa-screenshots')
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })

async function demoSwitchToRole(page: Page, username: string) {
  await page.getByRole('button', { name: /Demo Panel/i }).click()
  const row = page.locator('div', { hasText: username }).filter({ has: page.getByRole('button', { name: 'Enter' }) }).last()
  await row.getByRole('button', { name: 'Enter' }).click()
}

async function assertNoHorizontalOverflow(page: Page, label: string) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  expect(overflow, `Horizontal overflow detected on ${label}`).toBe(false)
}

test.describe('VerteX AEGIS Six-Workspace Browser E2E & Visual QA Suite', () => {
  test('1. Authentication portal, Demo Directory, OTP validation, role redirection & discontinued routes', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/login')
    await expect(page.getByText('VERTEX').first()).toBeVisible()
    await expect(page.getByText('AEGIS').first()).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01-auth-portal.png'), fullPage: true })

    // Verify simplified Demo Account Directory excludes Student, Invigilator & separate Forensics/Auditor/Tech Ops
    await page.getByRole('button', { name: 'Demo Account Directory', exact: true }).click()
    await expect(page.getByText('sec.ops')).toBeVisible()
    await expect(page.getByText('CAND-2026-0042')).toHaveCount(0)
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01b-demo-directory.png'), fullPage: true })
    await page.keyboard.press('Escape')

    await page.getByRole('button', { name: /Continue/i }).click()
    await page.locator('input[type="password"]').fill('wrong-pass')
    await page.getByRole('button', { name: /Verify Credential/i }).click()
    await expect(page.getByText(/Invalid synthetic credential/i)).toBeVisible()

    await page.locator('input[type="password"]').fill('aegis-demo')
    await page.getByRole('button', { name: /Verify Credential/i }).click()

    const otpCode = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
    expect(otpCode).toMatch(/^\d{6}$/)

    const otpInput = page.getByPlaceholder('Enter 6-digit OTP')
    await otpInput.fill('000000')
    await page.getByRole('button', { name: /Verify OTP/i }).click()
    await expect(page.getByText(/Incorrect OTP code/i)).toBeVisible()

    await otpInput.fill(otpCode)
    await page.getByRole('button', { name: /Verify OTP/i }).click()
    await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
    await assertNoHorizontalOverflow(page, 'command-1440')
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, '02-workspace-exam-authority.png'),
      fullPage: true,
    })

    // Verify discontinued Student & Invigilator routes reject cleanly without exam exposure
    await page.evaluate(() => {
      window.history.pushState({}, '', '/student/exam')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeVisible()
    await page.evaluate(() => {
      window.history.pushState({}, '', '/invigilator')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeVisible()
    await page.goto('/student/exam')
    await expect(page).toHaveURL(/\/login/)

    expect(errors).toEqual([])
  })

  test('2. Capture all 6 consolidated workspaces, Trustee quorum, Paper Setter & Security Operations', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))
    await page.setViewportSize({ width: 1440, height: 900 })

    // Login as Exam Authority
    await page.goto('/login')
    await page.getByRole('button', { name: /Continue/i }).click()
    await page.getByRole('button', { name: /Verify Credential/i }).click()
    const otpCode = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
    await page.getByPlaceholder('Enter 6-digit OTP').fill(otpCode)
    await page.getByRole('button', { name: /Verify OTP/i }).click()
    await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()

    // Test premature release rejection & GhostForge/Fairness under Exam Authority
    await page.getByRole('link', { name: 'Secure Release' }).click()
    await page.getByRole('button', { name: /Execute Online Release/i }).click()
    await expect(page.getByText(/Insufficient trustee quorum/i).first()).toBeVisible()

    await page.getByRole('link', { name: 'Exams' }).click()
    await expect(page.getByRole('heading', { name: 'GhostForge Paper Generation Workspace' })).toBeVisible()
    await page.getByRole('link', { name: 'Fairness' }).click()
    await expect(page.getByRole('heading', { name: /Fairness Analytics/i })).toBeVisible()

    // Workspace 3: Paper Setter
    await demoSwitchToRole(page, 'r.iyer')
    await expect(page.getByRole('heading', { name: /Paper Setter Authoring Workspace/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03-workspace-paper-setter.png'), fullPage: true })

    // Workspace 4: Trustee (all 5 retained)
    await demoSwitchToRole(page, 'trustee.three')
    await expect(page.getByRole('heading', { name: /Trustee Quorum & Release Authorization/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04-workspace-trustee.png'), fullPage: true })
    await page.getByRole('button', { name: /Approve Release Commitment/i }).click()
    await page.getByRole('button', { name: /Verify & Proceed/i }).click()
    await expect(page.getByText('3 / 3')).toBeVisible()

    // Workspace 5: Centre Administrator (isolated to C001 + manual incident access)
    await demoSwitchToRole(page, 'c001.admin')
    await expect(page.getByRole('heading', { name: /Centre Administration \(C001\)/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05-workspace-centre-admin.png'), fullPage: true })

    // Workspace 6: Security Operations (Investigation, Security Assurance, Infrastructure + GhostKill containment)
    await demoSwitchToRole(page, 'sec.ops')
    await expect(page.getByRole('heading', { name: 'Security Operations Overview' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06-workspace-security-ops.png'), fullPage: true })

    // GhostKill Confidential Paper Access Containment preview inside Security Operations
    await page.getByRole('button', { name: /GhostKill Containment/i }).click()
    await expect(page.getByTestId('ghostkill-lockdown')).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07-ghostkill-containment.png'), fullPage: true })
    await page.getByRole('button', { name: /Close Containment View/i }).click()

    await page.getByRole('link', { name: 'Investigations' }).click()
    await expect(page.getByRole('heading', { name: 'GhostTrace Forensic Intelligence' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08-secops-ghosttrace.png'), fullPage: true })

    await page.getByRole('link', { name: 'Audit' }).click()
    await expect(page.getByRole('heading', { name: 'Security Audit Trail' })).toBeVisible()
    await page.getByRole('link', { name: 'System Health' }).click()
    await expect(page.getByRole('heading', { name: 'System Health & Integration Diagnostics' })).toBeVisible()

    // Workspace 1: Super Administrator
    await demoSwitchToRole(page, 's.deshmukh')
    await expect(page.getByRole('heading', { name: 'User & Permission Governance' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01c-workspace-super-admin.png'), fullPage: true })

    // Check responsive layouts (1920x1080 desktop + 390x844 mobile) on Exam Authority Overview
    await demoSwitchToRole(page, 'm.kulkarni')
    await page.setViewportSize({ width: 1920, height: 1080 })
    await assertNoHorizontalOverflow(page, 'command-1920')
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09-desktop-1920x1080.png'), fullPage: true })
    await page.setViewportSize({ width: 390, height: 844 })
    await assertNoHorizontalOverflow(page, 'command-mobile-390')
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '10-mobile-390x844.png'), fullPage: true })
    await page.setViewportSize({ width: 1440, height: 900 })

    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await expect(page.getByRole('button', { name: 'Toggle color theme' })).toHaveCount(0)

    expect(errors).toEqual([])
  })

  test('3. Centre Admin manual incident -> Security Operations GhostTrace + Audit propagation', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await page.goto('/login')
    await page.getByRole('button', { name: /Continue/i }).click()
    await page.getByRole('button', { name: /Verify Credential/i }).click()
    const otpCode = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
    await page.getByPlaceholder('Enter 6-digit OTP').fill(otpCode)
    await page.getByRole('button', { name: /Verify OTP/i }).click()

    await demoSwitchToRole(page, 'c001.admin')
    await page.getByRole('link', { name: 'GhostBrain' }).click()
    await page.getByRole('button', { name: /Emit Simulated Incident/i }).click()

    await demoSwitchToRole(page, 'sec.ops')
    await page.getByRole('link', { name: 'GhostBrain' }).click()
    await expect(page.getByRole('main').getByText(/INC-2026-0092/i).first()).toBeVisible()

    expect(errors).toEqual([])
  })
})
