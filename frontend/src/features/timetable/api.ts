import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { teachingKeys } from '@/features/teaching/api'
import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type Period = components['schemas']['PeriodRead']
export type PeriodCreate = components['schemas']['PeriodCreate']
export type PeriodUpdate = components['schemas']['PeriodUpdate']
export type TimetableEntry = components['schemas']['EntryRead']
export type TimetableItem = components['schemas']['EntryItem']

/** A teacher clash in a 409 `timetable_conflict` (`details.conflicts`). */
export interface Conflict {
  day_of_week: number
  period_id: number
  section_id: number
  section_name: string
  staff_id: number
}

export const timetableKeys = {
  periods: (shiftId: number | null) => ['periods', shiftId] as const,
  section: (sectionId: number) => ['timetable', 'section', sectionId] as const,
  staff: (staffId: number) => ['timetable', 'staff', staffId] as const,
  mine: ['timetable', 'me'] as const,
}

/** Every period in order; with a shift, that shift's and those for every shift. */
export function usePeriods(shiftId: number | null, { enabled = true } = {}) {
  return useQuery({
    queryKey: timetableKeys.periods(shiftId),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/periods', {
          query: { page, page_size: MAX_PAGE_SIZE, shift_id: shiftId ?? undefined },
          signal,
        }),
      ),
    enabled,
    meta: { silentErrors: true },
  })
}

export function useSectionTimetable(sectionId: number) {
  return useQuery({
    queryKey: timetableKeys.section(sectionId),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/sections/{section_id}/timetable', {
          path: { section_id: sectionId },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

/** A staff member's week in the current year. */
export function useStaffTimetable(staffId: number) {
  return useQuery({
    queryKey: timetableKeys.staff(staffId),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/staff/{staff_id}/timetable', {
          path: { staff_id: staffId },
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

/** The signed-in user's week (empty without a staff record). */
export function useMyTimetable() {
  return useQuery({
    queryKey: timetableKeys.mine,
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/me/timetable', {
          query: { page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    meta: { silentErrors: true },
  })
}

function useTimetableMutation<TVariables, TResult>(
  mutationFn: (variables: TVariables) => Promise<TResult>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [['periods'], ['timetable'], teachingKeys.mine].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
    meta: { silentErrors: true }, // callers show errors next to the action
  })
}

export function useSavePeriod() {
  return useTimetableMutation(({ id, body }: { id: number | null; body: PeriodCreate }) =>
    id === null
      ? api.post('/api/v1/periods', { body })
      : api.patch('/api/v1/periods/{period_id}', {
          path: { period_id: id },
          // A period stays in its shift.
          body: {
            name: body.name,
            sort_order: body.sort_order,
            start_time: body.start_time,
            end_time: body.end_time,
            is_break: body.is_break,
          },
        }),
  )
}

export function useDeletePeriod() {
  return useTimetableMutation((id: number) =>
    api.delete('/api/v1/periods/{period_id}', { path: { period_id: id } }),
  )
}

export function useReplaceTimetable() {
  return useTimetableMutation(
    ({ sectionId, items }: { sectionId: number; items: TimetableItem[] }) =>
      api.put('/api/v1/sections/{section_id}/timetable', {
        path: { section_id: sectionId },
        body: items,
      }),
  )
}
