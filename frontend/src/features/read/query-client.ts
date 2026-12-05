import { QueryClient } from '@tanstack/vue-query'

export const readQueryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, gcTime: 300_000, networkMode: 'always' } },
})
