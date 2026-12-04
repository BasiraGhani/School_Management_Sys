import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { MAX_PAGE_SIZE, allPages } from '@/lib/api/allPages'
import { api } from '@/lib/api/client'
import type { components } from '@/types/api'

export type AttendanceStatus = components['schemas']['AttendanceStatus']
export type AttendanceDay = components['schemas']['AttendanceDay']
export type AttendanceRow = components['schemas']['AttendanceRow']
export type AttendanceSave = components['schemas']['AttendanceSave']
export type AttendanceRegister = components['schemas']['AttendanceRegister']
export type StudentAttendanceSummary = components['schemas']['StudentAttendanceSummary']
export type SectionDaySummary = components['schemas']['SectionDaySummary']
export type StatusCounts = components['schemas']['StatusCounts']

/** A student missing from a submission (422 `records`/`missing`, `details.missing`). */
export interface MissingStudent {
  enrollment_id: number
  student_id: number
  name: string
  roll_no: number | null
}

export const attendanceKeys = {
  all: ['attendance'] as const,
  day: (sectionId: number, date: string) =>
    [...attendanceKeys.all, 'day', sectionId, date] as const,
  register: (sectionId: number, year: number, month: number) =>
    [...attendanceKeys.all, 'register', sectionId, year, month] as const,
  student: (studentId: number) => [...attendanceKeys.all, 'student', studentId] as const,
  daily: (date: string) => [...attendanceKeys.all, 'daily', date] as const,
}

/** A section's roll on a date, with statuses if attendance was taken. */
export function useAttendanceDay(sectionId: number | null, date: string | null) {
  return useQuery({
    queryKey: attendanceKeys.day(sectionId ?? 0, date ?? ''),
    queryFn: ({ signal }) =>
      api.get('/api/v1/sections/{section_id}/attendance', {
        path: { section_id: sectionId ?? 0 },
        query: { date: date ?? '' },
        signal,
      }),
    enabled: sectionId !== null && date !== null,
    meta: { silentErrors: true },
  })
}

export function useSaveAttendance() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ sectionId, body }: { sectionId: number; body: AttendanceSave }) =>
      api.put('/api/v1/sections/{section_id}/attendance', {
        path: { section_id: sectionId },
        body,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: attendanceKeys.all }),
    meta: { silentErrors: true }, // the screen shows what went wrong
  })
}

/** A month of a section in the school's calendar. */
export function useAttendanceRegister(sectionId: number, year: number, month: number) {
  return useQuery({
    queryKey: attendanceKeys.register(sectionId, year, month),
    queryFn: ({ signal }) =>
      api.get('/api/v1/sections/{section_id}/attendance/register', {
        path: { section_id: sectionId },
        query: { year, month },
        signal,
      }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

/** A student's attendance in the current academic year, month by month. */
export function useStudentAttendance(studentId: number) {
  return useQuery({
    queryKey: attendanceKeys.student(studentId),
    queryFn: ({ signal }) =>
      api.get('/api/v1/students/{student_id}/attendance/summary', {
        path: { student_id: studentId },
        signal,
      }),
    meta: { silentErrors: true },
  })
}

/** Every section on a date (a teacher's own only), whole. */
export function useDailySummary(date: string | null) {
  return useQuery({
    queryKey: attendanceKeys.daily(date ?? ''),
    queryFn: ({ signal }) =>
      allPages((page) =>
        api.get('/api/v1/attendance/daily-summary', {
          query: { date: date ?? '', page, page_size: MAX_PAGE_SIZE },
          signal,
        }),
      ),
    enabled: date !== null,
    meta: { silentErrors: true },
  })
}

// --- staff attendance (FR-ATT-6) ----------------------------------------------------------------

export type StaffAttendanceDay = components['schemas']['StaffAttendanceDay']
export type StaffAttendanceSave = components['schemas']['StaffAttendanceSave']
export type StaffRegister = components['schemas']['StaffRegister']

/** A staff member missing from a submission (422 `records`/`missing`, `details.missing`). */
export interface MissingStaff {
  staff_id: number
  staff_no: string
  name: string
}

export const staffAttendanceKeys = {
  all: ['staff-attendance'] as const,
  day: (date: string) => [...staffAttendanceKeys.all, 'day', date] as const,
  register: (year: number, month: number) =>
    [...staffAttendanceKeys.all, 'register', year, month] as const,
  summary: (staffId: number) => [...staffAttendanceKeys.all, 'summary', staffId] as const,
}

export function useStaffAttendanceDay(date: string) {
  return useQuery({
    queryKey: staffAttendanceKeys.day(date),
    queryFn: ({ signal }) => api.get('/api/v1/staff-attendance', { query: { date }, signal }),
    meta: { silentErrors: true },
  })
}

export function useSaveStaffAttendance() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: StaffAttendanceSave) => api.put('/api/v1/staff-attendance', { body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: staffAttendanceKeys.all }),
    meta: { silentErrors: true }, // the screen shows what went wrong
  })
}

export function useStaffRegister(year: number, month: number) {
  return useQuery({
    queryKey: staffAttendanceKeys.register(year, month),
    queryFn: ({ signal }) =>
      api.get('/api/v1/staff-attendance/register', { query: { year, month }, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true },
  })
}

/** A staff member's attendance in the current academic year, month by month. */
export function useStaffAttendanceSummary(staffId: number, { enabled = true } = {}) {
  return useQuery({
    queryKey: staffAttendanceKeys.summary(staffId),
    queryFn: ({ signal }) =>
      api.get('/api/v1/staff/{staff_id}/attendance/summary', {
        path: { staff_id: staffId },
        signal,
      }),
    enabled,
    meta: { silentErrors: true },
  })
}
