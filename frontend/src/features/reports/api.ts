import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { downloadXlsx } from '@/features/payments/api'
import type { Language } from '@/i18n/languages'
import { api } from '@/lib/api/client'
import type { components, operations } from '@/types/api'

export type CertificateTemplates = components['schemas']['CertificateTemplates']
export type Certificate = components['schemas']['CertificateRead']
export type CertificateKind = components['schemas']['CertificateKind']
export type StudentList = components['schemas']['StudentList']
export type StudentListQuery = NonNullable<
  operations['list_report_api_v1_students_list_report_get']['parameters']['query']
>

export const CERTIFICATE_KINDS: readonly CertificateKind[] = ['enrollment', 'leaving']

/** The export's columns, in its own order (student_io EXPORT_COLUMNS). */
export const STUDENT_COLUMNS = [
  'admission_no',
  'first_name',
  'last_name',
  'father_name',
  'grandfather_name',
  'gender',
  'date_of_birth',
  'phone',
  'class',
  'roll_no',
  'status',
  'admission_date',
  'guardian_name',
  'guardian_phone',
] as const
export type StudentColumn = (typeof STUDENT_COLUMNS)[number]

/** Placeholders a certificate template may use (certificates/schemas.py PLACEHOLDERS). */
export const PLACEHOLDERS = [
  'student_name',
  'first_name',
  'last_name',
  'father_name',
  'grandfather_name',
  'son_or_daughter',
  'admission_no',
  'date_of_birth',
  'admission_date',
  'grade',
  'section',
  'class',
  'academic_year',
  'enrolled_on',
  'left_on',
  'leave_reason',
  'school_name',
  'certificate_no',
  'date',
] as const

/** The first `{{…}}` in `text` that is not a known placeholder, or null. */
export function unknownPlaceholder(text: string): string | null {
  for (const match of text.matchAll(/\{\{([^{}]*)\}\}/g)) {
    const name = (match[1] ?? '').trim()
    if (!(PLACEHOLDERS as readonly string[]).includes(name)) return match[0]
  }
  return null
}

const templatesKey = ['certificate-templates'] as const

export function useCertificateTemplates() {
  return useQuery({
    queryKey: templatesKey,
    queryFn: ({ signal }) => api.get('/api/v1/settings/certificate-templates', { signal }),
    meta: { silentErrors: true },
  })
}

export function useSaveCertificateTemplates() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: CertificateTemplates) =>
      api.put('/api/v1/settings/certificate-templates', { body }),
    onSuccess: (saved) => queryClient.setQueryData(templatesKey, saved),
    meta: { silentErrors: true },
  })
}

export function useIssueCertificate() {
  return useMutation({
    mutationFn: ({
      studentId,
      kind,
      language,
    }: {
      studentId: number
      kind: CertificateKind
      language: Language
    }) =>
      api.post('/api/v1/students/{student_id}/certificates', {
        path: { student_id: studentId },
        body: { kind, language },
      }),
    meta: { silentErrors: true },
  })
}

export function useStudentList(query: StudentListQuery, { enabled = true } = {}) {
  return useQuery({
    queryKey: ['student-list-report', query],
    queryFn: ({ signal }) => api.get('/api/v1/students/list-report', { query, signal }),
    placeholderData: keepPreviousData,
    enabled,
    meta: { silentErrors: true },
  })
}

export function downloadStudentList(query: StudentListQuery, filename: string) {
  return downloadXlsx('/api/v1/students/export', { ...query }, filename)
}
