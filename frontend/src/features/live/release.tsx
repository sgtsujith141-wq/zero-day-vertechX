/** Live release authorization: trustee quorum, time-lock, trustee key enrolment, offline tokens. */
import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileUp, KeyRound, QrCode, ShieldCheck } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { KV, LiveBadge, Mono, NoExam, QueryView, SectionTitle, Tag, short, useAction } from '@/features/live/kit'
import {
  useApprovalStatus,
  useCentresLive,
  useLiveExamId,
  useTrustees,
  type ApprovalStatusResponse,
} from '@/services/live/hooks'
import { BrowserTrusteeSigner } from '@/features/live/trusteeBrowserSign'
import { centralFetch } from '@/services/live/liveApi'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

function Countdown({ releaseAt }: { releaseAt: string }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [])
  // display only; the time service enforces T
  const left = Math.max(0, Math.floor((Date.parse(releaseAt) - now) / 1000))
  const h = Math.floor(left / 3600)
  const m = Math.floor((left % 3600) / 60)
  const s = left % 60
  return <span className="font-mono-tech">{left === 0 ? 'T reached' : `${h}h ${m}m ${s}s`}</span>
}

export function QuorumPanel({ status }: { status: ApprovalStatusResponse }) {
  return (
    <GlassPanel>
      <SectionTitle>Trustee quorum & time-lock</SectionTitle>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <MetricTile label="Verified approvals" value={`${status.valid_trustees.length}/${status.required}`} tone={status.quorum_reached ? 'success' : 'default'} />
        <MetricTile label="Quorum" value={status.quorum_reached ? 'REACHED' : 'NOT REACHED'} tone={status.quorum_reached ? 'success' : 'warning'} />
        <MetricTile label="Release time T" value={status.time_lock.release_at.slice(11, 19)} meta={status.time_lock.release_at.slice(0, 10)} />
        <MetricTile label="Time-lock (central clock, display only)" value={String(status.time_lock.seconds_remaining)} meta="seconds remaining" />
      </div>
      <p className="mt-3 text-xs text-[#A1A1AA]">
        Countdown: <Countdown releaseAt={status.time_lock.release_at} /> · Enforced by {status.time_lock.enforced_by}. Exam state {status.state}.
        {status.key_mode && ` Trustee keys: ${status.key_mode === 'external' ? 'held on trustee devices' : 'central per-trustee stores (development mode)'}.`}
      </p>
      {status.note && <p className="mt-2 text-xs text-[#A1A1AA]">{status.note}</p>}
      {status.trustees.length > 0 && (
        <div className="mt-4">
          <DataTable
            data={status.trustees}
            columns={[
              { accessorKey: 'trustee_id', header: 'Trustee', cell: (c) => <Mono>T{String(c.getValue())}</Mono> },
              { accessorKey: 'decision', header: 'Decision', cell: (c) => <Tag ok={c.getValue() === 'approve'}>{String(c.getValue() ?? 'pending')}</Tag> },
              { accessorKey: 'signature', header: 'Signature (verified server-side)', cell: (c) => <Tag ok={c.getValue() === 'verified'} warn={String(c.getValue()).startsWith('invalid')}>{String(c.getValue())}</Tag> },
              { accessorKey: 'key_id', header: 'Key id', cell: (c) => <Mono>{short(c.getValue() as string, 20)}</Mono> },
              { accessorKey: 'signed_at', header: 'Signed at', cell: (c) => <Mono>{String(c.getValue() ?? '—')}</Mono> },
            ]}
          />
        </div>
      )}
    </GlassPanel>
  )
}

function TrusteeEnrolment() {
  const trustees = useTrustees()
  const { run, busy } = useAction()
  const [tid, setTid] = useState('1')
  const [pub, setPub] = useState('')
  return (
    <QueryView query={trustees} title="trustee keys">
      {(t) => (
        <GlassPanel>
          <SectionTitle>Trustee approval keys ({t.key_mode})</SectionTitle>
          <div className="flex flex-wrap gap-2">
            {t.trustees.map((x) => (
              <Tag key={x.trustee_id} ok={x.key_source === 'trustee_device'} warn={x.key_source === 'central_store'}>
                T{x.trustee_id}: {x.key_source.replace(/_/g, ' ')} {x.key_id ? `· ${short(x.key_id, 12)}` : ''}
              </Tag>
            ))}
          </div>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            Each trustee runs <Mono>python -m trustee_signer init</Mono> on their own device and hands you the printed public key.
            Enrolment is permanent for this deployment.
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-[100px_1fr_auto]">
            <select value={tid} onChange={(e) => setTid(e.target.value)} className="h-11 rounded-[10px] border border-white/30 bg-[#080809] px-3 text-sm">
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>T{n}</option>
              ))}
            </select>
            <Input value={pub} onChange={(e) => setPub(e.target.value.trim())} placeholder="public_key_b64 from the trustee device" className="font-mono-tech" />
            <Button
              variant="secondary"
              loading={busy === 'Enrol trustee key'}
              disabled={busy !== null || pub.length < 40}
              onClick={async () => {
                const r = await run('Enrol trustee key', () =>
                  centralFetch<{ status: string; key_id: string }>(`/api/v1/trustees/${tid}/key`, { method: 'POST', body: { public_key_b64: pub } }),
                  (x) => `T${tid}: ${x.status} (${x.key_id})`)
                if (r) setPub('')
              }}
            >
              <KeyRound className="h-3.5 w-3.5" /> Enrol
            </Button>
          </div>
        </GlassPanel>
      )}
    </QueryView>
  )
}

function OfflineTokenIssuer({ examId }: { examId: string }) {
  const centres = useCentresLive()
  const { run, busy } = useAction()
  const [cid, setCid] = useState('')
  const [tok, setTok] = useState<{ token_b64: string; raw_bytes: number; encoded_bytes: number; qr_svg?: string; emergency?: boolean } | null>(null)
  const [reason, setReason] = useState('')
  const all = centres.data ?? []
  const chosen = all.find((c) => c.centre_id === cid)
  const emergency = chosen?.connectivity_at_release === 'online'
  return (
    <GlassPanel>
      <SectionTitle>Offline release token</SectionTitle>
      <p className="mb-3 text-xs text-[#A1A1AA]">
        Issued only after T with a valid trustee quorum. Transfer by QR code or by reading the 132-character text to the superintendent.
        The token is shown once here and is never stored by this browser.
      </p>
      <div className="flex flex-wrap gap-2">
        <select value={cid} onChange={(e) => setCid(e.target.value)} className="h-11 min-w-[160px] rounded-[10px] border border-white/30 bg-[#080809] px-3 text-sm">
          <option value="">Select centre</option>
          {all.map((c) => (
            <option key={c.centre_id} value={c.centre_id}>
              {c.centre_id} ({c.connectivity_at_release === 'online' ? 'online — emergency only' : 'offline'})
            </option>
          ))}
        </select>
        <Button
          variant="primary"
          disabled={!cid || busy !== null || (emergency && reason.trim().length < 10)}
          loading={busy === 'Issue offline token'}
          onClick={async () => {
            setTok(null)
            const q = emergency ? `&reason=${encodeURIComponent(reason.trim())}` : ''
            const r = await run('Issue offline token', () =>
              centralFetch<{ token_b64: string; raw_bytes: number; encoded_bytes: number; qr_svg?: string; emergency?: boolean }>(
                `/api/v1/exams/${examId}/release/${cid}/offline-token?qr=true${q}`, { method: 'POST' }),
              (x) => `${x.raw_bytes} B raw / ${x.encoded_bytes} B encoded`)
            if (r) setTok(r)
          }}
        >
          <QrCode className="h-3.5 w-3.5" /> Issue token
        </Button>
      </div>
      {emergency && (
        <div className="mt-3 rounded-[10px] border border-[#FFD60A]/60 p-3 text-xs text-[#E3E5E8]" data-testid="emergency-token">
          <p>
            <strong className="text-[#FFD60A]">Emergency path.</strong> {cid} is registered as an ONLINE centre. Use this only if its
            central link failed before T. The same rules apply: three trustee approvals, the independent time lock at T, and a
            token bound to {cid} and its paper. The reason is recorded in the signed audit chain.
          </p>
          <Input value={reason} onChange={(e) => setReason(e.target.value.slice(0, 160))} placeholder="Reason (e.g. central link to C001 lost at T−4 min)" className="mt-2" />
        </div>
      )}
      {tok && (
        <div className="mt-4 grid gap-4 sm:grid-cols-[220px_1fr]">
          {tok.qr_svg && (
            <img
              alt={`Offline release token QR for ${cid}`}
              className="w-[220px] bg-white p-2"
              src={`data:image/svg+xml;base64,${btoa(tok.qr_svg)}`}
            />
          )}
          <div>
            <KV rows={[['Centre', cid], ['Size', `${tok.raw_bytes} B raw · ${tok.encoded_bytes} B Base64`]]} />
            <textarea readOnly value={tok.token_b64} className="mt-3 h-24 w-full rounded-[10px] border border-white/30 bg-[#080809] p-2 font-mono-tech text-xs" />
            <Button size="xs" variant="ghost" onClick={() => setTok(null)}>Clear from screen</Button>
          </div>
        </div>
      )}
    </GlassPanel>
  )
}

export function LiveSecureRelease() {
  const { examId } = useLiveExamId()
  const role = useAegisStore((s) => s.session?.user.role)
  const status = useApprovalStatus(examId)
  if (role === 'centre_admin') return <LiveCentreReleaseRedirect />
  return (
    <div className="space-y-5">
      <PageHeader title="Secure Release" subtitle="Independent 3-of-5 trustee authorization and time-locked release" badge={<LiveBadge />} />
      {!examId ? (
        <NoExam />
      ) : (
        <>
          <QueryView query={status} title="approval status">
            {(s) => <QuorumPanel status={s} />}
          </QueryView>
          {role === 'exam_authority' && <TrusteeEnrolment />}
          {role === 'exam_authority' && <OfflineTokenIssuer examId={examId} />}
        </>
      )}
    </div>
  )
}

function LiveCentreReleaseRedirect() {
  // Superintendents release through their own centre server (Centre > Paper Release).
  return (
    <div className="space-y-5">
      <PageHeader title="Paper Release" subtitle="Release is performed by this centre's examination server" badge={<LiveBadge />} />
      <GlassPanel>
        <p className="text-sm text-[#E3E5E8]">Use <Mono>Centre › Offline Server</Mono> for online release, offline token entry and synchronization.</p>
      </GlassPanel>
    </div>
  )
}

export function LiveTrustee({ section }: { section: 'overview' | 'authorize' | 'status' | 'history' }) {
  const { examId } = useLiveExamId()
  const user = useAegisStore((s) => s.session?.user)
  const status = useApprovalStatus(examId)
  const commitment = useQuery({
    queryKey: ['live', 'commitment', examId],
    queryFn: () => centralFetch<Record<string, unknown>>(`/api/v1/exams/${examId}/assignments/commitment`, { auth: false }),
    enabled: Boolean(examId),
    retry: false,
  })
  const { run, busy } = useAction()
  const [fileText, setFileText] = useState<string | null>(null)
  const [fileErr, setFileErr] = useState<string | null>(null)
  const n = user?.assignedTrusteeNumber
  const central = getRuntimeConfig().apiBaseUrl || window.location.origin
  const mine = status.data?.trustees.find((t) => t.trustee_id === n)
  return (
    <div className="space-y-5">
      <PageHeader
        title={`Exam Trustee ${n ? `T${n}` : ''}`}
        subtitle="Review the release statement and sign it on your own device: in this browser with your keystore, or with the terminal signer."
        badge={<LiveBadge />}
      />
      {!examId ? (
        <NoExam />
      ) : (
        <>
          <QueryView query={status} title="approval status">
            {(s) => (
              <>
                {(section === 'overview' || section === 'authorize') && (
                  <GlassPanel>
                    <SectionTitle>Release statement</SectionTitle>
                    {s.statement ? (
                      <KV
                        rows={[
                          ['Examination', <Mono key="e">{s.statement.exam_id}</Mono>],
                          ['Release time T', <Mono key="t">{s.statement.release_at}</Mono>],
                          ['Assignments', s.statement.num_assignments],
                          ['Merkle root', <Mono key="m">{s.statement.merkle_root_sha256}</Mono>],
                          ['Authority-signed commitment', commitment.data ? <Tag ok key="c">available</Tag> : <Tag key="c">{commitment.error ? 'not yet frozen' : 'loading'}</Tag>],
                          ['Your decision', mine?.decision ? `${mine.decision} · signature ${mine.signature}` : 'not submitted'],
                        ]}
                      />
                    ) : (
                      <p className="text-sm text-[#A1A1AA]">{s.note ?? 'No statement yet: assignments are not frozen and distributed.'}</p>
                    )}
                  </GlassPanel>
                )}
                {section === 'authorize' && s.statement && (
                  <BrowserTrusteeSigner status={s} commitment={commitment.data} trusteeNumber={n} />
                )}
                {section === 'authorize' && s.statement && (
                  <GlassPanel>
                    <SectionTitle>Or sign with the terminal signer (fallback)</SectionTitle>
                    <p className="text-xs text-[#A1A1AA]">
                      The signer independently checks the authority-signed commitment (and the on-chain root when given an RPC URL),
                      shows you the statement, asks you to type the exam id, then submits a signature made with your local key.
                    </p>
                    <pre className="mt-3 overflow-x-auto rounded-[10px] border border-white/20 bg-[#080809] p-3 font-mono-tech text-[11px] text-[#E3E5E8]">
{`python -m trustee_signer approve --keystore ~/ghost-trustee/t${n ?? 'N'}.json \\
  --exam ${s.statement.exam_id} --central-url ${central} --ca ~/ghost-trustee/lan-ca.pem \\
  --username trustee.0${n ?? 'N'}`}
                    </pre>
                    <p className="mt-4 text-xs text-[#A1A1AA]">Air-gapped device? Sign with <Mono>sign-file</Mono> and upload the resulting approval file here (it contains no secret):</p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <input
                        type="file"
                        accept="application/json,.json"
                        className="text-xs"
                        onChange={async (e) => {
                          setFileErr(null)
                          const f = e.target.files?.[0]
                          if (!f) return
                          const t = await f.text()
                          try {
                            const j = JSON.parse(t) as Record<string, unknown>
                            if (j.exam_id !== s.statement!.exam_id) throw new Error('approval is for another examination')
                            if (n && j.trustee_id !== n) throw new Error(`approval is for trustee T${String(j.trustee_id)}, you are T${n}`)
                            if ('private' in j || 'ciphertext_b64' in j) throw new Error('this looks like a keystore, not an approval — never upload your keystore')
                            setFileText(t)
                          } catch (err) {
                            setFileText(null)
                            setFileErr(err instanceof Error ? err.message : 'invalid file')
                          }
                        }}
                      />
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={!fileText || busy !== null}
                        loading={busy === 'Submit signed approval'}
                        onClick={async () => {
                          const r = await run('Submit signed approval', () =>
                            centralFetch<{ quorum_reached: boolean; valid_approvals: number[] }>(`/api/v1/exams/${s.statement!.exam_id}/approvals`, {
                              method: 'POST', body: JSON.parse(fileText!) as unknown,
                            }), (x) => `verified · valid approvals ${x.valid_approvals.join(', ')} · quorum ${x.quorum_reached ? 'reached' : 'pending'}`)
                          if (r) setFileText(null)
                        }}
                      >
                        <FileUp className="h-3.5 w-3.5" /> Submit signed approval
                      </Button>
                    </div>
                    {fileErr && <p className="mt-2 text-xs text-white">Rejected locally: {fileErr}</p>}
                  </GlassPanel>
                )}
                {(section === 'status' || section === 'overview' || section === 'history') && <QuorumPanel status={s} />}
              </>
            )}
          </QueryView>
          {section === 'history' && (
            <GlassPanel>
              <SectionTitle><ShieldCheck className="mr-1 inline h-4 w-4" />History</SectionTitle>
              <p className="text-xs text-[#A1A1AA]">Approval history is the signed approvals above; every submission and rejection is in the central audit chain.</p>
            </GlassPanel>
          )}
        </>
      )}
    </div>
  )
}
