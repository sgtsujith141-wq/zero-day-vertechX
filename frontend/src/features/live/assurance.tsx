/** Live assurance: centre registration, GhostLedger, compliance (R01–R28), audit trail. */
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Anchor, FileUp, ShieldCheck } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { KV, LiveBadge, Mono, NoExam, QueryView, SectionTitle, Tag, short, useAction } from '@/features/live/kit'
import {
  useChainStatus,
  useCentresLive,
  useCompliance,
  useDashboard,
  useLiveExamId,
  type ComplianceCheckLive,
} from '@/services/live/hooks'
import { centralFetch, isCentreLocalSession, localFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'

export function LiveCentres() {
  const centres = useCentresLive()
  const { examId } = useLiveExamId()
  const dash = useDashboard(examId)
  const { run, busy } = useAction()
  const [record, setRecord] = useState<Record<string, unknown> | null>(null)
  const [err, setErr] = useState<string | null>(null)
  return (
    <div className="space-y-5">
      <PageHeader title="Centres" subtitle="Registered examination centres and their credential commitments" badge={<LiveBadge />} />
      <GlassPanel>
        <SectionTitle>Register a centre</SectionTitle>
        <p className="text-xs text-[#A1A1AA]">
          On the centre laptop run <Mono>python -m offline_client keygen --centre-id C001 --out cred.json --public-out centre.json</Mono>.
          The private credential never leaves that laptop; upload only <Mono>centre.json</Mono> (public keys + commitment) here.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <input
            type="file"
            accept="application/json,.json"
            className="text-xs"
            onChange={async (e) => {
              setErr(null)
              setRecord(null)
              const f = e.target.files?.[0]
              if (!f) return
              try {
                const j = JSON.parse(await f.text()) as Record<string, unknown>
                if ('ed25519_private_b64' in j || 'x25519_private_b64' in j || JSON.stringify(j).includes('private')) {
                  throw new Error('this file contains private key material — upload only the public record')
                }
                if (typeof j.centre_id !== 'string') throw new Error('not a centre public record')
                setRecord(j)
              } catch (x) {
                setErr(x instanceof Error ? x.message : 'invalid file')
              }
            }}
          />
          <Button
            size="sm"
            variant="primary"
            disabled={!record || busy !== null}
            loading={busy === 'Register centre'}
            onClick={async () => {
              const r = await run('Register centre', () => centralFetch<{ centre_id: string }>('/api/v1/centres', { method: 'POST', body: record }),
                (x) => `${x.centre_id} registered (credential commitment verified)`)
              if (r) setRecord(null)
            }}
          >
            <FileUp className="h-3.5 w-3.5" /> Register {record ? String(record.centre_id) : ''}
          </Button>
        </div>
        {err && <p className="mt-2 text-xs text-white">Rejected locally: {err}</p>}
      </GlassPanel>
      <QueryView query={centres} title="centres">
        {(list) => (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <MetricTile label="Registered" value={list.length} target="500 at official scale" />
              <MetricTile label="Offline at release" value={list.filter((c) => c.connectivity_at_release === 'offline').length} />
              {dash.data &&
                Object.entries(dash.data.centres.by_status)
                  .slice(0, 2)
                  .map(([k, v]) => <MetricTile key={k} label={`Status: ${k}`} value={v} />)}
            </div>
            <DataTable
              data={list}
              columns={[
                { accessorKey: 'centre_id', header: 'Centre', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                { accessorKey: 'name', header: 'Name' },
                { accessorKey: 'region', header: 'Region' },
                { accessorKey: 'connectivity_at_release', header: 'At release', cell: (c) => <Tag ok={c.getValue() === 'online'}>{String(c.getValue())}</Tag> },
                { accessorKey: 'credential_commitment', header: 'Credential commitment', cell: (c) => <Mono>{short(String(c.getValue()), 20)}</Mono> },
              ]}
            />
          </>
        )}
      </QueryView>
    </div>
  )
}

export function LiveLedger() {
  const { examId } = useLiveExamId()
  const chain = useChainStatus(examId)
  const role = useAegisStore((s) => s.session?.user.role)
  const commitment = useQuery({
    queryKey: ['live', 'commitment', examId],
    queryFn: () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/assignments/commitment`, { auth: false }),
    enabled: Boolean(examId),
    retry: false,
  })
  const { run, busy } = useAction()
  const [verify, setVerify] = useState<Record<string, unknown> | null>(null)
  const [anchor, setAnchor] = useState<Record<string, unknown> | null>(null)
  if (!examId) {
    return (
      <div className="space-y-5">
        <PageHeader title="GhostLedger" subtitle="Assignment commitment and blockchain anchor" badge={<LiveBadge />} />
        <NoExam />
      </div>
    )
  }
  return (
    <div className="space-y-5">
      <PageHeader title="GhostLedger" subtitle="Signed assignment root, on-chain anchor and integrity verification" badge={<LiveBadge />} />
      <QueryView query={commitment} title="assignment commitment">
        {(c) => (
          <GlassPanel>
            <SectionTitle>Signed assignment commitment</SectionTitle>
            <KV
              rows={[
                ['Merkle root', <Mono key="r">{String(c.merkle_root_sha256)}</Mono>],
                ['Assignments', String(c.num_assignments)],
                ['Frozen at', <Mono key="f">{String(c.frozen_at)}</Mono>],
                ['Signer key', <Mono key="k">{String(c.signer_key_id)}</Mono>],
                ['Anchor transaction', <Mono key="t">{String(c.chain_tx_hash ?? 'not anchored')}</Mono>],
              ]}
            />
          </GlassPanel>
        )}
      </QueryView>
      <QueryView query={chain} title="blockchain status">
        {(ch) => (
          <GlassPanel>
            <SectionTitle>On-chain verification</SectionTitle>
            <div className="flex flex-wrap gap-2">
              <Tag ok={Boolean(ch.configured)}>chain {ch.configured ? 'configured' : 'not configured'}</Tag>
              <Tag ok={Boolean(ch.anchored)}>{ch.anchored ? 'anchored' : 'not anchored'}</Tag>
              <Tag ok={Boolean(ch.verified)}>{ch.verified ? 'on-chain root matches signed root' : `not verified${ch.reason ? `: ${String(ch.reason)}` : ''}`}</Tag>
            </div>
            {Boolean(ch.onchain) && (
              <div className="mt-3">
                <KV rows={Object.entries(ch.onchain as Record<string, unknown>).map(([k, v]) => [k, <Mono key={k}>{String(v)}</Mono>])} />
              </div>
            )}
          </GlassPanel>
        )}
      </QueryView>
      {(role === 'exam_authority' || role === 'security_ops') && <AuditChainsPanel examId={examId} />}
      {role === 'exam_authority' && (
        <GlassPanel>
          <SectionTitle>Actions</SectionTitle>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="secondary"
              disabled={busy !== null}
              loading={busy === 'Verify assignments'}
              onClick={async () => setVerify((await run('Verify assignments', () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/assignments:verify`), (x) => (x.ok ? 'recomputed root matches the signed root' : 'MISMATCH'))) ?? null)}
            >
              <ShieldCheck className="h-3.5 w-3.5" /> Recompute & verify assignment root
            </Button>
            <Button
              size="sm"
              variant="secondary"
              disabled={busy !== null}
              loading={busy === 'Anchor on blockchain'}
              onClick={async () => setAnchor((await run('Anchor on blockchain', () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/chain:anchor`, { method: 'POST', timeoutMs: 60_000 }), (x) => (x.anchored ? `tx ${String(x.tx_hash)}` : `NOT anchored: ${String(x.reason)}`))) ?? null)}
            >
              <Anchor className="h-3.5 w-3.5" /> Anchor root
            </Button>
          </div>
          {verify && <div className="mt-3"><KV rows={Object.entries(verify).map(([k, v]) => [k, <Mono key={k}>{String(v)}</Mono>])} /></div>}
          {anchor && (
            <p className="mt-3 text-sm">
              {anchor.anchored ? <Tag ok>anchored · tx {String(anchor.tx_hash)}</Tag> : <Tag>NOT anchored: {String(anchor.reason)}</Tag>}
            </p>
          )}
        </GlassPanel>
      )}
    </div>
  )
}

const statusTone = (s: string) => (s === 'pass' ? 'pass' : s === 'fail' ? 'fail' : 'pending')

export function LiveCompliance() {
  const { examId } = useLiveExamId()
  const comp = useCompliance(examId)
  return (
    <div className="space-y-5">
      <PageHeader title="Compliance" subtitle="All 28 official requirements, evaluated live by the backend" badge={<LiveBadge />} />
      {!examId ? (
        <NoExam />
      ) : (
        <QueryView query={comp} title="compliance report">
          {(c) => {
            const counts = { pass: 0, fail: 0, pending: 0 }
            c.checks.forEach((x) => (counts[x.status] += 1))
            return (
              <>
                <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="compliance-summary">
                  <MetricTile label="Requirements" value={c.checks.length} target="28" />
                  <MetricTile label="Pass" value={counts.pass} tone="success" />
                  <MetricTile label="Fail" value={counts.fail} tone={counts.fail ? 'critical' : 'default'} />
                  <MetricTile label="Pending" value={counts.pending} tone={counts.pending ? 'warning' : 'default'} />
                </div>
                <p className="text-xs text-[#A1A1AA]">
                  Exam {c.exam_id} · overall <b>{c.overall_status}</b> · evaluated {c.generated_at}. Status reflects THIS exam's live data; scale
                  requirements (500 centres) pass only when measured at that scale.
                </p>
                <GlassPanel className="p-0 sm:p-0">
                  <table className="w-full text-left text-xs" data-testid="compliance-table">
                    <thead className="border-b border-white/15 text-[#A1A1AA]">
                      <tr>
                        <th className="p-2">ID</th>
                        <th className="p-2">Requirement</th>
                        <th className="p-2">Status</th>
                        <th className="p-2">Measured</th>
                        <th className="p-2">Threshold</th>
                        <th className="p-2">Evidence / explanation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {c.checks.map((x: ComplianceCheckLive) => (
                        <tr key={x.requirement_id} data-testid={`req-${x.requirement_id}`} data-status={statusTone(x.status)} className="border-b border-white/5 align-top">
                          <td className="p-2 font-mono-tech text-[#FFD60A]">{x.requirement_id}</td>
                          <td className="p-2">{x.description}</td>
                          <td className="p-2"><Tag ok={x.status === 'pass'} warn={x.status === 'pending'}>{x.status}</Tag></td>
                          <td className="p-2 font-mono-tech">{x.measured_value ?? '—'}</td>
                          <td className="p-2 font-mono-tech">{x.threshold ?? '—'}</td>
                          <td className="p-2 text-[#E3E5E8]">
                            {x.evidence}
                            {x.test_ref && <div className="mt-1 font-mono-tech text-[10px] text-[#A1A1AA]">{x.test_ref}</div>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </GlassPanel>
              </>
            )
          }}
        </QueryView>
      )}
    </div>
  )
}

type AuditView = {
  events: Array<{ sequence: number; timestamp: string; actor_id: string; action: string; chain_id?: string; event_sha256: string; centre_id?: string | null }>
  verification: Record<string, { ok: boolean; length: number; head: string; errors: string[] }>
}

export function LiveAudit() {
  const { examId } = useLiveExamId()
  // D055: a superintendent signed in on the centre server sees this centre's own signed chain (verified by central
  // after synchronisation); the central audit trail needs a central session.
  const centreLocal = isCentreLocalSession()
  const audit = useQuery({
    queryKey: ['live', 'audit', examId, centreLocal],
    queryFn: async (): Promise<AuditView> =>
      centreLocal
        ? { events: (await localFetch<{ events: AuditView['events'] }>('/local/v1/audit')).events, verification: {} }
        : centralFetch<AuditView>(`/api/v1/exams/${examId}/audit`),
    enabled: Boolean(examId),
    refetchInterval: 6000,
  })
  return (
    <div className="space-y-5">
      <PageHeader title="Audit Trail" subtitle="Signed, hash-chained audit events (central and synchronised centre chains)" badge={<LiveBadge />} />
      {!examId ? (
        <NoExam />
      ) : (
        <QueryView query={audit} title="audit trail">
          {(a) => (
            <>
              <GlassPanel>
                <SectionTitle>{centreLocal ? 'This centre\'s local chain (central verifies it on synchronisation)' : 'Chain verification (signatures + hash links, recomputed now)'}</SectionTitle>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(a.verification).map(([k, v]) => (
                    <Tag key={k} ok={v.ok}>
                      {k}: {v.ok ? `verified (${v.length})` : `FAILED: ${v.errors[0] ?? ''}`}
                    </Tag>
                  ))}
                </div>
              </GlassPanel>
              <DataTable
                data={[...a.events].reverse()}
                columns={[
                  { accessorKey: 'sequence', header: '#' },
                  { accessorKey: 'timestamp', header: 'Time', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                  { accessorKey: 'actor_id', header: 'Actor', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                  { accessorKey: 'action', header: 'Action' },
                  {
                    accessorKey: 'details',
                    header: 'Details (non-sensitive summary)',
                    cell: (c) => {
                      const d = (c.getValue() ?? {}) as Record<string, unknown>
                      const t = Object.entries(d).map(([k, v]) => `${k}=${String(v)}`).join(' · ')
                      return <span className="text-[11px] text-[#A1A1AA]">{t.length > 160 ? `${t.slice(0, 160)}…` : t}</span>
                    },
                  },
                  { accessorKey: 'event_sha256', header: 'Event hash', cell: (c) => <Mono>{short(String(c.getValue()), 16)}</Mono> },
                ]}
              />
            </>
          )}
        </QueryView>
      )}
    </div>
  )
}

type ChainRow = { chain_id: string; actor_type: string | null; length: number; chain_status: string; sync_status: string; anchor_status: string; checkpoint_status: string; errors: string[] }

/** Every signed audit chain central holds for this exam (central + each centre's synced chain), verified in full. */
function AuditChainsPanel({ examId }: { examId: string }) {
  const snap = useQuery({
    queryKey: ['live', 'audit-snapshot', examId],
    queryFn: () => centralFetch<{ snapshot_sha256: string; taken_at: string; chains: ChainRow[] }>(
      `/api/v1/exams/${examId}/forensics/audit-snapshot?actions=chain_anchored`),
    refetchInterval: 15_000,
    retry: false,
  })
  return (
    <QueryView query={snap} title="audit chains">
      {(v) => {
        const bad = v.chains.filter((c) => c.chain_status !== 'verified')
        return (
          <GlassPanel>
            <SectionTitle>Signed audit chains held by central</SectionTitle>
            <div className="flex flex-wrap gap-2 text-xs" data-testid="audit-chains-summary">
              <Tag ok={bad.length === 0}>{bad.length === 0 ? `all ${v.chains.length} chains verified` : `${bad.length} of ${v.chains.length} chains NOT verified`}</Tag>
              <Tag>snapshot {short(v.snapshot_sha256)}</Tag>
            </div>
            <DataTable
              data={v.chains}
              columns={[
                { accessorKey: 'chain_id', header: 'Chain', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                { accessorKey: 'actor_type', header: 'Actor' },
                { accessorKey: 'length', header: 'Events' },
                { accessorKey: 'chain_status', header: 'Signatures + hash chain', cell: (c) => <Tag ok={c.getValue() === 'verified'}>{String(c.getValue())}</Tag> },
                { accessorKey: 'sync_status', header: 'Sync' },
                { accessorKey: 'checkpoint_status', header: 'Checkpoint' },
              ]}
            />
          </GlassPanel>
        )
      }}
    </QueryView>
  )
}
