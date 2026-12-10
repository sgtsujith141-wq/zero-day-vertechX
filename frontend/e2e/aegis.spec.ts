import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const SCREENSHOT_DIR = path.resolve(__dirname, '../qa-screenshots')
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })

async function demoSwitchToRole(page: Page, username: string) {
  await page.getByRole('button', { name: /Demo Panel/i }).click()
  const row = page
    .locator('div', { hasText: username })
    .filter({ has: page.getByRole('button', { name: 'Enter' }) })
    .last()
  await row.getByRole('button', { name: 'Enter' }).click()
}

async function assertNoHorizontalOverflow(page: Page, label: string) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  expect(overflow, `Horizontal overflow detected on ${label}`).toBe(false)
}

test.describe('VerteX AEGIS / Ghost Paper Final E2E & Visual QA Suite', () => {
  test('1. Six-user-type login portal, role-mismatch rejection, OTP login, Candidate exam delivery & discontinued routes', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/login')
    await expect(page.getByText('SELECT YOUR USER TYPE')).toBeVisible()
    await expect(page.getByText('Platform Maintenance')).toHaveCount(0)
    await expect(page.getByText('Super Administrator')).toHaveCount(0)
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01-user-type-selection.png'), fullPage: true })

    // Verify Demo Account Directory excludes Super Admin and includes Candidate + Investigator
    await page.getByRole('button', { name: 'Demo Account Directory', exact: true }).click()
    await expect(page.getByText('CAND-2026-0042').first()).toBeVisible()
    await expect(page.getByText('s.deshmukh')).toHaveCount(0)
    await page.keyboard.press('Escape')

    // Verify role-mismatch rejection (Question Setter credentials under Central Authority)
    await page.getByRole('button', { name: /Continue as Central Authority/i }).click()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01b-role-credentials.png'), fullPage: true })
    await page.getByPlaceholder('m.kulkarni').fill('r.iyer')
    await page.getByRole('button', { name: /Verify Credential/i }).click()
    await expect(page.getByText(/Role mismatch rejected/i)).toBeVisible()

    // Log in validly as Central Authority
    await page.getByPlaceholder('m.kulkarni').fill('m.kulkarni')
    await page.locator('input[type="password"]').fill('aegis-demo')
    await page.getByRole('button', { name: /Verify Credential/i }).click()

    const otpCode = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
    expect(otpCode).toMatch(/^\d{6}$/)

    await page.getByPlaceholder('Enter 6-digit OTP').fill(otpCode)
    await page.getByRole('button', { name: /Verify OTP/i }).click()
    await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
    await assertNoHorizontalOverflow(page, 'central-authority-1440')
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '02-central-authority-overview.png'), fullPage: true })

    // Verify discontinued Student & Invigilator routes reject cleanly without exposing exam content
    await page.evaluate(() => {
      window.history.pushState({}, '', '/student/exam')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.getByText(/Access Denied — Least-Privilege Boundary/i)).toBeVisible()

    // Authenticate Candidate through Candidate Login -> Instructions -> Exam -> Submit -> Complete
    await page.goto('/login')
    await page.locator('button', { hasText: 'Authenticated local examination console' }).click()
    await page.getByRole('button', { name: /Continue as Candidate/i }).click()
    await page.getByRole('button', { name: /Verify Credential/i }).click()
    await expect(page.getByRole('heading', { name: /National Engineering/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '20-candidate-instructions.png'), fullPage: true })
    await page.getByRole('checkbox').check()
    await page.getByRole('button', { name: /Start Examination/i }).click()
    await expect(page.getByTestId('exam-layout')).toBeVisible()
    await expect(page.getByText('Question Palette')).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '21-candidate-exam.png'), fullPage: true })

    await page.getByRole('radio').first().click()
    await page.getByRole('button', { name: /Proceed to Submission/i }).click()
    await expect(page.getByRole('heading', { name: /Final Submission Confirmation/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '22-candidate-submit.png'), fullPage: true })

    await page.getByRole('button', { name: /Submit Examination/i }).click()
    await page.getByRole('button', { name: /Confirm Final Submit/i }).click()
    await expect(page.getByRole('heading', { name: /Examination Submission Acknowledged/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '23-candidate-complete.png'), fullPage: true })

    expect(errors).toEqual([])
  })

  test('2. Complete functional pages & screenshots across all institutional roles', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))
    await page.setViewportSize({ width: 1440, height: 900 })

    // Log in as Central Authority
    await page.goto('/login')
    await page.getByRole('button', { name: /Continue as Central Authority/i }).click()
    await page.getByRole('button', { name: /Verify Credential/i }).click()
    const otpCode = (await page.locator('strong', { hasText: /^\d{6}$/ }).textContent()) ?? ''
    await page.getByPlaceholder('Enter 6-digit OTP').fill(otpCode)
    await page.getByRole('button', { name: /Verify OTP/i }).click()

    await page.getByRole('link', { name: 'Examinations' }).click()
    await expect(page.getByRole('heading', { name: 'Examination Management' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03-examinations.png'), fullPage: true })

    await page.getByRole('link', { name: 'GhostForge' }).click()
    await expect(page.getByRole('heading', { name: 'GhostForge Paper Generation Workspace' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04-ghostforge.png'), fullPage: true })

    await page.getByRole('link', { name: 'Fairness' }).click()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05-fairness.png'), fullPage: true })

    await page.getByRole('link', { name: 'Secure Release' }).click()
    await page.getByRole('button', { name: /Execute Online Release/i }).click()
    await expect(page.getByText(/Insufficient trustee quorum/i).first()).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06-secure-release.png'), fullPage: true })

    await page.getByRole('link', { name: 'GhostLedger' }).click()
    await expect(page.getByRole('heading', { name: /GhostLedger Cryptographic Integrity/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07-ghostledger.png'), fullPage: true })

    await page.getByRole('link', { name: 'Compliance' }).click()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08-compliance-r01-r28.png'), fullPage: true })

    // Exam Trustee
    await demoSwitchToRole(page, 'trustee.three')
    await expect(page.getByRole('heading', { name: /Trustee Quorum & Release Authorization/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09-trustee-authorization.png'), fullPage: true })
    await page.getByRole('button', { name: /Approve Release Commitment/i }).click()
    await page.getByRole('button', { name: /Verify & Proceed/i }).click()
    await expect(page.getByText('3 / 3')).toBeVisible()

    // Centre Superintendent
    await demoSwitchToRole(page, 'c001.admin')
    await expect(page.getByRole('heading', { name: /Centre Administration \(C001\)/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '10-centre-overview.png'), fullPage: true })
    await page.getByRole('link', { name: 'Paper Selection' }).click()
    await expect(page.getByRole('heading', { name: /Blind Paper Selection/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '11-centre-blind-selection.png'), fullPage: true })
    await page.getByRole('link', { name: 'Packages' }).click()
    await page.getByRole('link', { name: 'Candidates' }).click()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '12-centre-candidates.png'), fullPage: true })
    await page.getByRole('link', { name: 'Offline Operations' }).click()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '13-centre-offline.png'), fullPage: true })

    // Investigator
    await demoSwitchToRole(page, 'sec.ops')
    await expect(page.getByRole('heading', { name: 'Investigator Operations Overview' })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '14-investigator-overview.png'), fullPage: true })
    await page.getByRole('link', { name: 'Evidence Vault' }).click()
    await expect(page.getByRole('heading', { name: /GhostEvidence — Evidence Vault/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '15-evidence-vault.png'), fullPage: true })
    await page.getByRole('link', { name: 'GhostTrace' }).click()
    await expect(page.getByRole('heading', { name: /GhostTrace Forensic Intelligence/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '16-ghosttrace.png'), fullPage: true })
    await page.getByRole('link', { name: 'GhostBrain' }).click()
    await expect(page.getByRole('heading', { name: /GhostSignal Incident Operations/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '17-ghostbrain.png'), fullPage: true })
    await page.getByRole('link', { name: 'GhostResponse' }).click()
    await expect(page.getByText('ADVISORY — NOT EXECUTED').first()).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '18-ghostresponse-advisory.png'), fullPage: true })

    // Question Setter
    await demoSwitchToRole(page, 'r.iyer')
    await expect(page.getByRole('heading', { name: /Question Setter Authoring Workspace/i })).toBeVisible()
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '19-question-setter.png'), fullPage: true })

    // Desktop 1920 + Mobile 390 responsive checks
    await demoSwitchToRole(page, 'm.kulkarni')
    await page.setViewportSize({ width: 1920, height: 1080 })
    await assertNoHorizontalOverflow(page, 'desktop-1920')
    await page.setViewportSize({ width: 390, height: 844 })
    await assertNoHorizontalOverflow(page, 'mobile-390')
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '24-mobile-390x844.png'), fullPage: true })

    expect(errors).toEqual([])
  })
})
