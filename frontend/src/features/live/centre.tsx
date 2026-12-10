/**
 * Centre Superintendent live workspace. Operational actions run on THIS centre's examination server
 * (the centre's Ed25519 credential never leaves it); roster registration goes to the central API.
 */
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera, CloudOff, Download, KeyRound, PlugZap, RefreshCw, Send, Unlock, UserPlus } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { KV, LiveBadge, Mono, QueryView, SectionTitle, Tag, short, useAction } from '@/features/live/kit'
import { useLocalStatus, type LocalStatus } from '@/services/live/hooks'
import { centralFetch, describeError, localApiConfigured, localFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'

function NotOnCentreHost() {
  return (
    <GlassPanel>
      <SectionTitle>Centre server not on this host</SectionTitle>
      <p className="text-sm text-[#E3E5E8]">
        Centre operations (selection signing, package staging, release, synchronization) run on the centre laptop.
        Open this workspace from the centre laptop's own address.
      </p>
    </GlassPanel>
  )
}

/** Centre-local superintendent session (D051): username + password checked by THIS centre server, so it keeps
 * working while the central link is down. The session secret lives only in an HttpOnly cookie. */
export function useOperatorSession() {
  return useQuery({
    queryKey: ['live', 'operator-session'],
    queryFn: () => localFetch<{ username: string; centre_id: string; exam_id: string }>('/local/v1/operator/session'),
    enabled: localApiConfigured(),
    retry: false,
    refetchInterval: 60_000,
  })
}

export function OperatorTokenGate({ children }: { children: React.ReactNode }) {
  const op = useOperatorSession()
  const qc = useQueryClient()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (!localApiConfigured()) return <NotOnCentreHost />
  if (op.isSuccess) {
    return (
      <>
        <div className="flex items-center gap-2 text-xs text-[#A1A1AA]">
          <KeyRound className="h-3.5 w-3.5" /> Centre session: <Mono>{op.data.username}</Mono> (local to this centre server)
          <Button
            size="xs"
            variant="ghost"
            onClick={async () => {
              await localFetch('/local/v1/operator/logout', { method: 'POST' }).catch(() => undefined)
              await qc.invalidateQueries({ queryKey: ['live'] })
            }}
          >
            Lock
          </Button>
        </div>
        {children}
      </>
    )
  }
  return (
    <GlassPanel>
      <SectionTitle>Centre superintendent sign-in</SectionTitle>
      <p className="text-xs text-[#A1A1AA]">
        Local centre account (created on this laptop with <Mono>python -m offline_client operator-add</Mono>). Works without the central link.
      </p>
      <form
        className="mt-3 flex flex-wrap gap-2"
        onSubmit={async (e) => {
          e.preventDefault()
          setBusy(true)
          setError(null)
          try {
            await localFetch('/local/v1/operator/login', { method: 'POST', body: { username, password } })
            setPassword('')
            await qc.invalidateQueries({ queryKey: ['live'] })
          } catch (err) {
            setError(describeError(err))
          } finally {
            setBusy(false)
          }
        }}
      >
        <Input value={username} onChange={(e) => setUsername(e.target.value.trim())} placeholder="username" autoComplete="username" />
        <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="password" autoComplete="current-password" />
        <Button variant="primary" type="submit" disabled={!username || !password || busy}>Sign in</Button>
      </form>
      {error && <p className="mt-2 text-xs text-[#F87171]">{error}</p>}
    </GlassPanel>
  )
}

function StatusPanel({ s }: { s: LocalStatus }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <MetricTile label="Stage" value={s.stage.replace('_', ' ').toUpperCase()} tone={s.stage === 'released' ? 'success' : 'default'} />
      <MetricTile label="Central link" value={s.connectivity.toUpperCase()} tone={s.connectivity === 'online' ? 'success' : 'warning'} />
      <MetricTile label="Candidates" value={s.candidates_registered} meta={`${s.sessions} sessions · ${s.submitted} submitted`} />
      <MetricTile label="Unsynced audit events" value={s.unsynced_audit_events} tone={s.unsynced_audit_events ? 'warning' : 'success'} />
    </div>
  )
}

export function LiveCentreHome() {
  const st = useLocalStatus()
  const user = useAegisStore((s) => s.session?.user)
  return (
    <div className="space-y-5">
      <PageHeader title={`Centre ${user?.assignedCentreId ?? ''}`} subtitle="Local examination server status (polled every 3 s)" badge={<LiveBadge />} />
      {!localApiConfigured() ? (
        <NotOnCentreHost />
      ) : (
        <QueryView query={st} title="centre server status">
          {(s) => (
            <>
              <StatusPanel s={s} />
              <GlassPanel>
                <KV
                  rows={[
                    ['Exam', <Mono key="e">{s.exam_id}</Mono>],
                    ['Bundle verified', s.bundle_verified ? 'yes (signatures, Merkle proof, signed roster)' : 'not staged yet'],
                    ['Authority key pinned at provisioning', s.authority_key_pinned ? 'yes' : 'NO'],
                    ['Release time T', <Mono key="t">{s.release_at ?? '—'}</Mono>],
                    ['Merkle root', <Mono key="m">{short(s.merkle_root, 32)}</Mono>],
                    ['Paper decrypted in memory', s.paper_in_memory ? 'yes' : 'no'],
                    ['Previous release', s.previously_released ? `${s.previously_released.channel} at ${s.previously_released.at}` : 'none'],
                  ]}
                />
              </GlassPanel>
            </>
          )}
        </QueryView>
      )}
    </div>
  )
}

export function LiveCentreSelection() {
  const { run, busy } = useAction()
  const signedIn = useOperatorSession().isSuccess
  const view = useQuery({
    queryKey: ['live', 'local-selection', signedIn],
    queryFn: () =>
      localFetch<{ options: string[]; label_commitment: string; allocation_commitment: string; selected: { label: string; method: string } | null }>(
        '/local/v1/selection',
        { operator: true }
      ),
    enabled: signedIn && localApiConfigured(),
    retry: false,
  })
  const [choice, setChoice] = useState<string | null>(null)
  return (
    <div className="space-y-5">
      <PageHeader title="Blind Paper Selection" subtitle="Choose A, B or C. The choice is signed with this centre's key on the centre server." badge={<LiveBadge />} />
      <OperatorTokenGate>
        <QueryView query={view} title="selection options">
          {(v) => (
            <GlassPanel>
              <SectionTitle>Options (paper identities stay hidden at central)</SectionTitle>
              {v.selected ? (
                <p className="text-sm">Selection confirmed: <Tag ok>{v.selected.label}</Tag> ({v.selected.method}). It cannot be changed.</p>
              ) : (
                <>
                  <div className="flex gap-3">
                    {v.options.map((o) => (
                      <Button key={o} variant={choice === o ? 'primary' : 'secondary'} size="lg" onClick={() => setChoice(o)}>
                        Paper {o}
                      </Button>
                    ))}
                  </div>
                  <Button
                    className="mt-4"
                    variant="primary"
                    disabled={!choice || busy !== null}
                    loading={busy === 'Sign & submit selection'}
                    onClick={() => run('Sign & submit selection', () => localFetch<Record<string, unknown>>('/local/v1/selection', { method: 'POST', operator: true, body: { label: choice } }), (r) => `${String(r.label)}: ${String(r.status)}`)}
                  >
                    <Send className="h-3.5 w-3.5" /> Sign & submit selection {choice ?? ''}
                  </Button>
                </>
              )}
              <div className="mt-4"><KV rows={[['Label commitment', <Mono key="l">{short(v.label_commitment, 40)}</Mono>], ['Allocation commitment', <Mono key="a">{short(v.allocation_commitment, 40)}</Mono>]]} /></div>
            </GlassPanel>
          )}
        </QueryView>
      </OperatorTokenGate>
    </div>
  )
}

export function LiveCentrePackages() {
  const st = useLocalStatus()
  const { run, busy } = useAction()
  const [file, setFile] = useState<unknown>(null)
  const [result, setResult] = useState<Record<string, unknown> | null>(null)
  return (
    <div className="space-y-5">
      <PageHeader title="Encrypted Package" subtitle="Stage and verify this centre's sealed bundle before release time" badge={<LiveBadge />} />
      <OperatorTokenGate>
        <QueryView query={st} title="centre server status">
          {(s) => (
            <>
              <StatusPanel s={s} />
              <GlassPanel>
                <SectionTitle>Stage the bundle</SectionTitle>
                <p className="text-xs text-[#A1A1AA]">
                  Fetch over the LAN with a centre-signed request, or import the bundle file from removable media. Either way the server
                  verifies every signature, the Merkle proof and the signed roster against the authority key pinned at provisioning.
                  The paper stays encrypted until release.
                </p>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Button
                    variant="primary"
                    disabled={busy !== null || s.stage !== 'awaiting_bundle'}
                    loading={busy === 'Fetch bundle'}
                    onClick={async () => setResult((await run('Fetch bundle', () => localFetch<Record<string, unknown>>('/local/v1/bundle:fetch', { method: 'POST', operator: true, timeoutMs: 60_000 }), (r) => `staged ${String(r.package_id)}`)) ?? null)}
                  >
                    <Download className="h-3.5 w-3.5" /> Fetch from central
                  </Button>
                  <input
                    type="file"
                    accept=".json,application/json"
                    className="text-xs"
                    onChange={async (e) => {
                      const f = e.target.files?.[0]
                      if (f) setFile(JSON.parse(await f.text()) as unknown)
                    }}
                  />
                  <Button
                    variant="secondary"
                    disabled={!file || busy !== null || s.stage !== 'awaiting_bundle'}
                    loading={busy === 'Import bundle'}
                    onClick={async () => setResult((await run('Import bundle', () => localFetch<Record<string, unknown>>('/local/v1/bundle:import', { method: 'POST', operator: true, body: { bundle: file } }), (r) => `staged ${String(r.package_id)}`)) ?? null)}
                  >
                    Import file
                  </Button>
                </div>
                {s.stage !== 'awaiting_bundle' && <p className="mt-3 text-sm"><Tag ok>bundle staged and verified</Tag></p>}
                {result && (
                  <div className="mt-3">
                    <KV rows={[['Package', <Mono key="p">{String(result.package_id)}</Mono>], ['Candidates in signed roster', String(result.candidates)], ['Checks', ((result.checks as string[]) ?? []).join(' · ')]]} />
                  </div>
                )}
              </GlassPanel>
            </>
          )}
        </QueryView>
      </OperatorTokenGate>
    </div>
  )
}

function QrScanner({ onToken }: { onToken: (t: string) => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const [active, setActive] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const supported = typeof window !== 'undefined' && 'BarcodeDetector' in window
  useEffect(() => {
    if (!active) return
    let stream: MediaStream | null = null
    let stop = false
    ;(async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
        if (video.current) {
          video.current.srcObject = stream
          await video.current.play()
        }
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const Detector = (window as any).BarcodeDetector
        const det = new Detector({ formats: ['qr_code'] })
        while (!stop && video.current) {
          const codes = (await det.detect(video.current)) as Array<{ rawValue: string }>
          if (codes.length) {
            onToken(codes[0]!.rawValue.trim())
            setActive(false)
            break
          }
          await new Promise((r) => setTimeout(r, 250))
        }
      } catch (e) {
        setMsg(e instanceof Error ? e.message : 'camera unavailable')
        setActive(false)
      }
    })()
    return () => {
      stop = true
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [active, onToken])
  if (!supported) return <p className="text-xs text-[#A1A1AA]">QR scanning is not supported by this browser; type the token instead.</p>
  return (
    <div className="space-y-2">
      <Button size="sm" variant="secondary" onClick={() => setActive((a) => !a)}>
        <Camera className="h-3.5 w-3.5" /> {active ? 'Stop camera' : 'Scan QR code'}
      </Button>
      {active && <video ref={video} className="w-64 border border-white/20" muted playsInline />}
      {msg && <p className="text-xs text-white">{msg}</p>}
    </div>
  )
}

export function LiveCentreOffline() {
  const st = useLocalStatus()
  const { run, busy } = useAction()
  const [token, setToken] = useState('')
  const signedIn = useOperatorSession().isSuccess
  const auditQ = useQuery({
    queryKey: ['live', 'local-audit', signedIn],
    queryFn: () => localFetch<{ events: Array<{ sequence: number; timestamp: string; action: string; event_sha256: string }> }>('/local/v1/audit', { operator: true }),
    enabled: signedIn && localApiConfigured(),
    refetchInterval: 5000,
  })
  return (
    <div className="space-y-5">
      <PageHeader title="Release & Offline Operation" subtitle="Online release, offline token release, connectivity and synchronization" badge={<LiveBadge />} />
      <OperatorTokenGate>
        <QueryView query={st} title="centre server status">
          {(s) => (
            <>
              <StatusPanel s={s} />
              <div className="grid gap-5 lg:grid-cols-2">
                <GlassPanel>
                  <SectionTitle>Online release</SectionTitle>
                  <p className="text-xs text-[#A1A1AA]">The centre server sends a centre-signed request; central checks quorum and the time service before issuing the token.</p>
                  <Button
                    className="mt-3"
                    variant="primary"
                    disabled={busy !== null || s.stage === 'awaiting_bundle' || s.paper_in_memory}
                    loading={busy === 'Online release'}
                    onClick={() => run('Online release', () => localFetch<Record<string, unknown>>('/local/v1/release/online', { method: 'POST', operator: true, timeoutMs: 30_000 }), (r) => `paper ${String(r.paper_id)} decrypted (${String(r.questions)} questions)`)}
                  >
                    <Unlock className="h-3.5 w-3.5" /> Request online release
                  </Button>
                </GlassPanel>
                <GlassPanel>
                  <SectionTitle>Offline token release</SectionTitle>
                  <QrScanner onToken={setToken} />
                  <textarea
                    value={token}
                    onChange={(e) => setToken(e.target.value.replace(/\s/g, ''))}
                    placeholder="132-character Base64 token (QR, SMS or read aloud)"
                    className="mt-2 h-20 w-full rounded-[10px] border border-white/30 bg-[#080809] p-2 font-mono-tech text-xs"
                  />
                  <Button
                    variant="primary"
                    disabled={!token || busy !== null || s.stage === 'awaiting_bundle' || s.paper_in_memory}
                    loading={busy === 'Offline release'}
                    onClick={async () => {
                      const r = await run('Offline release', () => localFetch<Record<string, unknown>>('/local/v1/release', { method: 'POST', operator: true, body: { token_b64: token, channel: 'manual' } }), (x) => `paper ${String(x.paper_id)} decrypted offline`)
                      if (r) setToken('')
                    }}
                  >
                    <Unlock className="h-3.5 w-3.5" /> Release with token
                  </Button>
                </GlassPanel>
              </div>
              <GlassPanel>
                <SectionTitle>Connectivity & synchronization</SectionTitle>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" disabled={busy !== null} onClick={() => run('Go offline', () => localFetch('/local/v1/connectivity', { method: 'POST', operator: true, body: { online: false } }), () => 'central link disabled')}>
                    <CloudOff className="h-3.5 w-3.5" /> Operate offline
                  </Button>
                  <Button size="sm" variant="secondary" disabled={busy !== null} onClick={() => run('Reconnect', () => localFetch<{ online: boolean }>('/local/v1/connectivity', { method: 'POST', operator: true, body: { online: true } }), (r) => (r.online ? 'central link enabled' : 'no central URL configured'))}>
                    <PlugZap className="h-3.5 w-3.5" /> Reconnect
                  </Button>
                  <Button size="sm" variant="primary" disabled={busy !== null} loading={busy === 'Synchronize'} onClick={() => run('Synchronize', () => localFetch<{ synced: number; status: string }>('/local/v1/sync', { method: 'POST', operator: true, timeoutMs: 30_000 }), (r) => `${r.status} · ${r.synced} event(s)`)}>
                    <RefreshCw className="h-3.5 w-3.5" /> Synchronize audit now
                  </Button>
                </div>
                <p className="mt-2 text-xs text-[#A1A1AA]">The server also synchronizes automatically while the central link is up. Physically unplugging the network marks the link offline on the next attempt.</p>
              </GlassPanel>
              <QueryView query={auditQ} title="local audit">
                {(a) => (
                  <DataTable
                    data={[...a.events].reverse()}
                    columns={[
                      { accessorKey: 'sequence', header: '#' },
                      { accessorKey: 'timestamp', header: 'Time', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                      { accessorKey: 'action', header: 'Action' },
                      { accessorKey: 'event_sha256', header: 'Hash', cell: (c) => <Mono>{short(String(c.getValue()), 14)}</Mono> },
                    ]}
                  />
                )}
              </QueryView>
            </>
          )}
        </QueryView>
      </OperatorTokenGate>
    </div>
  )
}

export function LiveCentreCandidates() {
  const user = useAegisStore((s) => s.session?.user)
  const cid = user?.assignedCentreId ?? ''
  const exam = user?.assignedExamId ?? ''
  const { run, busy } = useAction()
  const roster = useQuery({
    queryKey: ['live', 'roster', exam, cid],
    queryFn: () =>
      centralFetch<{ candidates: Array<{ candidate_id: string; hall_id: string | null; terminal_id: string | null; registration_status: string; updated_at: string }>; counts: { total: number } }>(
        `/api/v1/exams/${exam}/centres/${cid}/candidates`
      ),
    enabled: Boolean(exam && cid),
    refetchInterval: 8000,
  })
  const local = useLocalStatus()
  const [candId, setCandId] = useState('')
  const [hall, setHall] = useState('HALL-A')
  const [card, setCard] = useState<{ candidate_id: string; pin: string } | null>(null)
  return (
    <div className="space-y-5">
      <PageHeader title="Candidate Roster" subtitle={`Centre ${cid}: registration at central, sessions on the centre server`} badge={<LiveBadge />} />
      <GlassPanel>
        <SectionTitle>Register candidate (before distribution)</SectionTitle>
        <div className="flex flex-wrap gap-2">
          <Input value={candId} onChange={(e) => setCandId(e.target.value.toUpperCase())} placeholder="CAND-0001 (synthetic id)" className="max-w-[220px] font-mono-tech" />
          <Input value={hall} onChange={(e) => setHall(e.target.value.toUpperCase())} placeholder="HALL-A" className="max-w-[140px] font-mono-tech" />
          <Button
            variant="primary"
            disabled={!candId || busy !== null}
            loading={busy === 'Register candidate'}
            onClick={async () => {
              const r = await run('Register candidate', () =>
                centralFetch<{ admit_card: { candidate_id: string; pin: string } }>(`/api/v1/exams/${exam}/centres/${cid}/candidates`, { method: 'POST', body: { candidate_id: candId, hall_id: hall || null } }),
                (x) => `${x.admit_card.candidate_id} registered`)
              if (r) {
                setCard(r.admit_card)
                setCandId('')
              }
            }}
          >
            <UserPlus className="h-3.5 w-3.5" /> Register
          </Button>
        </div>
        {card && (
          <div className="mt-3 border border-[#FFD60A] p-3">
            <p className="text-xs text-[#A1A1AA]">Admit card — shown ONCE. Hand it to the candidate; only scrypt(PIN) is stored.</p>
            <p className="mt-1 font-mono-tech text-lg">{card.candidate_id} · PIN {card.pin}</p>
            <Button size="xs" variant="ghost" onClick={() => setCard(null)}>Clear from screen</Button>
          </div>
        )}
      </GlassPanel>
      <QueryView query={roster} title="central roster">
        {(r) => (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <MetricTile label="Registered (central)" value={r.counts.total} />
              <MetricTile label="In signed bundle (centre server)" value={local.data?.candidates_registered ?? '—'} meta={local.data ? local.data.stage : 'centre server not on this host'} />
              <MetricTile label="Local sessions" value={local.data?.sessions ?? '—'} />
              <MetricTile label="Submitted" value={local.data?.submitted ?? '—'} />
            </div>
            <DataTable
              data={r.candidates}
              columns={[
                { accessorKey: 'candidate_id', header: 'Candidate', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
                { accessorKey: 'hall_id', header: 'Hall' },
                { accessorKey: 'registration_status', header: 'Status', cell: (c) => <Tag ok>{String(c.getValue())}</Tag> },
                { accessorKey: 'updated_at', header: 'Registered', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
              ]}
            />
          </>
        )}
      </QueryView>
    </div>
  )
}
