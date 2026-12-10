import { useMemo, useState } from 'react'
import { GraduationCap, UserPlus } from 'lucide-react'
import { ContextInspector } from '@/components/shared/ContextInspector'
import { DataTable } from '@/components/shared/DataTable'
import { DotMatrixNumber } from '@/components/shared/DotMatrixNumber'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { Modal } from '@/components/ui/Modal'
import { useAegisStore } from '@/stores/aegisStore'
import type { StudentExamSession } from '@/types/generated/contracts'

export function CentreCandidatesPage() {
  const session = useAegisStore((s) => s.session)
  const studentSessions = useAegisStore((s) => s.studentSessions)
  const pushToast = useAegisStore((s) => s.pushToast)

  const centreId = session?.user.assignedCentreId ?? 'C001'
  const [statusFilter, setStatusFilter] = useState<'all' | 'ready' | 'active' | 'submitted'>('all')
  const [selected, setSelected] = useState<StudentExamSession | null>(null)
  const [provisionOpen, setProvisionOpen] = useState(false)
  const [newCandidateRef, setNewCandidateRef] = useState('CAND-2026-0199')
  const [newHallId, setNewHallId] = useState('HALL-A')

  const scoped = useMemo(() => {
    const mine = studentSessions.filter((s) => s.centreId === centreId)
    if (statusFilter === 'all') return mine
    if (statusFilter === 'ready') return mine.filter((s) => s.securityState === 'ready')
    if (statusFilter === 'active') {
      return mine.filter((s) => s.securityState === 'active' || s.securityState === 'resumed')
    }
    return mine.filter((s) => s.securityState === 'submitted')
  }, [studentSessions, centreId, statusFilter])

  const counts = useMemo(() => {
    const mine = studentSessions.filter((s) => s.centreId === centreId)
    return {
      total: mine.length,
      notStarted: mine.filter((s) => s.securityState === 'ready').length,
      inProgress: mine.filter((s) => s.securityState === 'active' || s.securityState === 'resumed').length,
      submitted: mine.filter((s) => s.securityState === 'submitted').length,
    }
  }, [studentSessions, centreId])

  function handleProvisionCandidate() {
    const ref = newCandidateRef.trim().toUpperCase()
    if (!ref) return
    const nextIdx = studentSessions.length + 1
    const created: StudentExamSession = {
      sessionId: `SES-${centreId}-${String(nextIdx).padStart(3, '0')}`,
      studentUserId: `usr-cand-${nextIdx}`,
      candidateRef: ref,
      examId: 'EX-DEMO2026',
      centreId,
      hallId: newHallId.trim() || 'HALL-A',
      terminalId: `TERM-${centreId}-${String(nextIdx).padStart(2, '0')}`,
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
    }
    useAegisStore.setState((s) => ({ studentSessions: [...s.studentSessions, created] }))
    setSelected(created)
    setProvisionOpen(false)
    pushToast({
      title: `Candidate Provisioned (${ref})`,
      description: `Synthetic session ${created.sessionId} registered for ${centreId}.`,
      tone: 'success',
    })
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={`Centre Candidate Roster (${centreId})`}
        subtitle="Manage candidate registration states and active local examination sessions without surveillance features."
        badge={<SimulatedBadge label="Mock Candidate Roster" />}
        actions={
          <Button size="sm" variant="primary" onClick={() => setProvisionOpen(true)}>
            <UserPlus className="h-3.5 w-3.5" />
            Provision Candidate (Demo)
          </Button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-4">
        <GlassPanel className="!p-4">
          <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
            <span>Registered Candidates</span>
            <GraduationCap className="h-4 w-4 text-[#FFD60A]" />
          </div>
          <div className="mt-1">
            <DotMatrixNumber value={counts.total} size="md" tone="yellow" />
          </div>
        </GlassPanel>
        <GlassPanel className="!p-4">
          <p className="text-xs text-[#A1A1AA]">Not Started</p>
          <div className="mt-1">
            <DotMatrixNumber value={counts.notStarted} size="md" tone="white" />
          </div>
        </GlassPanel>
        <GlassPanel className="!p-4">
          <p className="text-xs text-[#A1A1AA]">In Progress</p>
          <div className="mt-1">
            <DotMatrixNumber value={counts.inProgress} size="md" tone="yellow" />
          </div>
        </GlassPanel>
        <GlassPanel className="!p-4">
          <p className="text-xs text-[#A1A1AA]">Submitted</p>
          <div className="mt-1">
            <DotMatrixNumber value={counts.submitted} size="md" tone="white" />
          </div>
        </GlassPanel>
      </div>

      <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1">
          <DataTable
            data={scoped}
            searchPlaceholder="Search candidates by ID, session, or hall..."
            onRowClick={(row) => setSelected(row)}
            toolbarExtra={
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
                className="h-8 w-40 text-xs"
              >
                <option value="all">All States</option>
                <option value="ready">Not Started</option>
                <option value="active">In Progress</option>
                <option value="submitted">Submitted</option>
              </Select>
            }
            columns={[
              {
                accessorKey: 'candidateRef',
                header: 'Candidate ID',
                cell: (c) => (
                  <span className="font-mono-tech font-semibold text-[#FFD60A]">
                    {String(c.getValue())}
                  </span>
                ),
              },
              {
                accessorKey: 'sessionId',
                header: 'Session ID',
                cell: (c) => <span className="font-mono-tech text-xs">{String(c.getValue())}</span>,
              },
              { accessorKey: 'hallId', header: 'Hall' },
              { accessorKey: 'terminalId', header: 'Terminal' },
              {
                accessorKey: 'securityState',
                header: 'Session State',
                cell: (c) => {
                  const val = String(c.getValue())
                  return (
                    <StatusTag
                      tone={val === 'submitted' ? 'active' : val === 'suspended' ? 'danger' : 'outline'}
                    >
                      {val.toUpperCase()}
                    </StatusTag>
                  )
                },
              },
            ]}
          />
        </div>

        <ContextInspector
          open
          title={selected ? selected.candidateRef : 'Select Candidate'}
          subtitle={selected ? `${selected.centreId} · ${selected.hallId} · ${selected.securityState.toUpperCase()}` : 'Click a candidate row'}
        >
          {selected ? (
            <dl className="space-y-2 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-[#A1A1AA]">Session ID</dt>
                <dd className="font-mono-tech text-white">{selected.sessionId}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[#A1A1AA]">Terminal</dt>
                <dd className="font-mono-tech text-white">{selected.terminalId}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[#A1A1AA]">Exam ID</dt>
                <dd className="font-mono-tech text-white">{selected.examId}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[#A1A1AA]">Saved Count</dt>
                <dd className="text-white">{Object.keys(selected.answers).length} (redacted)</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[#A1A1AA]">Remaining</dt>
                <dd className="font-mono-tech text-white">{selected.remainingSeconds}s</dd>
              </div>
            </dl>
          ) : (
            <p className="text-xs text-[#A1A1AA]">
              Response option details remain protected on the local examination server.
            </p>
          )}
        </ContextInspector>
      </div>

      <Modal
        open={provisionOpen}
        onClose={() => setProvisionOpen(false)}
        title="Provision Synthetic Candidate (Demo)"
        subtitle={`Centre ${centreId} · Pending live M1 candidate roster endpoint`}
        footer={
          <>
            <Button size="sm" variant="secondary" onClick={() => setProvisionOpen(false)}>
              Cancel
            </Button>
            <Button size="sm" variant="primary" onClick={handleProvisionCandidate}>
              Provision Candidate
            </Button>
          </>
        }
      >
        <div className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block text-[#E3E5E8]">Candidate Reference ID</label>
            <Input
              value={newCandidateRef}
              onChange={(e) => setNewCandidateRef(e.target.value)}
              className="font-mono-tech"
            />
          </div>
          <div>
            <label className="mb-1 block text-[#E3E5E8]">Hall ID</label>
            <Input
              value={newHallId}
              onChange={(e) => setNewHallId(e.target.value)}
              className="font-mono-tech"
            />
          </div>
        </div>
      </Modal>
    </div>
  )
}
