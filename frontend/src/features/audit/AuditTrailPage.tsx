import { useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Download } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Drawer } from '@/components/ui/Drawer'
import { Select } from '@/components/ui/Input'
import { downloadJson, formatTimestamp } from '@/lib/format'
import { useAegisStore } from '@/stores/aegisStore'
import type { AuditEventView } from '@/types/generated/contracts'
import { toBackendAuditEvent } from '@/types/mappers/contractMappers'

export function AuditTrailPage() {
  const auditEvents = useAegisStore((s) => s.auditEvents)
  const [outcomeFilter, setOutcomeFilter] = useState('all')
  const [selected, setSelected] = useState<AuditEventView | null>(null)

  const filtered = useMemo(() => {
    if (outcomeFilter === 'all') return auditEvents
    return auditEvents.filter((e) => e.outcome === outcomeFilter)
  }, [auditEvents, outcomeFilter])

  const columns = useMemo<ColumnDef<AuditEventView, unknown>[]>(
    () => [
      { accessorKey: 'eventId', header: 'Event ID', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
      { accessorKey: 'timestamp', header: 'Timestamp', cell: (c) => <span className="font-mono-tech text-[11px]">{formatTimestamp(String(c.getValue()))}</span> },
      { accessorKey: 'actorRole', header: 'Role', cell: (c) => <Badge tone="intel" mono>{String(c.getValue())}</Badge> },
      { accessorKey: 'action', header: 'Action', cell: (c) => <span className="font-mono-tech">{String(c.getValue())}</span> },
      {
        accessorKey: 'outcome',
        header: 'Outcome',
        cell: (c) => {
          const v = String(c.getValue())
          return <Badge tone={v === 'success' ? 'success' : v === 'denied' ? 'critical' : 'warning'}>{v}</Badge>
        },
      },
      { accessorKey: 'detail', header: 'Detail', cell: (c) => <span className="line-clamp-1 max-w-md">{String(c.getValue())}</span> },
    ],
    []
  )

  return (
    <div className="space-y-5">
      <PageHeader
        title="Security Audit Trail"
        subtitle="Chronological in-memory event log across authentication, release, exam, and forensic workflows."
        actions={
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              downloadJson(
                'aegis-audit-export.v1.json',
                filtered.map((ev) => toBackendAuditEvent(ev))
              )
            }
          >
            <Download className="h-3.5 w-3.5" />
            Export AuditEvent[] (v1.0.0)
          </Button>
        }
      />

      <EnforcementNotice
        title="Illustrative Hash Chain"
        description="Audit hashes shown in development mode are illustrative mock identifiers (unverified_mock) and are not tamper-proof until persisted by the Member 1 backend."
      />

      <div className="grid grid-cols-2 gap-2 rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-3 text-xs sm:grid-cols-5">
        <div className="space-y-1">
          <span className="text-[11px] text-[var(--aegis-text-muted)]">Audit Chain</span>
          <div><Badge tone="warning" mono>unverified_mock</Badge></div>
        </div>
        <div className="space-y-1">
          <span className="text-[11px] text-[var(--aegis-text-muted)]">Signature</span>
          <div><Badge tone="neutral" mono>unverified</Badge></div>
        </div>
        <div className="space-y-1">
          <span className="text-[11px] text-[var(--aegis-text-muted)]">Checkpoint</span>
          <div><Badge tone="warning" mono>checkpoint_unavailable</Badge></div>
        </div>
        <div className="space-y-1">
          <span className="text-[11px] text-[var(--aegis-text-muted)]">Blockchain Anchor</span>
          <div><Badge tone="neutral" mono>not_configured</Badge></div>
        </div>
        <div className="space-y-1">
          <span className="text-[11px] text-[var(--aegis-text-muted)]">Sync Status</span>
          <div><Badge tone="intel" mono>local</Badge></div>
        </div>
      </div>

      <DataTable
        data={filtered}
        columns={columns}
        searchPlaceholder="Search audit events by actor, action, entity, or detail..."
        onRowClick={(row) => setSelected(row)}
        toolbarExtra={
          <Select value={outcomeFilter} onChange={(e) => setOutcomeFilter(e.target.value)} className="h-8 w-36 text-xs">
            <option value="all">All Outcomes</option>
            <option value="success">Success</option>
            <option value="warning">Warning</option>
            <option value="denied">Denied</option>
          </Select>
        }
      />

      <Drawer
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.eventId} — ${selected.action}` : ''}
        subtitle={selected ? formatTimestamp(selected.timestamp) : ''}
      >
        {selected && (
          <div className="space-y-3 text-xs">
            <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 space-y-1.5">
              <p><strong>Actor:</strong> <span className="font-mono-tech">{selected.actorId} ({selected.actorRole})</span></p>
              <p><strong>Entity:</strong> <span className="font-mono-tech">{selected.entityType} / {selected.entityId}</span></p>
              <p><strong>Illustrative Hash:</strong> <span className="font-mono-tech">{selected.illustrativeHash}</span></p>
              <p><strong>Verification Status:</strong> <Badge tone="warning" mono>{selected.verificationStatus}</Badge></p>
            </div>
            <div className="rounded-[6px] border border-[var(--aegis-border)] p-3">
              <p className="font-semibold">Event Detail</p>
              <p className="mt-1 text-[var(--aegis-text-secondary)]">{selected.detail}</p>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}
