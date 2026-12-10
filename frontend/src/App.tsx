import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import AppRouter from '@/router'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 5,
      retry: 1,
      // 산속 전파 끊김 때 이미 받은 값을 계속 보여 줌
      networkMode: 'offlineFirst',
    },
  },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppRouter />
    </QueryClientProvider>
  )
}
