import { toSha256Hex } from '@/types/mappers/contractMappers'
import type {
  AbilityLevel,
  AuditEventView,
  AuthUser,
  ComplianceCheckView,
  EncryptedPackageView,
  ExamCentre,
  ExamConfig,
  FairnessReportView,
  ForensicInvestigationReport,
  PaperSummary,
  QuestionItem,
  RaschCurvePoint,
  ReleaseState,
  SecurityIncident,
  StudentExamSession,
  StudentQuestionView,
  TerminalNode,
  TopicId,
  TopicRequirement,
  TrusteeApprovalView,
} from '@/types/generated/contracts'

export const DEMO_USERS: AuthUser[] = [
  {
    id: 'usr-super-01',
    username: 's.deshmukh',
    email: 's.deshmukh@aegis-demo.local',
    mobile: '+91-90000-00101',
    displayName: 'Siddharth Deshmukh',
    role: 'super_admin',
    status: 'active',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0001',
    registeredDeviceId: 'DEV-ADMIN-9901',
    authPolicy: {
      requiredFactors: ['password', 'otp', 'passkey_sim'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 60,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-auth-01',
    username: 'm.kulkarni',
    email: 'm.kulkarni@aegis-demo.local',
    mobile: '+91-90000-00102',
    displayName: 'Dr. Meera Kulkarni',
    role: 'exam_authority',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0002',
    registeredDeviceId: 'DEV-AUTH-4402',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 90,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-setter-01',
    username: 'r.iyer',
    email: 'r.iyer@aegis-demo.local',
    mobile: '+91-90000-00103',
    displayName: 'Prof. Raghav Iyer (S01)',
    role: 'paper_setter',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedSetterId: 'S01',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0003',
    registeredDeviceId: 'DEV-SET-2101',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 120,
      requireReauthForSensitive: false,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-setter-02',
    username: 'a.nair',
    email: 'a.nair@aegis-demo.local',
    mobile: '+91-90000-00104',
    displayName: 'Prof. Ananya Nair (S02)',
    role: 'paper_setter',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedSetterId: 'S02',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0004',
    registeredDeviceId: 'DEV-SET-2102',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 120,
      requireReauthForSensitive: false,
    },
    failedAttempts: 0,
  },
  {
    id: 'trustee-1',
    username: 'trustee.one',
    email: 'trustee1@aegis-demo.local',
    mobile: '+91-90000-00201',
    displayName: 'Justice (Retd.) V. Menon',
    role: 'trustee',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedTrusteeNumber: 1,
    syntheticAadhaarRef: 'DEMO-AADHAAR-0201',
    registeredDeviceId: 'DEV-HSM-T1',
    authPolicy: {
      requiredFactors: ['password', 'fingerprint_sim'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 45,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'trustee-2',
    username: 'trustee.two',
    email: 'trustee2@aegis-demo.local',
    mobile: '+91-90000-00202',
    displayName: 'Prof. K. Subramanian',
    role: 'trustee',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedTrusteeNumber: 2,
    syntheticAadhaarRef: 'DEMO-AADHAAR-0202',
    registeredDeviceId: 'DEV-HSM-T2',
    authPolicy: {
      requiredFactors: ['password', 'fingerprint_sim'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 45,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'trustee-3',
    username: 'trustee.three',
    email: 'trustee3@aegis-demo.local',
    mobile: '+91-90000-00203',
    displayName: 'Dr. Farah Siddiqui',
    role: 'trustee',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedTrusteeNumber: 3,
    syntheticAadhaarRef: 'DEMO-AADHAAR-0203',
    registeredDeviceId: 'DEV-HSM-T3',
    authPolicy: {
      requiredFactors: ['password', 'fingerprint_sim'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 45,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'trustee-4',
    username: 'trustee.four',
    email: 'trustee4@aegis-demo.local',
    mobile: '+91-90000-00204',
    displayName: 'N. Chandrasekhar',
    role: 'trustee',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedTrusteeNumber: 4,
    syntheticAadhaarRef: 'DEMO-AADHAAR-0204',
    registeredDeviceId: 'DEV-HSM-T4',
    authPolicy: {
      requiredFactors: ['password', 'fingerprint_sim'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 45,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'trustee-5',
    username: 'trustee.five',
    email: 'trustee5@aegis-demo.local',
    mobile: '+91-90000-00205',
    displayName: 'Dr. P. Chatterjee',
    role: 'trustee',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    assignedTrusteeNumber: 5,
    syntheticAadhaarRef: 'DEMO-AADHAAR-0205',
    registeredDeviceId: 'DEV-HSM-T5',
    authPolicy: {
      requiredFactors: ['password', 'fingerprint_sim'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 45,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-centre-01',
    username: 'c001.admin',
    email: 'c001@aegis-demo.local',
    mobile: '+91-90000-00301',
    displayName: 'Vikramjit Singh (C001)',
    role: 'centre_admin',
    status: 'active',
    assignedCentreId: 'C001',
    assignedExamId: 'EX-DEMO2026',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0301',
    registeredDeviceId: 'DEV-C001',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 180,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-invig-01',
    username: 'invig.halla',
    email: 'invig.halla@aegis-demo.local',
    mobile: '+91-90000-00401',
    displayName: 'Deepak Verma (Hall A)',
    role: 'invigilator',
    status: 'active',
    assignedCentreId: 'C001',
    assignedHallId: 'HALL-A',
    assignedExamId: 'EX-DEMO2026',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0401',
    registeredDeviceId: 'DEV-INV-0001',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: false,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 240,
      requireReauthForSensitive: false,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-student-01',
    username: 'CAND-2026-0042',
    email: 'cand.0042@aegis-demo.local',
    mobile: '+91-90000-00042',
    displayName: 'Aarav Sharma (Candidate)',
    role: 'student',
    status: 'active',
    assignedCentreId: 'C001',
    assignedHallId: 'HALL-A',
    assignedExamId: 'EX-DEMO2026',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0042',
    registeredDeviceId: 'TERM-C001-01',
    authPolicy: {
      requiredFactors: ['password', 'aadhaar_sim', 'face_sim'],
      allowRecoveryCode: false,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 180,
      requireReauthForSensitive: false,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-forensic-01',
    username: 'f.bhattacharya',
    email: 'forensics@aegis-demo.local',
    mobile: '+91-90000-00501',
    displayName: 'Nandini Bhattacharya',
    role: 'forensic_investigator',
    status: 'active',
    assignedExamId: 'EX-DEMO2026',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0501',
    registeredDeviceId: 'DEV-FOR-01',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 120,
      requireReauthForSensitive: true,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-auditor-01',
    username: 'auditor.sec',
    email: 'auditor@aegis-demo.local',
    mobile: '+91-90000-00601',
    displayName: 'Rohan Malhotra',
    role: 'security_auditor',
    status: 'active',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0601',
    registeredDeviceId: 'DEV-AUD-01',
    authPolicy: {
      requiredFactors: ['password', 'otp'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 90,
      requireReauthForSensitive: false,
    },
    failedAttempts: 0,
  },
  {
    id: 'usr-ops-01',
    username: 'ops.telemetry',
    email: 'ops@aegis-demo.local',
    mobile: '+91-90000-00701',
    displayName: 'Karthik Rao',
    role: 'technical_operator',
    status: 'active',
    syntheticAadhaarRef: 'DEMO-AADHAAR-0701',
    registeredDeviceId: 'DEV-OPS-01',
    authPolicy: {
      requiredFactors: ['password'],
      allowRecoveryCode: true,
      maxOtpAttempts: 3,
      otpTtlSeconds: 120,
      resendCooldownSeconds: 20,
      sessionTtlMinutes: 120,
      requireReauthForSensitive: false,
    },
    failedAttempts: 0,
  },
]

export const EXAM_CONFIG: ExamConfig = {
  examId: 'EX-DEMO2026',
  title: 'National Engineering & Systems Aptitude Assessment (Synthetic)',
  code: 'EX-DEMO2026',
  scheduledReleaseAt: new Date(Date.now() - 10 * 60_000).toISOString().replace(/\.\d+Z$/, 'Z'),
  examStartAt: new Date(Date.now() + 5 * 60_000).toISOString().replace(/\.\d+Z$/, 'Z'),
  durationMinutes: 180,
  targetQuestions: 3000,
  targetSetters: 40,
  targetTopics: 10,
  targetCandidatePapers: 1500,
  targetCentres: 500,
  papersPerCentre: 3,
  questionsPerPaper: 90,
  questionsPerTopic: 9,
  maxQuestionsPerSetter: 6,
  trusteeCount: 5,
  trusteeQuorum: 3,
  maxExpectedScoreSpread: 0.5,
}

export const TOPIC_REQUIREMENTS: TopicRequirement[] = [
  { topicId: 'T01', topicName: 'Algorithms & Complexity', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
  { topicId: 'T02', topicName: 'Computer Architecture', targetBankQuestions: 300, currentBankQuestions: 298, questionsPerPaper: 9 },
  { topicId: 'T03', topicName: 'Operating Systems', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
  { topicId: 'T04', topicName: 'Database Systems', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
  { topicId: 'T05', topicName: 'Computer Networks', targetBankQuestions: 300, currentBankQuestions: 296, questionsPerPaper: 9 },
  { topicId: 'T06', topicName: 'Discrete Mathematics', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
  { topicId: 'T07', topicName: 'Probability & Statistics', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
  { topicId: 'T08', topicName: 'Cryptography & Security', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
  { topicId: 'T09', topicName: 'Distributed Systems', targetBankQuestions: 300, currentBankQuestions: 299, questionsPerPaper: 9 },
  { topicId: 'T10', topicName: 'Software Engineering', targetBankQuestions: 300, currentBankQuestions: 300, questionsPerPaper: 9 },
]

const SAMPLE_STEMS: Array<{ topicId: TopicId; stem: string; options: [string, string, string, string]; ans: number; b: number }> = [
  {
    topicId: 'T01',
    stem: 'In a balanced binary search tree storing n distinct keys, what is the worst-case time complexity of finding the k-th smallest element if each node maintains subtree size?',
    options: ['O(1)', 'O(log n)', 'O(k)', 'O(n)'],
    ans: 1,
    b: -0.42,
  },
  {
    topicId: 'T02',
    stem: 'Which cache mapping strategy minimizes conflict misses for a fixed cache capacity while keeping tag comparison hardware bounded to a small set?',
    options: ['Direct-mapped cache', 'Set-associative cache', 'No-write-allocate buffer', 'Unified instruction queue'],
    ans: 1,
    b: -0.15,
  },
  {
    topicId: 'T03',
    stem: 'When a process transitions from Running to Blocked on an I/O request in a preemptive kernel, which structure preserves its register context?',
    options: ['Translation Lookaside Buffer', 'Process Control Block', 'Global Descriptor Table', 'Interrupt Vector Cache'],
    ans: 1,
    b: -0.85,
  },
  {
    topicId: 'T04',
    stem: 'Which isolation anomaly occurs when a transaction re-executes a range query and observes newly inserted rows committed by a concurrent transaction?',
    options: ['Dirty read', 'Lost update', 'Phantom read', 'Write skew'],
    ans: 2,
    b: 0.18,
  },
  {
    topicId: 'T05',
    stem: 'In TCP congestion control, what happens to the congestion window (cwnd) immediately upon receiving three duplicate ACKs under Reno?',
    options: ['Reset to 1 MSS', 'Halved (fast recovery)', 'Doubled exponentially', 'Frozen indefinitely'],
    ans: 1,
    b: 0.34,
  },
  {
    topicId: 'T06',
    stem: 'A simple undirected graph with 12 vertices has every vertex of degree 3. How many edges does the graph contain?',
    options: ['12', '18', '24', '36'],
    ans: 1,
    b: -1.1,
  },
  {
    topicId: 'T07',
    stem: 'If two independent random variables X and Y follow Poisson distributions with means 3 and 5 respectively, what is the variance of X + Y?',
    options: ['2', '4', '8', '15'],
    ans: 2,
    b: 0.05,
  },
  {
    topicId: 'T08',
    stem: 'Why does Shamir Secret Sharing over a finite field GF(p) with threshold t = 3 prevent any 2 shares from narrowing the secret?',
    options: [
      'Two points leave the constant term uniformly undetermined across GF(p)',
      'Each share is encrypted with RSA-4096',
      'Shares expire after 60 seconds',
      'Polynomials of degree 2 have no roots',
    ],
    ans: 0,
    b: 0.62,
  },
  {
    topicId: 'T09',
    stem: 'In the Raft consensus protocol, what guarantees that a newly elected leader contains all committed log entries from previous terms?',
    options: [
      'Randomized election timeouts alone',
      'Leader completeness restriction during RequestVote',
      'Client-side retry counters',
      'Two-phase commit on read-only queries',
    ],
    ans: 1,
    b: 0.78,
  },
  {
    topicId: 'T10',
    stem: 'Which testing technique specifically evaluates whether small syntactic mutations to source code are detected by the existing test suite?',
    options: ['Boundary value analysis', 'Mutation testing', 'Equivalence partitioning', 'Smoke testing'],
    ans: 1,
    b: -0.25,
  },
]

export const SEED_QUESTIONS: QuestionItem[] = Array.from({ length: 60 }, (_, idx) => {
  const base = SAMPLE_STEMS[idx % SAMPLE_STEMS.length]
  const topic = TOPIC_REQUIREMENTS.find((t) => t.topicId === base.topicId)!
  const setterIdx = (idx % 4) + 1
  const setterId = `S${String(setterIdx).padStart(2, '0')}`
  const setterName =
    setterIdx === 1
      ? 'Prof. Raghav Iyer (S01)'
      : setterIdx === 2
        ? 'Prof. Ananya Nair (S02)'
        : `Prof. Synthetic Setter ${setterId}`
  const variant = Math.floor(idx / SAMPLE_STEMS.length) + 1
  const bShift = ((idx % 7) - 3) * 0.22
  const id = `Q${String(idx + 1).padStart(4, '0')}`
  return {
    id,
    examId: 'EX-DEMO2026',
    topicId: base.topicId,
    topicName: topic.topicName,
    setterId,
    setterName,
    stem: variant === 1 ? base.stem : `[Synthetic Variant ${variant}] ${base.stem}`,
    options: base.options,
    correctOptionIndex: base.ans,
    difficultyB: Number(Math.max(-2.2, Math.min(2.2, base.b + bShift)).toFixed(2)),
    status: idx % 11 === 0 ? 'submitted' : idx % 17 === 0 ? 'draft' : 'approved',
    createdAt: '2026-12-01T09:15:00Z',
    updatedAt: '2026-12-05T14:30:00Z',
    fingerprintHash: toSha256Hex(`question-${id}`),
  }
})

export const STUDENT_EXAM_QUESTIONS: StudentQuestionView[] = SEED_QUESTIONS.slice(0, 18).map((q, i) => ({
  id: q.id,
  topicId: q.topicId,
  sectionIndex: Math.floor(i / 6),
  sectionName:
    i < 6 ? 'Section A: Core Systems' : i < 12 ? 'Section B: Analytical & Math' : 'Section C: Security & Architecture',
  questionNumber: i + 1,
  stem: q.stem,
  options: q.options,
}))

const REGIONS = ['Region-A', 'Region-B', 'Region-C', 'Region-D', 'Region-E']
const CITIES = [
  'Bengaluru',
  'Hyderabad',
  'Chennai',
  'Pune',
  'Mumbai',
  'New Delhi',
  'Kolkata',
  'Ahmedabad',
  'Jaipur',
  'Kochi',
]

export const SEED_CENTRES: ExamCentre[] = Array.from({ length: 500 }, (_, i) => {
  const num = i + 1
  const centreId = `C${String(num).padStart(3, '0')}`
  const region = REGIONS[i % REGIONS.length]
  const city = CITIES[i % CITIES.length]
  // Exact 100/500 offline at release time per Requirement R02 (except C001 online for demo)
  const connectivity = num === 1 ? 'online' : i % 5 === 4 ? 'offline' : 'online'
  const incidentCount = num === 1 ? 1 : i % 47 === 0 ? 1 : 0
  const examStatus =
    num === 1
      ? 'in_progress'
      : incidentCount > 0
        ? 'incident_hold'
        : connectivity === 'offline'
          ? 'standby'
          : 'ready'

  const cand1 = `P${String(((i * 3) % 1500) + 1).padStart(4, '0')}`
  const cand2 = `P${String(((i * 3 + 1) % 1500) + 1).padStart(4, '0')}`
  const cand3 = `P${String(((i * 3 + 2) % 1500) + 1).padStart(4, '0')}`

  return {
    centreId,
    name: `${city} Institute of Technology — ${centreId}`,
    region,
    city,
    connectivity,
    examStatus,
    registeredTerminals: 40 + (i % 4) * 10,
    activeSessions: num === 1 ? 38 : connectivity === 'offline' ? 0 : 28 + (i % 12),
    incidentCount,
    releaseReady: connectivity !== 'offline',
    packageId: `PKG-${centreId}`,
    assignedPaperIds: [cand1, cand2, cand3],
    selectedPaperId: cand2,
    merkleLeafSha256: toSha256Hex(`leaf-${centreId}`),
  }
})

export const SEED_PAPERS: PaperSummary[] = Array.from({ length: 60 }, (_, i) => {
  const paperId = `P${String(i + 1).padStart(4, '0')}`
  const spread = Number((0.21 + ((i * 7) % 19) * 0.012).toFixed(3))
  const setterCounts: Record<string, number> = {}
  for (let s = 1; s <= 15; s += 1) {
    setterCounts[`S${String(s).padStart(2, '0')}`] = 6
  }
  return {
    paperId,
    examId: 'EX-DEMO2026',
    questionCount: 90,
    topicCounts: {
      T01: 9,
      T02: 9,
      T03: 9,
      T04: 9,
      T05: 9,
      T06: 9,
      T07: 9,
      T08: 9,
      T09: 9,
      T10: 9,
    },
    setterCounts,
    maxSetterContribution: 6,
    meanDifficulty: Number((-0.18 + ((i % 9) - 4) * 0.04).toFixed(2)),
    expectedScoreSpread: spread,
    constraintCompliant: spread <= 0.5,
    fingerprintHash: toSha256Hex(`paper-${paperId}`),
    assignedCentreCount: 1,
    status: i % 3 === 1 ? 'selected' : 'candidate',
  }
})

export function computeRaschCurves(maxSpread = 0.35): RaschCurvePoint[] {
  const thetas: AbilityLevel[] = [-1.0, 0.0, 1.0]
  return thetas.map((theta) => {
    const baseScore = 90 / (1 + Math.exp(-theta))
    const halfSpread = Number((maxSpread * (1 - Math.abs(theta) * 0.08) * 0.5).toFixed(2))
    const minExpectedScore = Number((baseScore - halfSpread).toFixed(2))
    const maxExpectedScore = Number((baseScore + halfSpread).toFixed(2))
    return {
      theta,
      minExpectedScore,
      maxExpectedScore,
      meanExpectedScore: Number(baseScore.toFixed(2)),
      spread: Number((maxExpectedScore - minExpectedScore).toFixed(2)),
      paperA: Number((baseScore - halfSpread * 0.7).toFixed(2)),
      paperB: Number((baseScore + halfSpread * 0.25).toFixed(2)),
      paperC: Number((baseScore + halfSpread * 0.85).toFixed(2)),
    }
  })
}

export const SEED_FAIRNESS_REPORT: FairnessReportView = {
  reportId: 'FR-0001',
  examId: 'EX-DEMO2026',
  generatedAt: '2026-12-10T12:00:00Z',
  isDemonstrationData: true,
  maxPermittedSpread: 0.5,
  observedMaxSpread: 0.35,
  passed: true,
  abilityLevels: [-1.0, 0.0, 1.0],
  curves: computeRaschCurves(0.35),
  outlierPaperIds: ['P0047'],
  meanPairwiseOverlap: 2.7,
  maxPairwiseOverlap: 12,
  maxQuestionReuse: 3,
  maxSetterQuestions: 6,
  constraintViolations: [],
}

export const SEED_TRUSTEE_APPROVALS: TrusteeApprovalView[] = [
  {
    trusteeId: 1,
    trusteeUserId: 'trustee-1',
    trusteeName: 'Justice (Retd.) V. Menon',
    organization: 'Independent Oversight Bench',
    decision: 'approve',
    decidedAt: '2026-12-10T06:45:00Z',
    comment: 'Commitment Merkle root verified against ceremony manifest.',
    shareCommitmentRef: 'SHARE-COMMIT-01-9A4F',
    statementSha256: toSha256Hex('TA-1'),
  },
  {
    trusteeId: 2,
    trusteeUserId: 'trustee-2',
    trusteeName: 'Prof. K. Subramanian',
    organization: 'Academic Integrity Council',
    decision: 'approve',
    decidedAt: '2026-12-10T07:02:00Z',
    comment: 'Fairness spread 0.35 <= 0.50 confirmed.',
    shareCommitmentRef: 'SHARE-COMMIT-02-7B1C',
    statementSha256: toSha256Hex('TA-2'),
  },
  {
    trusteeId: 3,
    trusteeUserId: 'trustee-3',
    trusteeName: 'Dr. Farah Siddiqui',
    organization: 'National Testing Governance',
    decision: 'pending',
    shareCommitmentRef: 'SHARE-COMMIT-03-3E8D',
  },
  {
    trusteeId: 4,
    trusteeUserId: 'trustee-4',
    trusteeName: 'N. Chandrasekhar',
    organization: 'Cryptographic Key Custodian',
    decision: 'pending',
    shareCommitmentRef: 'SHARE-COMMIT-04-5D2A',
  },
  {
    trusteeId: 5,
    trusteeUserId: 'trustee-5',
    trusteeName: 'Dr. P. Chatterjee',
    organization: 'External Security Observer',
    decision: 'pending',
    shareCommitmentRef: 'SHARE-COMMIT-05-8F9E',
  },
]

export const SEED_RELEASE_STATE: ReleaseState = {
  examId: 'EX-DEMO2026',
  scheduledReleaseAt: EXAM_CONFIG.scheduledReleaseAt,
  quorumRequired: 3,
  approvals: SEED_TRUSTEE_APPROVALS,
  released: false,
  offlineTokensIssued: 14,
  releaseEvidence: {
    assigned: 500,
    distributed: 486,
    tokensIssued: 14,
    decryptionConfirmed: 0,
    decryptionUnconfirmed: 14,
    decryptionRejected: 0,
    candidateSessionStarted: 0,
  },
}

export const SEED_PACKAGES: EncryptedPackageView[] = SEED_CENTRES.slice(0, 25).map((c, idx) => ({
  packageId: c.packageId,
  examId: 'EX-DEMO2026',
  centreId: c.centreId,
  paperId: c.selectedPaperId ?? 'P0002',
  merkleRoot: toSha256Hex(`merkle-root-${c.centreId}`),
  merkleProofSample: [
    toSha256Hex(`proof-1-${c.centreId}`).slice(0, 16),
    toSha256Hex(`proof-2-${c.centreId}`).slice(0, 16),
    toSha256Hex(`proof-3-${c.centreId}`).slice(0, 16),
  ],
  ciphertextSha256: toSha256Hex(`ciphertext-${c.packageId}`),
  byteSize: 482_400 + idx * 1024,
  integrityStatus: idx === 11 ? 'corrupted' : 'verified',
  commitmentStatus: 'committed',
  releaseMode: c.connectivity === 'offline' ? 'offline_token' : 'online',
  createdAt: '2026-12-10T12:00:00Z',
}))

export const SEED_TERMINALS: TerminalNode[] = Array.from({ length: 12 }, (_, i) => ({
  terminalId: `TERM-C001-${String(i + 1).padStart(2, '0')}`,
  centreId: 'C001',
  hallId: 'HALL-A',
  status: i === 0 ? 'in_exam' : i === 5 ? 'suspended' : i === 11 ? 'offline' : 'ready',
  osProfile: i % 3 === 0 ? 'linux-restricted' : 'win11-managed',
  lastHeartbeatAt: new Date(Date.now() - i * 15_000).toISOString(),
  activeSessionId: i < 10 ? `SES-C001-${String(i + 1).padStart(3, '0')}` : undefined,
}))

export const SEED_STUDENT_SESSIONS: StudentExamSession[] = [
  {
    sessionId: 'SES-C001-001',
    studentUserId: 'usr-student-01',
    candidateRef: 'CAND-2026-0042',
    examId: 'EX-DEMO2026',
    centreId: 'C001',
    hallId: 'HALL-A',
    terminalId: 'TERM-C001-01',
    paperId: 'P0002',
    securityState: 'ready',
    identityVerified: false,
    deviceChecked: false,
    declarationAccepted: false,
    remainingSeconds: 10800,
    answers: {},
    markedForReview: [],
    visitedQuestionIds: [],
    warningCount: 0,
    assistanceRequested: false,
  },
  {
    sessionId: 'SES-C001-006',
    studentUserId: 'usr-student-06',
    candidateRef: 'CAND-2026-0108',
    examId: 'EX-DEMO2026',
    centreId: 'C001',
    hallId: 'HALL-A',
    terminalId: 'TERM-C001-06',
    paperId: 'P0002',
    securityState: 'suspended',
    identityVerified: true,
    deviceChecked: true,
    declarationAccepted: true,
    startedAt: '2026-12-10T09:00:00Z',
    remainingSeconds: 8420,
    answers: { Q0001: 1, Q0002: 1 },
    markedForReview: ['Q0003'],
    visitedQuestionIds: ['Q0001', 'Q0002', 'Q0003'],
    lastSavedAt: '2026-12-10T09:39:40Z',
    warningCount: 2,
    suspensionReason: 'Simulated window focus loss threshold exceeded (2 events).',
    assistanceRequested: false,
  },
]

export const SEED_INCIDENTS: SecurityIncident[] = [
  {
    incidentId: 'INC-2026-0091',
    timestamp: '2026-12-10T09:40:12Z',
    examId: 'EX-DEMO2026',
    centreId: 'C001',
    centreLocation: 'Bengaluru (Registered Centre Address)',
    hallId: 'HALL-A',
    terminalId: 'TERM-C001-06',
    sessionId: 'SES-C001-006',
    paperId: 'P0002',
    eventType: 'unexpected_focus_loss',
    detectionMethod: 'browser_policy',
    confidenceStatus: 'manual_review_required',
    availableEvidence: '2 browser blur/visibility events recorded within 45s window.',
    externalDeviceId: 'Unavailable',
    gpsLocation: 'Unavailable',
    assignedInvestigatorId: 'usr-forensic-01',
    status: 'open',
    custodyHistory: [
      {
        timestamp: '2026-12-10T09:40:12Z',
        actorId: 'system-ghostkill',
        actorRole: 'invigilator',
        action: 'incident_created',
        note: 'Session SES-C001-006 placed in suspended state pending invigilator review.',
      },
    ],
  },
]

export const SEED_FORENSIC_REPORTS: ForensicInvestigationReport[] = [
  {
    investigationId: 'LR-0001',
    leakId: 'LK-0001',
    title: 'Suspected Social Channel Leak — Batch S1',
    createdAt: '2026-12-10T12:00:00Z',
    sourceDocumentName: 'synthetic-leak-sample-20q.txt',
    isSimulatedExtraction: true,
    extractedCount: 20,
    items: Array.from({ length: 20 }, (_, idx) => {
      const q = SEED_QUESTIONS[idx % SEED_QUESTIONS.length]
      const matchType = idx < 18 ? 'exact' : 'decoy'
      return {
        itemIndex: idx + 1,
        extractedText: matchType === 'decoy' ? `[SYNTHETIC] Decoy item #${idx + 1}?` : q.stem,
        matchedQuestionId: matchType === 'decoy' ? undefined : q.id,
        matchType,
        similarityScore: matchType === 'exact' ? 1.0 : 0.12,
        estimatedWordEditFraction: null,
      }
    }),
    sourceClassification: 'single_paper',
    paperHypotheses: [
      {
        paperId: 'P0002',
        centreIds: ['C001'],
        posteriorProbability: 0.93,
        credibleInterval: [0.85, 0.98],
        matchedCount: 18,
        uniqueEvidenceCount: 6,
      },
      {
        paperId: 'P0014',
        centreIds: ['C005'],
        posteriorProbability: 0.05,
        credibleInterval: [0.01, 0.12],
        matchedCount: 7,
        uniqueEvidenceCount: 0,
      },
    ],
    setterHypotheses: [
      {
        setterId: 'S01',
        setterName: 'Prof. Raghav Iyer (S01)',
        posteriorProbability: 0.05,
        matchedQuestionCount: 18,
      },
    ],
    overallConfidence: 0.9,
    estimatedDecoyFraction: 0.1,
    evidenceLimitations: [
      'Probabilistic attribution reflects statistical overlap and decoy hits; it does NOT establish individual guilt.',
      'Fixture/demonstration investigation; not produced by live Member 3 backend.',
      'External device identifiers and GPS coordinates are Unavailable.',
    ],
    evidenceHash: toSha256Hex('LR-0001'),
    exposedCentreIds: ['C001', 'C005'],
    status: 'needs_review',
    graph: {
      nodes: [
        { id: 'n-leak', type: 'leak_submission', label: 'LK-0001', subtitle: '20 extracted items (10% decoy)', relationshipKind: 'established', x: 60, y: 180 },
        { id: 'n-q1', type: 'question', label: 'Q0001..Q0018', subtitle: '18 exact matches, 2 decoys', relationshipKind: 'established', x: 300, y: 120 },
        { id: 'n-p2', type: 'selected_paper', label: 'P0002', subtitle: 'Posterior 0.93 [0.85, 0.98]', relationshipKind: 'probabilistic', x: 560, y: 80 },
        { id: 'n-p14', type: 'candidate_paper', label: 'P0014', subtitle: 'Posterior 0.05 [0.01, 0.12]', relationshipKind: 'probabilistic', x: 560, y: 230 },
        { id: 'n-c1', type: 'centre', label: 'C001', subtitle: 'Bengaluru Node', relationshipKind: 'established', x: 820, y: 60 },
        { id: 'n-inc', type: 'incident', label: 'INC-2026-0091', subtitle: 'Hall A · TERM-C001-06', relationshipKind: 'established', x: 820, y: 180 },
        { id: 'n-set', type: 'setter', label: 'S01 (Prof. R. Iyer)', subtitle: 'Setter Memory Hypothesis (0.05)', relationshipKind: 'probabilistic', x: 560, y: 340 },
      ],
      edges: [
        { id: 'e1', source: 'n-leak', target: 'n-q1', label: 'Text Match', relationshipKind: 'established' },
        { id: 'e2', source: 'n-q1', target: 'n-p2', label: '0.93 Posterior', relationshipKind: 'probabilistic' },
        { id: 'e3', source: 'n-q1', target: 'n-p14', label: '0.05 Posterior', relationshipKind: 'probabilistic' },
        { id: 'e4', source: 'n-p2', target: 'n-c1', label: 'Assigned To', relationshipKind: 'established' },
        { id: 'e5', source: 'n-c1', target: 'n-inc', label: 'Reported At', relationshipKind: 'established' },
        { id: 'e6', source: 'n-q1', target: 'n-set', label: '0.05 Hypothesis', relationshipKind: 'probabilistic' },
      ],
    },
  },
]

const GENESIS_HASH = '0'.repeat(64)

export const SEED_AUDIT_EVENTS: AuditEventView[] = [
  {
    eventId: 'EV-000001',
    sequence: 1,
    timestamp: '2026-12-10T06:45:00Z',
    examId: 'EX-DEMO2026',
    actorId: 'trustee-1',
    actorRole: 'trustee',
    action: 'trustee_approved',
    entityType: 'release',
    entityId: 'EX-DEMO2026',
    outcome: 'success',
    detail: 'Trustee 1 approved release commitment (quorum 1/3).',
    illustrativeHash: toSha256Hex('EV-000001'),
    prevEventHash: GENESIS_HASH,
    verificationStatus: 'unverified_mock',
  },
  {
    eventId: 'EV-000002',
    sequence: 2,
    timestamp: '2026-12-10T07:02:00Z',
    examId: 'EX-DEMO2026',
    actorId: 'trustee-2',
    actorRole: 'trustee',
    action: 'trustee_approved',
    entityType: 'release',
    entityId: 'EX-DEMO2026',
    outcome: 'success',
    detail: 'Trustee 2 approved release commitment (quorum 2/3).',
    illustrativeHash: toSha256Hex('EV-000002'),
    prevEventHash: toSha256Hex('EV-000001'),
    verificationStatus: 'unverified_mock',
  },
  {
    eventId: 'EV-000003',
    sequence: 3,
    timestamp: '2026-12-10T09:40:12Z',
    examId: 'EX-DEMO2026',
    actorId: 'usr-invig-01',
    actorRole: 'invigilator',
    action: 'decrypt_rejected',
    entityType: 'session',
    entityId: 'SES-C001-006',
    outcome: 'warning',
    detail: 'Session SES-C001-006 suspended for focus-loss policy review.',
    illustrativeHash: toSha256Hex('EV-000003'),
    prevEventHash: toSha256Hex('EV-000002'),
    verificationStatus: 'unverified_mock',
  },
]

const REQ_ROWS: Array<[string, string, string, string]> = [
  ['R01', 'Scale', 'M1', '500 examination centres'],
  ['R02', 'Scale', 'M1', '100 centres offline at release time'],
  ['R03', 'Question Bank', 'M2', '3,000 questions across 10 topics'],
  ['R04', 'Question Bank', 'M2', '40 setters contributing exactly 75 questions each'],
  ['R05', 'Paper Composition', 'M2', '90 unique questions per paper; 9 per topic; 1 mark each'],
  ['R06', 'Paper Composition', 'M2', 'Maximum 6 questions from any one setter per paper'],
  ['R07', 'Paper Composition', 'M2', 'Distinct papers'],
  ['R08', 'Fairness', 'M2', 'Rasch expected-score spread <= 0.5 at theta = -1, 0, +1'],
  ['R09', 'Fairness', 'M2', 'Difficulty-balanced papers; controlled setter exposure'],
  ['R10', 'Selection', 'M1', '1,500 candidates, 3/centre, blind selection of 1, frozen assignments'],
  ['R11', 'Release Security', 'M1', 'Five trustees; at least three approvals required'],
  ['R12', 'Release Security', 'M1', 'Valid centre credentials required'],
  ['R13', 'Release Security', 'M1', 'Time-bound: no decrypt before T under trustee+centre collusion'],
  ['R14', 'Release Security', 'M1', 'Complete offline release payload <= 200 bytes'],
  ['R15', 'Release Security', 'M1', 'Secure retrieval during connectivity failure'],
  ['R16', 'Release Security', 'M1', 'Token components authenticated and bound to exam, centre, paper'],
  ['R17', 'Integrity', 'M1', 'Verifiable assignment integrity (Merkle root)'],
  ['R18', 'Integrity', 'M1', 'Trustworthy accountability (hash-chained audit trail)'],
  ['R19', 'Leak Intelligence', 'M3', 'Investigate leaks containing 20-90 questions'],
  ['R20', 'Leak Intelligence', 'M3', 'Partial and altered leaks up to 10% word edits'],
  ['R21', 'Leak Intelligence', 'M3', 'Fabricated items up to 20% decoys'],
  ['R22', 'Leak Intelligence', 'M3', 'Setter-memory leaks'],
  ['R23', 'Leak Intelligence', 'M3', 'Mixed-source leaks from up to three papers'],
  ['R24', 'Leak Intelligence', 'M3', 'Evidence-based attribution with uncertainty reporting'],
  ['R25', 'Disclosure Control', 'M1', 'Protected answer metadata separated from distributed paper data'],
  ['R26', 'Cryptography', 'M1', 'Established libraries only (AES-256-GCM, X25519, HKDF, Shamir, Ed25519)'],
  ['R27', 'Time Lock', 'M1', 'Not local-clock-only; independent time service secret'],
  ['R28', 'Reporting', 'M1+M4', 'Dashboard and compliance report covering every requirement'],
]

export const SEED_COMPLIANCE_CHECKS: ComplianceCheckView[] = REQ_ROWS.map(
  ([id, category, owner, desc]) => ({
    checkId: id,
    category,
    owner,
    requirement: desc,
    status: 'pending',
    measuredValue: null,
    threshold: id === 'R08' ? '<= 0.5 marks' : id === 'R14' ? '<= 200 bytes' : null,
    evidenceSummary:
      'Pending backend/module integration per docs/TESTING.md; UI contract visualization ready.',
    testRef: null,
    lastEvaluatedAt: '2026-12-10T12:00:00Z',
  })
)
