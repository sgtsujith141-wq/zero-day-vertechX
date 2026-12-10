import fs from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'

const SCREENSHOT_DIR = path.resolve(import.meta.dirname, '../qa-screenshots')
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })

async function assertNoHorizontalOverflow(page: Page, contextLabel: string) {
  const overflow = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(
    overflow.scrollWidth,
    `Horizontal overflow detected at ${contextLabel}`
  ).toBeLessThanOrEqual(overflow.innerWidth + 1)
}

async function demoSwitchToRole(page: Page, username: string) {
  await page.getByRole('button', { name: /Demo Panel/i }).click()
  const row = page
    .locator('div')
    .filter({ has: page.locator(`p:text-is("${username}")`) })
    .filter({ has: page.getByRole('button', { name: 'Enter' }) })
    .last()
  await row.getByRole('button', { name: 'Enter' }).click()
}

async function loginViaDemoDirectory(page: Page, username: string) {
  await page.getByRole('button', { name: 'Sign out' }).last().click()
  await expect(page.getByText('AEGIS ACCESS PORTAL')).toBeVisible()
  await page.getByRole('button', { name: 'Demo Account Directory', exact: true }).click()
  const row = page
    .locator('div')
    .filter({ has: page.locator('p', { hasText: username }) })
    .filter({ has: page.getByRole('button', { name: 'Use Account' }) })
    .last()
  await row.getByRole('button', { name: 'Use Account' }).click()
  await page.getByRole('button', { name: /Continue/i }).click()
  await page.getByRole('button', { name: /Verify Credential/i }).click()
  const otpBanner = page.getByText(/Development-only OTP:/i)
  await expect(otpBanner).toBeVisible()
  const code = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
  await page.getByPlaceholder('Enter 6-digit OTP').fill(code)
  await page.getByRole('button', { name: /Verify OTP/i }).click()
}

test.describe('VerteX AEGIS Browser E2E & Visual QA Suite', () => {
  test('1. Authentication portal, OTP validation, role redirection & unauthorized route rejection', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(msg.text())
    })

    await page.goto('/login')
    await expect(page.getByText('AEGIS ACCESS PORTAL')).toBeVisible()
    await assertNoHorizontalOverflow(page, 'login-1440')
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01-auth-portal.png'), fullPage: true })

    // Test Demo Account Directory drawer
    await page.getByRole('button', { name: 'Demo Account Directory', exact: true }).click()
    await expect(page.getByText('Synthetic Demonstration Account Directory')).toBeVisible()
    await page.getByRole('button', { name: 'Close drawer' }).click()

    // Login as Exam Authority (m.kulkarni) through policy steps
    await page.getByRole('button', { name: /Continue/i }).click()
    await expect(page.getByRole('button', { name: /Verify Credential/i })).toBeVisible()
    await page.getByRole('button', { name: /Verify Credential/i }).click()

    // Incorrect OTP first, then valid OTP
    await expect(page.getByText(/Development-only OTP:/i)).toBeVisible()
    const otpCode = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
    const otpInput = page.getByPlaceholder('Enter 6-digit OTP')
    await otpInput.fill('000000')
    await page.getByRole('button', { name: /Verify OTP/i }).click()
    await expect(page.getByText(/Incorrect OTP code/i)).toBeVisible()

    await otpInput.fill(otpCode)
    await page.getByRole('button', { name: /Verify OTP/i }).click()
    await expect(page.getByRole('heading', { name: 'Examination Command Centre' })).toBeVisible()
    await assertNoHorizontalOverflow(page, 'command-1440')
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, '05-exam-authority-command.png'),
      fullPage: true,
    })

    // Check 1920x1080, 768x1024 (tablet), and 390x844 (mobile) responsiveness
    await page.setViewportSize({ width: 1920, height: 1080 })
    await assertNoHorizontalOverflow(page, 'command-1920')
    await page.setViewportSize({ width: 768, height: 1024 })
    await assertNoHorizontalOverflow(page, 'command-768')
    await page.setViewportSize({ width: 390, height: 844 })
    await assertNoHorizontalOverflow(page, 'command-390')
    await page.setViewportSize({ width: 1440, height: 900 })

    // Switch to Student via Demo Panel scenario 4 -> unauthorized route /command
    await page.getByRole('button', { name: /Demo Panel/i }).click()
    await page
      .getByRole('button', { name: /4\. Test Unauthorized Route \(Student → \/command\)/i })
      .click()
    await expect(page.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeVisible()

    expect(errors).toEqual([])
  })

  test('2. GhostID biometrics (Face, Fingerprint, Aadhaar+OTP) & all remaining role screenshots', async ({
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
    await expect(page.getByRole('heading', { name: 'Examination Command Centre' })).toBeVisible()

    // Test premature release rejection as Exam Authority while quorum is 2/3
    await page.getByRole('link', { name: 'Release & Packages' }).click()
    await page.getByRole('button', { name: /Execute Online Release/i }).click()
    await expect(page.getByRole('main').getByText(/insufficient trustee quorum/i)).toBeVisible()

    // Capture GhostForge & Fairness Analytics
    await page.getByRole('link', { name: 'GhostForge Bank & Gen' }).click()
    await expect(page.getByRole('heading', { name: 'GhostForge Paper Generation Workspace' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05b-ghostforge.png'), fullPage: true })
    await page.getByRole('link', { name: 'Fairness Analytics' }).click()
    await expect(page.getByRole('heading', { name: /Fairness Analytics/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05c-fairness.png'), fullPage: true })

    // GhostOptics Lab & all 4 modes
    await page.getByRole('link', { name: 'GhostOptics Lab' }).click()
    await expect(page.getByRole('heading', { name: /GhostOptics Protected Rendering Laboratory/i })).toBeVisible()
    for (const mode of ['standard', 'watermarked', 'spatial', 'privacy'] as const) {
      await page.locator('select').selectOption(mode)
      await expect(page.locator(`[data-ghostoptics-mode="${mode}"]`).first()).toBeVisible()
    }
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '15-ghostoptics-lab.png'), fullPage: true })

    // Paper Setter
    await demoSwitchToRole(page, 'r.iyer')
    await expect(page.getByRole('heading', { name: 'Paper Setter Authoring Workspace' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06-paper-setter.png'), fullPage: true })

    // Trustee Quorum -> cast 3rd approval with step-up reauth
    await demoSwitchToRole(page, 'trustee.three')
    await expect(page.getByRole('heading', { name: 'Trustee Quorum & Release Authorization' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07-trustee-quorum.png'), fullPage: true })
    await page.getByRole('button', { name: /Approve Release Commitment/i }).click()
    await page.getByRole('button', { name: /Verify & Proceed/i }).click()
    await expect(page.getByText('3 / 3')).toBeVisible()

    // Centre Admin (isolated to C001)
    await demoSwitchToRole(page, 'c001.admin')
    await expect(page.getByRole('heading', { name: /Centre Administration \(C001\)/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08-centre-admin.png'), fullPage: true })

    // Invigilator (GhostID screenshots via /identity + Invigilator console)
    await demoSwitchToRole(page, 'invig.halla')
    await expect(page.getByRole('heading', { name: 'Invigilator Command Console' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '10-invigilator-console.png'), fullPage: true })

    await page.getByRole('link', { name: 'GhostID Biometrics' }).click()
    await expect(page.getByRole('heading', { name: /GhostID Biometric & Identity Verification/i })).toBeVisible()
    await page.getByRole('button', { name: /Run Simulated Match/i }).click()
    await expect(page.getByText(/Verification Passed \(Simulated\)/i)).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '02-ghostid-face.png'), fullPage: true })

    await page.getByRole('tab', { name: 'Fingerprint Authorization' }).click()
    await page.getByRole('button', { name: /Simulate Sensor Match/i }).click()
    await expect(page.getByText(/Deterministic mock fingerprint verification succeeded/i)).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03-ghostid-fingerprint.png'), fullPage: true })

    await page.getByRole('tab', { name: 'Simulated Aadhaar Ref' }).click()
    await page.getByRole('button', { name: /Send Demo OTP/i }).click()
    await expect(page.getByText(/Dev-only OTP:/i)).toBeVisible()
    await page.getByRole('button', { name: /Confirm Synthetic Identity/i }).click()
    await expect(page.getByText(/Simulated identity reference confirmed/i)).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04-ghostid-aadhaar-otp.png'), fullPage: true })

    // Forensic Investigator (GhostTrace + Incidents)
    await demoSwitchToRole(page, 'f.bhattacharya')
    await expect(page.getByRole('heading', { name: 'GhostTrace Forensic Intelligence' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '11-forensic-ghosttrace.png'), fullPage: true })
    await page.getByRole('tab', { name: /New Leak Submission/i }).click()
    await page.getByRole('button', { name: /Run GhostTrace Attribution/i }).click()
    await expect(page.getByText('LR-0002')).toBeVisible()

    // Security Auditor (Audit & Compliance)
    await demoSwitchToRole(page, 'auditor.sec')
    await expect(page.getByRole('heading', { name: 'Security Audit Trail' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '12-security-auditor-audit.png'), fullPage: true })
    await page.getByRole('link', { name: 'Compliance Matrix' }).click()
    await expect(page.getByText('R28', { exact: true })).toBeVisible()

    // Super Administrator
    await demoSwitchToRole(page, 's.deshmukh')
    await expect(page.getByRole('heading', { name: 'User & Permission Governance' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '13-super-admin-users.png'), fullPage: true })

    // Technical Operator + Light Theme check
    await demoSwitchToRole(page, 'ops.telemetry')
    await expect(page.getByRole('heading', { name: 'System Health & Integration Diagnostics' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '14-tech-ops-diagnostics.png'), fullPage: true })

    await page.getByRole('button', { name: 'Toggle color theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '17-light-theme.png'), fullPage: true })
    await page.getByRole('button', { name: 'Toggle color theme' }).click()

    expect(errors).toEqual([])
  })

  test('3. Full Student -> Offline Queue -> GhostKill Suspension -> Invigilator Recovery -> Submit -> Forensic Incident flow', async ({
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

    // Switch to Student
    await demoSwitchToRole(page, 'CAND-2026-0042')
    await page.getByRole('button', { name: /Confirm Supervised Verification/i }).click()
    await page.getByRole('button', { name: /Run System Check/i }).click()
    await page.getByRole('button', { name: /I Accept Examination Rules/i }).click()
    await page.getByRole('button', { name: /Start Authorized Examination/i }).click()

    await expect(page.getByText('Question 1 of 18')).toBeVisible()
    await page.getByRole('radio').nth(1).click()
    await page.getByRole('button', { name: /Save & Next/i }).click()
    await expect(page.getByText('Question 2 of 18')).toBeVisible()

    // Offline answer queue + reconnect sync
    await page.getByRole('button', { name: /Online/i }).click()
    await page.getByRole('radio').nth(2).click()
    await page.getByRole('button', { name: /Save & Next/i }).click()
    await expect(page.getByText('Offline (1 queued)')).toBeVisible()
    await page.getByRole('button', { name: /Offline \(1 queued\)/i }).click()
    await expect(page.getByText('2/18')).toBeVisible()

    // Verify ExamLayout has no Demo Panel or admin sidebar
    await expect(page.getByTestId('exam-layout')).toBeVisible()
    await expect(page.getByRole('button', { name: /Demo Panel/i })).toHaveCount(0)
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09-student-exam-console.png'), fullPage: true })

    // Sign out of ExamLayout -> login as Invigilator -> suspend SES-C001-001
    await loginViaDemoDirectory(page, 'invig.halla')
    await page.getByRole('button', { name: /Suspend Session/i }).first().click()
    await expect(page.getByRole('button', { name: /Authorize Recovery/i }).first()).toBeVisible()

    // Student sees full-screen GhostKill containment layout with answers preserved
    await demoSwitchToRole(page, 'CAND-2026-0042')
    await expect(page.getByTestId('ghostkill-lockdown')).toBeVisible()
    await expect(page.getByText(/2 Preserved Safely/i)).toBeVisible()
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, '16-ghostkill-suspension-lockdown.png'),
      fullPage: true,
    })

    // Sign out of Lockdown -> Invigilator authorizes recovery -> Student resumes & submits
    await loginViaDemoDirectory(page, 'invig.halla')
    await page.getByRole('button', { name: /Authorize Recovery/i }).first().click()

    await demoSwitchToRole(page, 'CAND-2026-0042')
    await expect(page.getByText('Session Recovery Authorized')).toBeVisible()
    await page.getByRole('button', { name: /Resume Examination/i }).click()
    await expect(page.getByText('Question 1 of 18')).toBeVisible()
    await page.getByRole('button', { name: /Submit Examination/i }).click()
    await page.getByRole('button', { name: /Confirm Submit/i }).click()
    await expect(page.getByText('Examination Submitted Successfully')).toBeVisible()

    // Sign out -> Forensic Investigator sees propagated incident
    await loginViaDemoDirectory(page, 'f.bhattacharya')
    await page.getByRole('link', { name: 'GhostSignal Incidents' }).click()
    await expect(page.getByRole('main').getByText(/INC-2026-0092/i).first()).toBeVisible()

    expect(errors).toEqual([])
  })
})
