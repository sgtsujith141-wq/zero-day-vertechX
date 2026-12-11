/** D062: sign a trustee approval INSIDE this browser (phone or tablet). The keystore file, its passphrase and the
 * decrypted key stay in this component's memory only; only the signed approval (no secret) is sent to central. */
import { useEffect, useRef, useState } from 'react'
import { KeyRound, ShieldCheck } from 'lucide-react'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Mono, SectionTitle, Tag, useAction } from '@/features/live/kit'
import type { ApprovalStatusResponse } from '@/services/live/hooks'
import { centralFetch } from '@/services/live/liveApi'
import {
  type Keystore, SignerError, checkStatement, decryptKeystore, parseKeystore, signApproval, signerCapabilities,
} from '@/services/live/trusteeSign'

export function BrowserTrusteeSigner({ status, commitment, trusteeNumber }: {
  status: ApprovalStatusResponse
  commitment: Record<string, unknown> | undefined
  trusteeNumber: number | undefined
}) {
  const st = status.statement!
  const caps = signerCapabilities()
  const [ks, setKs] = useState<Keystore | null>(null)
  const [checks, setChecks] = useState<string[]>([])
  const [err, setErr] = useState<string | null>(null)
  const [pass, setPass] = useState('')
  const [typed, setTyped] = useState('')
  const [progress, setProgress] = useState<number | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const { run, busy } = useAction()
  const enrolled = status.trustees.find((t) => t.trustee_id === trusteeNumber)?.key_id ?? null

  const clear = () => {
    setKs(null); setPass(''); setTyped(''); setChecks([]); setProgress(null)
    if (fileRef.current) fileRef.current.value = ''
  }
  useEffect(() => clear, []) // best-effort wipe of state on unmount (logout / navigation)

  const load = async (f: File) => {
    setErr(null); setDone(null); clear()
    try {
      const k = parseKeystore(await f.text())
      if (trusteeNumber && k.trustee_id !== trusteeNumber)
        throw new SignerError(`this keystore belongs to trustee T${k.trustee_id}; you are signed in as T${trusteeNumber}`)
      if (enrolled && enrolled !== k.key_id)
        throw new SignerError(`keystore key ${k.key_id} is not the key enrolled for T${k.trustee_id} (${enrolled})`)
      if (!commitment) throw new SignerError('the authority-signed commitment is not available yet')
      setChecks([`keystore belongs to T${k.trustee_id} · key ${k.key_id}${enrolled ? ' · matches the enrolled key' : ''}`,
        ...checkStatement(k, st, commitment)])
      setKs(k)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'invalid keystore')
    }
  }

  const sign = async () => {
    if (!ks) return
    setErr(null)
    let approval
    try {
      setProgress(0)
      const priv = await decryptKeystore(ks, pass, (p) => setProgress(Math.round(p * 100)))
      approval = signApproval(ks, priv, st, 'approve') // wipes priv
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'signing failed')
      setProgress(null)
      return
    } finally {
      setPass('')
    }
    const r = await run('Submit browser-signed approval', () =>
      centralFetch<{ quorum_reached: boolean; valid_approvals: number[] }>(`/api/v1/exams/${st.exam_id}/approvals`, { method: 'POST', body: approval }),
    (x) => `verified by central · valid approvals ${x.valid_approvals.join(', ')} · quorum ${x.quorum_reached ? 'reached' : 'pending'}`)
    if (r) setDone(`Central verified your signature. Valid approvals: ${r.valid_approvals.join(', ')} · quorum ${r.quorum_reached ? 'REACHED' : `pending (${r.valid_approvals.length}/${status.required})`}`)
    clear()
  }

  return (
    <GlassPanel>
      <SectionTitle>Sign in this browser (phone or tablet)</SectionTitle>
      <p className="text-xs text-[#A1A1AA]">
        Import YOUR encrypted trustee keystore. It is decrypted and used only inside this browser; the keystore, your passphrase
        and the key are never sent anywhere and never stored. Only the signed approval goes to central, which verifies it
        against your enrolled public key.
      </p>
      {!caps.ok && <p className="mt-2 text-xs text-white" data-testid="signer-capability">Cannot sign here: {caps.problems.join('; ')}</p>}
      <div className="mt-3 space-y-3">
        <label className="block text-xs text-[#A1A1AA]">
          1. Keystore file (T{trusteeNumber ?? 'N'}.keystore.json)
          <input ref={fileRef} type="file" accept=".json,application/json" className="mt-1 block text-xs" aria-label="Trustee keystore file"
            disabled={!caps.ok} onChange={(e) => { const f = e.target.files?.[0]; if (f) void load(f) }} />
        </label>
        {ks && (
          <>
            <div className="space-y-1" data-testid="signer-checks">
              {checks.map((c) => <p key={c} className="text-xs text-[#E3E5E8]"><ShieldCheck className="mr-1 inline h-3.5 w-3.5" />{c}</p>)}
            </div>
            <div className="rounded-[10px] border border-white/20 p-3 text-xs">
              <p>Examination <Mono>{st.exam_id}</Mono> · release T <Mono>{st.release_at}</Mono> · {st.num_assignments} assignments</p>
              <p className="mt-1 break-all">Merkle root <Mono>{st.merkle_root_sha256}</Mono></p>
            </div>
            <Input type="password" autoComplete="off" placeholder="2. Keystore passphrase" value={pass} onChange={(e) => setPass(e.target.value)} aria-label="Keystore passphrase" />
            <Input autoComplete="off" placeholder={`3. Type ${st.exam_id} to approve this release`} value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Confirm exam id" />
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="primary" disabled={typed !== st.exam_id || pass.length < 12 || busy !== null || progress !== null}
                loading={progress !== null || busy !== null} onClick={() => void sign()}>
                <KeyRound className="h-3.5 w-3.5" /> Sign approval in this browser
              </Button>
              <Button size="sm" variant="secondary" onClick={() => { clear(); setErr(null) }}>Forget keystore</Button>
              {progress !== null && <span className="text-xs text-[#A1A1AA]">deriving key… {progress}%</span>}
            </div>
          </>
        )}
        {err && <p className="text-xs text-white" data-testid="signer-error">Refused: {err}</p>}
        {done && <p data-testid="signer-done"><Tag ok>{done}</Tag></p>}
      </div>
      <p className="mt-3 text-[11px] text-[#71717A]">
        Disclosure: these keystores were generated before the presentation and transferred to each device; importing one does
        not prove the main computer never held the key. Keys generated on each device, and independent decryption-share custody, remain planned.
      </p>
    </GlassPanel>
  )
}
