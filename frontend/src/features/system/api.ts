import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, getBlob } from '@/lib/api/client'
import { saveBlob } from '@/lib/download'
import type { components } from '@/types/api'

export type Backup = components['schemas']['BackupRead']
export type SystemInfo = components['schemas']['SystemInfo']

export const systemKeys = {
  all: ['system'] as const,
  health: () => [...systemKeys.all, 'health'] as const,
  info: () => [...systemKeys.all, 'info'] as const,
  backups: () => [...systemKeys.all, 'backups'] as const,
  backupPage: (page: number, pageSize: number) =>
    [...systemKeys.backups(), page, pageSize] as const,
}

/** `GET /api/v1/health`. The response type comes from the generated API types. */
export function useHealth() {
  return useQuery({
    queryKey: systemKeys.health(),
    queryFn: ({ signal }) => api.get('/api/v1/health', { signal }),
    staleTime: 5 * 60_000,
    meta: { silentErrors: true }, // the footer shows its own error state
  })
}

export function useSystemInfo() {
  return useQuery({
    queryKey: systemKeys.info(),
    queryFn: ({ signal }) => api.get('/api/v1/system/info', { signal }),
    meta: { silentErrors: true },
  })
}

export function useBackups(page: number, pageSize: number) {
  return useQuery({
    queryKey: systemKeys.backupPage(page, pageSize),
    queryFn: ({ signal }) =>
      api.get('/api/v1/system/backups', { query: { page, page_size: pageSize }, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

/** Take a backup now. Resolves with the attempt, which may have `status: 'failed'`. */
export function useTakeBackup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api.post('/api/v1/system/backups', {}),
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: systemKeys.info() })
      await queryClient.invalidateQueries({ queryKey: systemKeys.backups() })
    },
    meta: { silentErrors: true },
  })
}

/** Save a backup archive (the download is audited on the server). */
export async function downloadBackup(backup: Backup): Promise<void> {
  saveBlob(await getBlob(`/api/v1/system/backups/${backup.id}/download`), backup.file_name)
}
