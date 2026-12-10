import { useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Users } from 'lucide-react'
import { DataTable } from '@/components/shared/DataTable'
import { PageHeader } from '@/components/shared/PageHeader'
import { EnforcementNotice } from '@/components/shared/SimulatedBadge'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Drawer } from '@/components/ui/Drawer'
import { Select } from '@/components/ui/Input'
import { Tabs } from '@/components/ui/Tabs'
import { ReauthModal } from '@/features/auth/ReauthModal'
import { ROLE_REGISTRY } from '@/security/permissions/registry'
import { getServices } from '@/services/factory'
import { useAegisStore } from '@/stores/aegisStore'
import type { AuthUser, RoleId } from '@/types/generated/contracts'

export function UserManagementPage() {
  const session = useAegisStore((s) => s.session)
  const users = useAegisStore((s) => s.users)
  const pushToast = useAegisStore((s) => s.pushToast)

  const [tab, setTab] = useState('directory')
  const [roleFilter, setRoleFilter] = useState('all')
  const [selectedUser, setSelectedUser] = useState<AuthUser | null>(null)
  const [pendingAction, setPendingAction] = useState<{ label: string; run: () => Promise<void> } | null>(null)

  const filteredUsers = useMemo(() => {
    if (roleFilter === 'all') return users
    return users.filter((u) => u.role === roleFilter)
  }, [users, roleFilter])

  const columns = useMemo<ColumnDef<AuthUser, unknown>[]>(
    () => [
      { accessorKey: 'username', header: 'Username', cell: (c) => <span className="font-mono-tech font-semibold">{String(c.getValue())}</span> },
      { accessorKey: 'displayName', header: 'Display Name' },
      { accessorKey: 'role', header: 'Role', cell: (c) => <Badge tone="accent">{ROLE_REGISTRY[c.getValue() as RoleId].shortLabel}</Badge> },
      {
        accessorKey: 'status',
        header: 'Status',
        cell: (c) => {
          const v = String(c.getValue())
          return <Badge tone={v === 'active' ? 'success' : 'critical'}>{v}</Badge>
        },
      },
      { accessorKey: 'assignedCentreId', header: 'Centre', cell: (c) => <span className="font-mono-tech">{String(c.getValue() ?? '—')}</span> },
    ],
    []
  )

  return (
    <div className="space-y-5">
      <PageHeader
        title="User & Permission Governance"
        subtitle="Manage synthetic accounts, inspect role permissions, and enforce step-up reauthentication."
        badge={<Badge tone="intel"><Users className="h-3 w-3" /> {users.length} Synthetic Accounts</Badge>}
      />

      <EnforcementNotice
        title="Least-Privilege Boundary"
        description="Super Administrators manage platform configuration and synthetic accounts but are NOT automatically granted access to decrypted exam papers or answer keys."
      />

      <Tabs
        activeTab={tab}
        onChange={setTab}
        tabs={[
          { id: 'directory', label: 'User Directory', count: users.length },
          { id: 'matrix', label: 'Role-Permission Matrix', count: Object.keys(ROLE_REGISTRY).length },
        ]}
      />

      {tab === 'directory' && (
        <DataTable
          data={filteredUsers}
          columns={columns}
          searchPlaceholder="Search synthetic users by username, name, or centre..."
          onRowClick={(u) => setSelectedUser(u)}
          toolbarExtra={
            <Select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)} className="h-8 w-44 text-xs">
              <option value="all">All Roles</option>
              {Object.values(ROLE_REGISTRY).map((r) => (
                <option key={r.role} value={r.role}>
                  {r.label}
                </option>
              ))}
            </Select>
          }
        />
      )}

      {tab === 'matrix' && (
        <div className="grid gap-3 md:grid-cols-2">
          {Object.values(ROLE_REGISTRY).map((r) => (
            <div
              key={r.role}
              className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-panel)] p-4 text-xs space-y-2"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--aegis-text-primary)]">{r.label}</span>
                <Badge tone="accent" mono>{r.role}</Badge>
              </div>
              <p className="text-[11px] text-[var(--aegis-text-secondary)]">{r.scopeNote}</p>
              <div className="flex flex-wrap gap-1 pt-1">
                {r.permissions.map((p) => (
                  <Badge key={p} tone="neutral" mono>
                    {p}
                  </Badge>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      <Drawer
        open={selectedUser !== null}
        onClose={() => setSelectedUser(null)}
        title={selectedUser?.displayName ?? ''}
        subtitle={selectedUser ? `${selectedUser.username} · ${selectedUser.email}` : ''}
      >
        {selectedUser && session && (
          <div className="space-y-4 text-xs">
            <div className="rounded-[6px] border border-[var(--aegis-border)] bg-[var(--aegis-bg-secondary)] p-3 space-y-1.5">
              <p><strong>Role:</strong> {ROLE_REGISTRY[selectedUser.role].label}</p>
              <p><strong>Policy:</strong> <span className="font-mono-tech">{selectedUser.authPolicy.requiredFactors.join(' + ')}</span></p>
              <p><strong>Registered Device:</strong> <span className="font-mono-tech">{selectedUser.registeredDeviceId ?? 'None'}</span></p>
            </div>

            <div className="space-y-2">
              <label className="block font-semibold">Assign Synthetic Role (Effective Next Session)</label>
              <Select
                value={selectedUser.role}
                onChange={(e) => {
                  const nextRole = e.target.value as RoleId
                  setPendingAction({
                    label: `Change role of ${selectedUser.username} to ${nextRole}`,
                    run: async () => {
                      const updated = await getServices().users.updateUserRole(session, selectedUser.id, nextRole)
                      setSelectedUser(updated)
                      pushToast({ title: `Role updated to ${nextRole}`, tone: 'success' })
                    },
                  })
                }}
              >
                {Object.values(ROLE_REGISTRY).map((r) => (
                  <option key={r.role} value={r.role}>
                    {r.label}
                  </option>
                ))}
              </Select>
            </div>

            <div className="flex gap-2">
              {selectedUser.status === 'active' ? (
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() =>
                    setPendingAction({
                      label: `Suspend account ${selectedUser.username}`,
                      run: async () => {
                        const updated = await getServices().users.toggleUserStatus(session, selectedUser.id, 'suspended')
                        setSelectedUser(updated)
                        pushToast({ title: `Account ${updated.username} suspended`, tone: 'warning' })
                      },
                    })
                  }
                >
                  Suspend Account
                </Button>
              ) : (
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() =>
                    setPendingAction({
                      label: `Reactivate account ${selectedUser.username}`,
                      run: async () => {
                        const updated = await getServices().users.toggleUserStatus(session, selectedUser.id, 'active')
                        setSelectedUser(updated)
                        pushToast({ title: `Account ${updated.username} reactivated`, tone: 'success' })
                      },
                    })
                  }
                >
                  Reactivate Account
                </Button>
              )}
            </div>
          </div>
        )}
      </Drawer>

      <ReauthModal
        open={pendingAction !== null}
        actionLabel={pendingAction?.label ?? ''}
        onClose={() => setPendingAction(null)}
        onConfirmed={() => {
          pendingAction?.run()
        }}
      />
    </div>
  )
}
