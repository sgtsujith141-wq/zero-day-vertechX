import { Settings } from 'lucide-react'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { getRuntimeConfig } from '@/services/config'
import { useAegisStore } from '@/stores/aegisStore'

export function SettingsPage() {
  const theme = useAegisStore((s) => s.theme)
  const setTheme = useAegisStore((s) => s.setTheme)
  const reducedMotion = useAegisStore((s) => s.reducedMotion)
  const setReducedMotion = useAegisStore((s) => s.setReducedMotion)
  const session = useAegisStore((s) => s.session)
  const runtime = getRuntimeConfig()

  return (
    <div className="space-y-5">
      <PageHeader
        title="Workspace Settings & Environment"
        subtitle="Accessibility preferences, theme controls, and runtime adapter configuration."
      />

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Settings className="h-4 w-4 text-[#2DD4BF]" />
              Interface & Accessibility Preferences
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <div>
                <p className="font-semibold">Color Theme</p>
                <p className="text-[var(--aegis-text-muted)]">Stored locally as non-sensitive UI preference</p>
              </div>
              <div className="flex gap-1.5">
                <Button size="xs" variant={theme === 'dark' ? 'primary' : 'outline'} onClick={() => setTheme('dark')}>
                  Dark
                </Button>
                <Button size="xs" variant={theme === 'light' ? 'primary' : 'outline'} onClick={() => setTheme('light')}>
                  Light
                </Button>
              </div>
            </div>

            <div className="flex items-center justify-between">
              <div>
                <p className="font-semibold">Reduced Motion</p>
                <p className="text-[var(--aegis-text-muted)]">Minimize UI transitions and animations</p>
              </div>
              <Button
                size="xs"
                variant={reducedMotion ? 'primary' : 'outline'}
                onClick={() => setReducedMotion(!reducedMotion)}
              >
                {reducedMotion ? 'Enabled' : 'Disabled'}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Runtime Environment Configuration</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 font-mono-tech text-xs">
            <div className="flex justify-between"><span>VITE_DATA_MODE</span><Badge tone="warning">{runtime.dataMode}</Badge></div>
            <div className="flex justify-between"><span>VITE_AUTH_PROVIDER</span><span>{runtime.authProvider}</span></div>
            <div className="flex justify-between"><span>VITE_EXAM_PROVIDER</span><span>{runtime.examProvider}</span></div>
            <div className="flex justify-between"><span>VITE_SECURITY_PROVIDER</span><span>{runtime.securityProvider}</span></div>
            <div className="flex justify-between"><span>VITE_API_BASE_URL</span><span>{runtime.apiBaseUrl}</span></div>
            <div className="flex justify-between"><span>Active Session ID</span><span>{session?.sessionId ?? 'None'}</span></div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
