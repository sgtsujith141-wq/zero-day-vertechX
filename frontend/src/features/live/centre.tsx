/**
 * Centre Superintendent live workspace. Operational actions run on THIS centre's examination server
 * (the centre's Ed25519 credential never leaves it); roster registration goes to the central API.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera, CloudOff, Download, KeyRound, PlugZap, RefreshCw, Send, Unlock, Upload, UserPlus } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { KV, LiveBadge, Mono, QueryView, SectionTitle, Tag, short, useAction } from '@/features/live/kit'
import { useLocalStatus, type LocalStatus } from '@/services/live/hooks'
import { centralFetch, describeError, isCentreLocalSession, localApiConfigured, localFetch } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'
import { decodeFile, decodeFrom, decoderName, tokenShape } from './qr'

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
  const canvas = useRef<HTMLCanvasElement>(null)
  const [active, setActive] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const camera = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia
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
        while (!stop && video.current && canvas.current) {
          const text = await decodeFrom(video.current, canvas.current)
          if (text) {
            onToken(text)
            setMsg('QR code read from camera. Check the token below, then release.')
            setActive(false)
            break
          }
          await new Promise((r) => setTimeout(r, 250))
        }
      } catch (e) {
        setMsg(e instanceof Error ? `Camera unavailable: ${e.message}` : 'Camera unavailable')
        setActive(false)
      }
    })()
    return () => {
      stop = true
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [active, onToken])
  return (
    <div className="space-y-2">
      <p className="text-xs text-[#A1A1AA]">Three ways in: scan the QR with this computer's camera, upload a photo or screenshot of it, or type the 132 characters. Decoder: {decoderName()}.</p>
      <div className="flex flex-wrap items-center gap-2">
        {camera && (
          <Button size="sm" variant="secondary" onClick={() => setActive((a) => !a)}>
            <Camera className="h-3.5 w-3.5" /> {active ? 'Stop camera' : 'Scan QR with camera'}
          </Button>
        )}
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-[10px] border border-white/30 px-3 py-1.5 text-xs">
          <Upload className="h-3.5 w-3.5" /> Upload photo of QR
          <input
            type="file"
            accept="image/*"
            className="hidden"
            data-testid="qr-upload"
            onChange={async (e) => {
              const f = e.target.files?.[0]
              e.target.value = ''
              if (!f || !canvas.current) return
              setMsg('Reading QR code…')
              try {
                const text = await decodeFile(f, canvas.current)
                if (text) {
                  onToken(text)
                  setMsg('QR code read from the image. Check the token below, then release.')
                } else setMsg('No QR code found in that image. Try a sharper, closer photo, or type the characters.')
              } catch {
                setMsg('That file could not be read as an image.')
              }
            }}
          />
        </label>
      </div>
      {active && <video ref={video} className="w-64 border border-white/20" muted playsInline />}
      <canvas ref={canvas} className="hidden" />
      {msg && <p className="text-xs text-white" data-testid="qr-message">{msg}</p>}
    </div>
  )
}

export function LiveCentreOffline() {
  const st = useLocalStatus()
  const { run, busy } = useAction()
  const [token, setToken] = useState('')
  const [tokenSource, setTokenSource] = useState<'manual' | 'qr'>('manual')
  const [tokenError, setTokenError] = useState<string | null>(null)
  const onQr = useCallback((t: string) => { setToken(t.replace(/\s/g, '')); setTokenSource('qr'); setTokenError(null) }, [])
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
                  <QrScanner onToken={onQr} />
                  <textarea
                    value={token}
                    onChange={(e) => { setToken(e.target.value.replace(/\s/g, '')); setTokenSource('manual'); setTokenError(null) }}
                    placeholder="132-character Base64 token (QR, SMS or read aloud)"
                    className="mt-2 h-20 w-full rounded-[10px] border border-white/30 bg-[#080809] p-2 font-mono-tech text-xs"
                  />
                  <p className="text-[11px] text-[#A1A1AA]" data-testid="token-length">{token.length} / 132 characters{tokenShape(token).message ? ` · ${tokenShape(token).message}` : ''}</p>
                  {tokenError && (
                    <p role="alert" data-testid="token-error" className="mt-1 rounded border border-[#FF8A80]/50 p-2 text-xs text-[#FF8A80]">
                      Token refused by this centre server: {tokenError}. A token is valid only for this centre and this paper, only after T with a trustee quorum, and any altered character is detected.
                    </p>
                  )}
                  <Button
                    variant="primary"
                    disabled={!tokenShape(token).ok || busy !== null || s.stage === 'awaiting_bundle' || s.paper_in_memory}
                    loading={busy === 'Offline release'}
                    onClick={async () => {
                      setTokenError(null)
                      const r = await run('Offline release', async () => {
                        try {
                          return await localFetch<Record<string, unknown>>('/local/v1/release', { method: 'POST', operator: true, body: { token_b64: token, channel: tokenSource } })
                        } catch (err) {
                          setTokenError(describeError(err))
                          throw err
                        }
                      }, (x) => `paper ${String(x.paper_id)} decrypted offline`)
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

type RosterList = {
  candidates: Array<{ candidate_id: string; hall_id: string | null; terminal_id: string | null; registration_status: string; updated_at: string }>
  counts: { total: number }
}

export function LiveCentreCandidates() {
  // D055: signed in on the centre server -> the centre server proxies to central with centre-signed requests.
  const viaCentre = isCentreLocalSession()
  const user = useAegisStore((s) => s.session?.user)
  const cid = user?.assignedCentreId ?? ''
  const exam = user?.assignedExamId ?? ''
  const { run, busy } = useAction()
  const roster = useQuery({
    queryKey: ['live', 'roster', exam, cid],
    queryFn: () =>
      viaCentre
        ? localFetch<RosterList>('/local/v1/roster')
        : centralFetch<RosterList>(`/api/v1/exams/${exam}/centres/${cid}/candidates`),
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
              const body = { candidate_id: candId, hall_id: hall || null }
              const r = await run('Register candidate', () =>
                viaCentre
                  ? localFetch<{ admit_card: { candidate_id: string; pin: string } }>('/local/v1/roster', { method: 'POST', body })
                  : centralFetch<{ admit_card: { candidate_id: string; pin: string } }>(`/api/v1/exams/${exam}/centres/${cid}/candidates`, { method: 'POST', body }),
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
      {local.data?.paper_in_memory && <DeliveryPanel />}
      {local.data?.paper_in_memory && <ManifestsPanel />}
    </div>
  )
}

/** Phase 2 item 1: the same paper, a per-candidate order. Question ids and permutations only, never text. */
function DeliveryPanel() {
  const d = useQuery({
    queryKey: ['live', 'delivery'],
    queryFn: () =>
      localFetch<{
        paper_id: string
        questions: number
        all_same_question_set: boolean
        note: string
        candidates: Array<{ candidate_id: string; question_order: string[]; option_order: Record<string, string>; same_question_set: boolean }>
      }>('/local/v1/delivery'),
    refetchInterval: 10_000,
    retry: false,
  })
  return (
    <QueryView query={d} title="paper delivery">
      {(v) => (
        <GlassPanel>
          <SectionTitle>How the paper reaches each candidate (ids and order only)</SectionTitle>
          <p className="text-xs text-[#A1A1AA]">{v.note}</p>
          <div className="mt-2 flex flex-wrap gap-2 text-xs" data-testid="delivery-summary">
            <Tag ok>paper {v.paper_id}</Tag>
            <Tag ok={v.all_same_question_set}>{v.all_same_question_set ? `every candidate has the same ${v.questions} question ids` : 'question sets DIFFER'}</Tag>
            <Tag>{v.candidates.length} candidate session(s)</Tag>
          </div>
          <DataTable
            data={v.candidates}
            emptyMessage="No candidate has signed in yet."
            columns={[
              { accessorKey: 'candidate_id', header: 'Candidate', cell: (c) => <Mono>{String(c.getValue())}</Mono> },
              {
                id: 'order',
                header: 'First 6 questions in this candidate\'s order (option order, original labels)',
                cell: (c) => (
                  <Mono>
                    {c.row.original.question_order.slice(0, 6).map((q) => `${q}[${c.row.original.option_order[q] ?? ''}]`).join(' · ')} …
                  </Mono>
                ),
              },
              { accessorKey: 'same_question_set', header: 'Same ids', cell: (c) => <Tag ok={Boolean(c.getValue())}>{c.getValue() ? 'yes' : 'NO'}</Tag> },
            ]}
          />
        </GlassPanel>
      )}
    </QueryView>
  )
}

/** Centre-signed submission manifests (no answers key, no paper text), each re-verified by the centre server. */
function ManifestsPanel() {
  const m = useQuery({
    queryKey: ['live', 'manifests'],
    queryFn: () =>
      localFetch<{
        centre_key_id: string
        manifests: Array<{ manifest: { candidate_id: string; answered: number; finalized_reason: string; submitted_at: string }; manifest_sha256: string; sync_status: string; signature_verified: boolean }>
      }>('/local/v1/manifests'),
    refetchInterval: 10_000,
    retry: false,
  })
  return (
    <QueryView query={m} title="submission manifests">
      {(v) => {
        const bad = v.manifests.filter((x) => !x.signature_verified).length
        return (
          <GlassPanel>
            <SectionTitle>Signed submission manifests (centre key {v.centre_key_id})</SectionTitle>
            <div className="flex flex-wrap gap-2 text-xs" data-testid="manifests-summary">
              <Tag ok={bad === 0}>{bad === 0 ? `${v.manifests.length} manifest(s), all signatures verified` : `${bad} manifest signature(s) FAILED`}</Tag>
            </div>
            <DataTable
              data={v.manifests}
              emptyMessage="No submissions yet."
              columns={[
                { id: 'c', header: 'Candidate', cell: (c) => <Mono>{c.row.original.manifest.candidate_id}</Mono> },
                { id: 'a', header: 'Answered', cell: (c) => String(c.row.original.manifest.answered) },
                { id: 'r', header: 'Closed by', cell: (c) => c.row.original.manifest.finalized_reason },
                { accessorKey: 'manifest_sha256', header: 'Manifest SHA-256', cell: (c) => <Mono>{short(String(c.getValue()))}</Mono> },
                { accessorKey: 'signature_verified', header: 'Signature', cell: (c) => <Tag ok={Boolean(c.getValue())}>{c.getValue() ? 'verified' : 'INVALID'}</Tag> },
                { accessorKey: 'sync_status', header: 'Sync' },
              ]}
            />
          </GlassPanel>
        )
      }}
    </QueryView>
  )
}
