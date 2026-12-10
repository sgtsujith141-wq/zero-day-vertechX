import { useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Building2, Monitor, Wifi, WifiOff } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { MetricTile } from '@/components/shared/MetricTile'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Drawer } from '@/components/ui/Drawer'
import { Select } from '@/components/ui/Input'
import { useAegisStore } from '@/stores/aegisStore'
import type { ExamCentre } from '@/types/generated/contracts'

export function CentreMonitoringPage() {
  const session = useAegisStore((s) => s.session)
  const centres = useAegisStore((s) => s.centres)
  const terminals = useAegisStore((s) => s.terminals)

  const [regionFilter, setRegionFilter] = useState('all')
  const [selectedCentre, setSelectedCentre] = useState<ExamCentre | null>(null)

  const isCentreScoped = session?.user.role === 'centre_admin'

  const scopedCentres = useMemo(() => {
    const base = isCentreScoped
      ? centres
          .filter((c) => c.centreId === session?.user.assignedCentreId)
          .map((c) => ({ ...c, assignedPaperIds: [] }))
      : centres

    if (regionFilter === 'all') return base
    return base.filter((c) => c.region === regionFilter)
  }, [centres, isCentreScoped, regionFilter, session])

  const columns = useMemo<ColumnDef<ExamCentre, unknown>[]>(
    () => [
      { accessorKey: 'centreId', header: 'Centre ID', cell: (c) => <span className="font-mono-tech font-semibold">{String(c.getValue())}</span> },
      { accessorKey: 'name', header: 'Centre Name' },
      { accessorKey: 'region', header: 'Region' },
      {
        accessorKey: 'connectivity',
        header: 'Connectivity',
        cell: (c) => {
          const v = String(c.getValue())
          return (
            <Badge tone={v === 'online' ? 'success' : v === 'degraded' ? 'warning' : 'critical'}>
              {v}
            </Badge>
          )
        },
      },
      {
        accessorKey: 'examStatus',
        header: 'Status',
        cell: (c) => <Badge tone="intel">{String(c.getValue())}</Badge>,
      },
      { accessorKey: 'registeredTerminals', header: 'Terminals' },
      { accessorKey: 'activeSessions', header: 'Active' },
      {
        accessorKey: 'incidentCount',
        header: 'Incidents',
        cell: (c) => {
          const n = Number(c.getValue())
          return <Badge tone={n > 0 ? 'critical' : 'neutral'}>{n}</Badge>
        },
      },
    ],
    []
  )

  return (
    <div className="space-y-5">
      <PageHeader
        title={isCentreScoped ? `Centre Administration (${session?.user.assignedCentreId})` : 'Examination Centre Monitoring Matrix (500 Centres)'}
        subtitle={
          isCentreScoped
            ? 'Scoped to your assigned centre. Unselected papers and other centres are restricted.'
            : 'Real-time synthetic telemetry across 500 national examination centres.'
        }
      />

      {isCentreScoped && (
        <EnforcementNotice
          title="Centre Scope Projection Active"
          description="You are viewing only your assigned centre. Confidential candidate-to-paper assignments are omitted from centre-local projections."
        />
      )}

      <div className="grid gap-3 sm:grid-cols-4">
        <MetricTile label="Visible Centres" value={scopedCentres.length} tone="accent" icon={<Building2 className="h-4 w-4" />} />
        <MetricTile
          label="Online Nodes"
          value={scopedCentres.filter((c) => c.connectivity === 'online').length}
          tone="success"
          icon={<Wifi className="h-4 w-4" />}
        />
        <MetricTile
          label="Offline / Degraded"
          value={scopedCentres.filter((c) => c.connectivity !== 'online').length}
          tone="warning"
          icon={<WifiOff className="h-4 w-4" />}
        />
        <MetricTile
          label="Total Terminals"
          value={scopedCentres.reduce((a, b) => a + b.registeredTerminals, 0).toLocaleString()}
          tone="intel"
          icon={<Monitor className="h-4 w-4" />}
        />
      </div>

      {isCentreScoped && scopedCentres[0] ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-4 text-xs space-y-2.5">
            <h3 className="text-sm font-semibold text-[var(--aegis-text-primary)]">
              Centre Operations &amp; Hall Profile
            </h3>
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-2.5">
                <span className="text-[var(--aegis-text-muted)]">Centre Identity</span>
                <p className="mt-0.5 font-mono-tech font-semibold">{scopedCentres[0].centreId}</p>
              </div>
              <div className="rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-2.5">
                <span className="text-[var(--aegis-text-muted)]">Assigned Hall</span>
                <p className="mt-0.5 font-mono-tech font-semibold">HALL-A (Invigilator: Deepak Verma)</p>
              </div>
              <div className="rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-2.5">
                <span className="text-[var(--aegis-text-muted)]">Blind Selection Status</span>
                <p className="mt-0.5 font-semibold text-[#4ADE80]">Frozen (Leaf Verified)</p>
              </div>
              <div className="rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-2.5">
                <span className="text-[var(--aegis-text-muted)]">Offline Release Status</span>
                <p className="mt-0.5 font-semibold">{scopedCentres[0].releaseReady ? 'Ready' : 'Standby'}</p>
              </div>
            </div>
          </div>

          <div className="rounded-[8px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-4 text-xs space-y-2.5">
            <h3 className="text-sm font-semibold text-[var(--aegis-text-primary)]">
              Hall-A Terminal Telemetry ({terminals.length} Sampled)
            </h3>
            <div className="grid grid-cols-3 gap-2">
              {terminals.slice(0, 6).map((t) => (
                <div
                  key={t.terminalId}
                  className="flex items-center justify-between rounded border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] px-2.5 py-2"
                >
                  <span className="font-mono-tech">{t.terminalId}</span>
                  <Badge tone={t.status === 'suspended' ? 'critical' : t.status === 'offline' ? 'neutral' : 'success'}>
                    {t.status}
                  </Badge>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Interactive Centre Readiness Matrix (Sample 50 of 500)</CardTitle>
            <span className="text-xs text-[var(--aegis-text-muted)]">Click any node to inspect</span>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-10 gap-1.5 sm:grid-cols-25">
              {scopedCentres.slice(0, 50).map((c) => (
                <button
                  key={c.centreId}
                  type="button"
                  title={`${c.centreId} · ${c.connectivity} · ${c.examStatus}`}
                  onClick={() => setSelectedCentre(c)}
                  className={`h-5 rounded-[3px] border text-[9px] font-mono-tech cursor-pointer ${
                    c.incidentCount > 0
                      ? 'border-[#EF4444]/60 bg-[#EF4444]/25 text-[#F87171]'
                      : c.connectivity === 'offline'
                        ? 'border-[#64748B]/40 bg-[#64748B]/20 text-[#94A3B8]'
                        : 'border-[#22C55E]/40 bg-[#22C55E]/15 text-[#4ADE80]'
                  }`}
                >
                  {c.centreId.slice(-2)}
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      <DataTable
        data={scopedCentres}
        columns={columns}
        searchPlaceholder="Search 500 centres by ID, city, or name..."
        onRowClick={(row) => setSelectedCentre(row)}
        toolbarExtra={
          !isCentreScoped ? (
            <Select
              value={regionFilter}
              onChange={(e) => setRegionFilter(e.target.value)}
              className="h-8 w-40 text-xs"
            >
              <option value="all">All Regions</option>
              <option value="Region-A">Region-A</option>
              <option value="Region-B">Region-B</option>
              <option value="Region-C">Region-C</option>
              <option value="Region-D">Region-D</option>
              <option value="Region-E">Region-E</option>
            </Select>
          ) : undefined
        }
      />

      <Drawer
        open={selectedCentre !== null}
        onClose={() => setSelectedCentre(null)}
        title={selectedCentre ? `${selectedCentre.centreId} — ${selectedCentre.name}` : ''}
        subtitle={selectedCentre ? `${selectedCentre.region} · Package ${selectedCentre.packageId}` : ''}
      >
        {selectedCentre && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3">
                <span className="text-[var(--aegis-text-muted)]">Connectivity</span>
                <p className="mt-1 font-semibold uppercase">{selectedCentre.connectivity}</p>
              </div>
              <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3">
                <span className="text-[var(--aegis-text-muted)]">Registered Terminals</span>
                <p className="mt-1 font-mono-tech font-semibold">{selectedCentre.registeredTerminals}</p>
              </div>
            </div>

            {!isCentreScoped ? (
              <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3">
                <span className="text-[var(--aegis-text-muted)]">Assigned Candidate Papers (Central Only)</span>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {selectedCentre.assignedPaperIds.map((pid) => (
                    <Badge key={pid} tone="intel" mono>
                      {pid}
                    </Badge>
                  ))}
                </div>
              </div>
            ) : (
              <EnforcementNotice
                title="Restricted Projection"
                description="Assigned paper IDs are withheld from centre-local administrators."
              />
            )}

            <div>
              <h4 className="mb-2 font-semibold text-[var(--aegis-text-primary)]">Sample Hall Terminals</h4>
              <div className="space-y-1.5">
                {terminals.slice(0, 6).map((t) => (
                  <div
                    key={t.terminalId}
                    className="flex items-center justify-between rounded border border-[var(--aegis-border)] px-3 py-2"
                  >
                    <span className="font-mono-tech">{t.terminalId}</span>
                    <Badge tone={t.status === 'suspended' ? 'critical' : 'success'}>{t.status}</Badge>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  )
}
