import { useEffect } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'framer-motion'
import { BrowserRouter } from 'react-router-dom'
import { AppRouter } from '@/app/router/AppRouter'
import { useAegisStore } from '@/stores/aegisStore'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      refetchOnWindowFocus: false,
    },
  },
})

export function App() {
  const theme = useAegisStore((s) => s.theme)
  const reducedMotion = useAegisStore((s) => s.reducedMotion)
  const sessionId = useAegisStore((s) => s.session?.sessionId)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  useEffect(() => {
    queryClient.clear()
  }, [sessionId])

  return (
    <MotionConfig reducedMotion={reducedMotion ? 'always' : 'user'}>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AppRouter />
        </BrowserRouter>
      </QueryClientProvider>
    </MotionConfig>
  )
}

export default App
