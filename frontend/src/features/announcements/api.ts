import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Announcement = components['schemas']['AnnouncementRead']
export type AnnouncementCreate = components['schemas']['AnnouncementCreate']
export type Audience = components['schemas']['Audience']

export const AUDIENCES: readonly Audience[] = ['all_staff', 'teachers']

export function useActiveAnnouncements() {
  return useQuery({
    queryKey: ['announcements', 'active'],
    queryFn: ({ signal }) =>
      api.get('/api/v1/announcements/active', { query: { page: 1, page_size: 20 }, signal }),
    meta: { silentErrors: true },
  })
}

export function useAnnouncements(page: number, pageSize: number) {
  return useQuery({
    queryKey: ['announcements', 'list', page, pageSize],
    queryFn: ({ signal }) =>
      api.get('/api/v1/announcements', { query: { page, page_size: pageSize }, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

function useAnnouncementsMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['announcements'] }),
    meta: { silentErrors: true },
  })
}

export function useSaveAnnouncement() {
  return useAnnouncementsMutation(
    ({ id, body }: { id: number | null; body: AnnouncementCreate }) =>
      id === null
        ? api.post('/api/v1/announcements', { body })
        : api.patch('/api/v1/announcements/{announcement_id}', {
            path: { announcement_id: id },
            body,
          }),
  )
}

export function useDeleteAnnouncement() {
  return useAnnouncementsMutation((id: number) =>
    api.delete('/api/v1/announcements/{announcement_id}', { path: { announcement_id: id } }),
  )
}
