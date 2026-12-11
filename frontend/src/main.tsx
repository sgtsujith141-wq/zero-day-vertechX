import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from '@/App'
import { getRuntimeConfig, loadHostRuntimeConfig } from '@/services/config'
import { restoreCandidateSession } from '@/services/live/auth'
import { localApiConfigured } from '@/services/live/liveApi'
import { useAegisStore } from '@/stores/aegisStore'
import '@/styles/index.css'

async function boot() {
  await loadHostRuntimeConfig()
  if (getRuntimeConfig().dataMode === 'live') {
    // Live deployment: no fixture data is ever shown; pages load everything from the backend.
    useAegisStore.getState().enterLiveMode()
    if (localApiConfigured()) await restoreCandidateSession()
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>
  )
}

void boot()
