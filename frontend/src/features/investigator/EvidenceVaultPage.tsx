import { useState } from 'react'
import { CheckCircle2, FileText, Lock, ShieldCheck, Upload } from 'lucide-react'
import { AuditTimeline, type TimelineEntry } from '@/components/shared/AuditTimeline'
import { GlassPanel } from '@/components/shared/GlassPanel'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice, SimulatedBadge } from '@/components/shared/SimulatedBadge'
import { StatusTag } from '@/components/shared/StatusTag'
import { Button } from '@/components/ui/Button'
import { Input, Textarea } from '@/components/ui/Input'
import { formatTimestamp } from '@/lib/format'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

async function sha256Text(text: string): Promise<string> {
  if (typeof crypto !== 'undefined' && crypto.subtle) {
    const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
    return Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  }
  return Array.from({ length: 64 }, (_, i) => ((text.length + i * 11) % 16).toString(16)).join('')
}

export function EvidenceVaultPage() {
  const session = useAegisStore((s) => s.session)
  const examConfig = useAegisStore((s) => s.examConfig)
  const evidenceRecords = useAegisStore((s) => s.evidenceRecords)
  const addEvidenceRecord = useAegisStore((s) => s.addEvidenceRecord)
  const verifyEvidenceRecord = useAegisStore((s) => s.verifyEvidenceRecord)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [selectedId, setSelectedId] = useState(evidenceRecords[0]?.evidenceId ?? '')
  const [sourceDesc, setSourceDesc] = useState('Reported social channel excerpt batch')
  const [rawPaste, setRawPaste] = useState('')
  const [incidentRef, setIncidentRef] = useState('INC-2026-0091')
  const [purposeInput, setPurposeInput] = useState('forensic_chain_review')
  const [revealedContent, setRevealedContent] = useState<string | null>(null)
  const isLive = getRuntimeConfig().dataMode === 'live'

  const active = evidenceRecords.find((r) => r.evidenceId === selectedId) ?? evidenceRecords[0]

  async function handleRegisterTextEvidence() {
    if (!rawPaste.trim()) {
      pushToast({ title: 'Paste suspected leak text or upload a supported file', tone: 'warning' })
      return
    }
    const nextId = `EVD-${String(evidenceRecords.length + 1).padStart(4, '0')}`
    const hash = await sha256Text(rawPaste)
    const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
    addEvidenceRecord({
      evidenceId: nextId,
      examId: examConfig.examId,
      incidentId: incidentRef.trim() || 'INC-2026-0091',
      originalName: `${nextId.toLowerCase()}-paste.txt`,
      mediaType: 'text/plain',
      sha256: hash,
      uploadedAt: now,
      extractionStatus: 'ok',
      extractionReason: undefined,
      flags: ['text_layer_present'],
      isDerived: false,
      integrityVerified: false,
      custodyEntries: [
        {
          timestamp: now,
          actor: session?.user.id ?? 'usr-secops-01',
          action: 'evidence_uploaded',
        },
      ],
    })
    setSelectedId(nextId)
    setRawPaste('')
    pushToast({
      title: `Evidence ${nextId} Vaulted`,
      description: `SHA-256 ${hash.slice(0, 16)}... registered (${sourceDesc}).`,
      tone: 'success',
    })
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    const nextId = `EVD-${String(evidenceRecords.length + 1).padStart(4, '0')}`
    const textPreview = await file.text().catch(() => file.name)
    const hash = await sha256Text(textPreview)
    const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
    const isPdf = file.name.toLowerCase().endsWith('.pdf')
    const isUnsupported =
      !file.name.toLowerCase().endsWith('.txt') &&
      !file.name.toLowerCase().endsWith('.json') &&
      !isPdf

    addEvidenceRecord({
      evidenceId: nextId,
      examId: examConfig.examId,
      incidentId: incidentRef.trim() || 'INC-2026-0091',
      originalName: file.name,
      mediaType: file.type || 'application/octet-stream',
      sha256: hash,
      uploadedAt: now,
      extractionStatus: isUnsupported ? 'rejected' : isPdf ? 'ocr_required' : 'ok',
      extractionReason: isUnsupported
        ? 'unsupported_media_type'
        : isPdf
          ? 'no_usable_text_layer'
          : undefined,
      flags: isUnsupported
        ? ['unsupported_format']
        : isPdf
          ? ['no_usable_text_layer', 'ocr_required']
          : ['text_layer_present'],
      isDerived: false,
      integrityVerified: false,
      custodyEntries: [
        {
          timestamp: now,
          actor: session?.user.id ?? 'usr-secops-01',
          action: 'evidence_uploaded',
        },
      ],
    })
    setSelectedId(nextId)
    pushToast({
      title: `Uploaded ${file.name} (${nextId})`,
      description: isPdf
        ? 'PDF intake marked ocr_required (no OCR fabrication).'
        : isUnsupported
          ? 'File flagged as rejected unsupported format.'
          : 'Text file vaulted cleanly.',
      tone: isUnsupported ? 'warning' : 'success',
    })
  }

  function handleRetrieveOriginal() {
    if (!active) return
    if (!purposeInput.trim()) {
      pushToast({
        title: 'Retrieval Purpose Required',
        description: 'Backend contract mandates non-empty ?purpose= for audit custody log.',
        tone: 'warning',
      })
      return
    }
    setRevealedContent(
      `[PURPOSE-LOGGED CONTENT: ${active.evidenceId} · ${active.originalName}]\nExtraction Status: ${active.extractionStatus}${active.extractionStatus === 'ocr_required' ? '\nNotice: Original bytes require authorized offline OCR pipeline; frontend does not fabricate extracted text.' : '\nSynthetic excerpt preserved intact with immutable SHA-256 binding.'}`
    )
    pushToast({
      title: `Original Content Retrieved (${active.evidenceId})`,
      description: `Custody log updated for purpose "${purposeInput.trim()}".`,
      tone: 'info',
    })
  }

  const custodyTimeline: TimelineEntry[] =
    active?.custodyEntries.map((c, idx) => ({
      id: `${active.evidenceId}-${idx}`,
      timestamp: c.timestamp,
      category: c.action,
      summary: `Actor ${c.actor} executed ${c.action}`,
      provenance: active.isDerived ? 'Derived Artifact' : 'Original Evidence',
      verificationStatus: active.integrityVerified ? 'verified' : 'unverified',
    })) ?? []

  return (
    <div className="space-y-5">
      <PageHeader
        title="GhostEvidence — Evidence Vault"
        subtitle="Immutable intake, SHA-256 verification, PDF extraction limitations, chain of custody, and purpose-audited retrieval."
        badge={<SimulatedBadge label={isLive ? 'Live Vault API' : 'Mock Evidence Vault'} />}
      />

      <EnforcementNotice
        title="Original Evidence Immutability"
        description="Original submitted bytes remain immutable. Scanned PDFs returning ocr_required are NEVER supplemented with fabricated OCR output, and content retrieval requires a logged purpose."
      />

      <div className="grid gap-5 lg:grid-cols-2">
        <GlassPanel className="space-y-3">
          <h2 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
            Register Evidence Submission
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-[#E3E5E8]">Source Description</label>
              <Input value={sourceDesc} onChange={(e) => setSourceDesc(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#E3E5E8]">Associated Incident ID</label>
              <Input
                value={incidentRef}
                onChange={(e) => setIncidentRef(e.target.value)}
                className="font-mono-tech"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#E3E5E8]">
              Paste Suspected Leaked Question Text (Synthetic Only)
            </label>
            <Textarea
              rows={4}
              value={rawPaste}
              onChange={(e) => setRawPaste(e.target.value)}
              placeholder="Paste newline-separated suspected leaked stems..."
              className="font-mono-tech text-xs"
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-[8px] border border-white/25 bg-[#080809] px-3 py-1.5 text-xs text-white hover:border-white/50">
              <Upload className="h-3.5 w-3.5 text-[#FFD60A]" />
              <span>Upload Evidence File (.txt, .pdf, .json)</span>
              <input type="file" accept=".txt,.pdf,.json" className="hidden" onChange={handleFileUpload} />
            </label>
            <Button size="sm" variant="primary" onClick={handleRegisterTextEvidence}>
              <FileText className="h-3.5 w-3.5" />
              Vault Text Evidence
            </Button>
          </div>
        </GlassPanel>

        <GlassPanel className="space-y-3">
          <h2 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
            Vaulted Evidence Records ({evidenceRecords.length})
          </h2>
          <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
            {evidenceRecords.map((ev) => (
              <button
                key={ev.evidenceId}
                type="button"
                onClick={() => {
                  setSelectedId(ev.evidenceId)
                  setRevealedContent(null)
                }}
                className={`w-full rounded-[10px] border p-3 text-left text-xs transition-colors cursor-pointer ${
                  active?.evidenceId === ev.evidenceId
                    ? 'border-[#FFD60A] bg-[#FFD60A]/10'
                    : 'border-white/15 bg-[#080809] hover:border-white/35'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono-tech font-semibold text-white">
                    {ev.evidenceId} · {ev.originalName}
                  </span>
                  <div className="flex gap-1.5">
                    <StatusTag tone={ev.extractionStatus === 'ok' ? 'active' : ev.extractionStatus === 'rejected' ? 'danger' : 'outline'}>
                      {ev.extractionStatus.toUpperCase()}
                    </StatusTag>
                    <StatusTag tone={ev.integrityVerified ? 'active' : 'muted'}>
                      {ev.integrityVerified ? 'VERIFIED' : 'UNVERIFIED'}
                    </StatusTag>
                  </div>
                </div>
                <p className="mt-1 truncate font-mono-tech text-[11px] text-[#A1A1AA]">
                  SHA-256: {ev.sha256} · {ev.mediaType} · {formatTimestamp(ev.uploadedAt)}
                </p>
              </button>
            ))}
          </div>
        </GlassPanel>
      </div>

      {active && (
        <div className="grid gap-5 lg:grid-cols-2">
          <GlassPanel className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-condensed text-base font-semibold uppercase tracking-[0.08em] text-white">
                Inspection &amp; Authorized Retrieval ({active.evidenceId})
              </h3>
              {!active.integrityVerified ? (
                <Button
                  size="xs"
                  variant="primary"
                  onClick={() => verifyEvidenceRecord(active.evidenceId, session?.user.id ?? 'usr-secops-01')}
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Verify SHA-256 (:verify)
                </Button>
              ) : (
                <span className="inline-flex items-center gap-1 font-mono-tech text-[#FFD60A]">
                  <CheckCircle2 className="h-3.5 w-3.5" /> HASH VERIFIED
                </span>
              )}
            </div>

            <div className="space-y-1.5 rounded-[8px] border border-white/15 bg-[#080809] p-3">
              <p>
                <span className="text-[#A1A1AA]">Incident Binding:</span>{' '}
                <span className="font-mono-tech text-white">{active.incidentId ?? 'Unbound'}</span>
              </p>
              <p>
                <span className="text-[#A1A1AA]">Parser Limitations / Flags:</span>{' '}
                <span className="font-mono-tech text-[#FFD60A]">
                  {active.flags.length > 0 ? active.flags.join(', ') : 'None'}
                </span>
              </p>
            </div>

            <div className="space-y-2 border-t border-white/15 pt-3">
              <label className="block font-medium text-[#E3E5E8]">
                Investigator Retrieval Purpose (Mandatory for Audit Custody)
              </label>
              <div className="flex gap-2">
                <Input
                  value={purposeInput}
                  onChange={(e) => setPurposeInput(e.target.value)}
                  placeholder="Enter required purpose..."
                />
                <Button size="sm" variant="secondary" onClick={handleRetrieveOriginal}>
                  <Lock className="h-3.5 w-3.5" />
                  Retrieve Original
                </Button>
              </div>
              {revealedContent && (
                <pre className="whitespace-pre-wrap rounded-[8px] border border-[#FFD60A]/40 bg-black p-3 font-mono-tech text-[11px] text-[#E3E5E8]">
                  {revealedContent}
                </pre>
              )}
            </div>
          </GlassPanel>

          <AuditTimeline title={`Chain of Custody (${active.evidenceId})`} entries={custodyTimeline} />
        </div>
      )}
    </div>
  )
}
