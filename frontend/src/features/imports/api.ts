import { useMutation, useQueryClient } from '@tanstack/react-query'

import { studentsKeys, type StudentListQuery } from '@/features/students/api'
import type { Language } from '@/i18n/languages'
import { api, getBlob } from '@/lib/api/client'
import { saveBlob } from '@/lib/download'
import type { components } from '@/types/api'

export type ImportReport = components['schemas']['ImportReport']
export type RowIssue = components['schemas']['RowIssue']
export type DateFormat = components['schemas']['DateFormat']

export interface ImportRequest {
  file: File
  dateFormat: DateFormat
  academicYearId: number | null
  dryRun: boolean
}

/** POST /students/import: a dry run (check only) or the real import of a clean file. */
export function useImportStudents() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ file, dateFormat, academicYearId, dryRun }: ImportRequest) => {
      const body = new FormData()
      body.append('file', file)
      return api.post('/api/v1/students/import', {
        query: { dry_run: dryRun, date_format: dateFormat, academic_year_id: academicYearId },
        body,
      })
    },
    onSuccess: (report) =>
      report.dry_run ? undefined : queryClient.invalidateQueries({ queryKey: studentsKeys.all }),
    meta: { silentErrors: true }, // the wizard shows the problems
  })
}

export async function downloadTemplate(): Promise<void> {
  saveBlob(await getBlob('/api/v1/students/import/template'), 'student-import-template.xlsx')
}

/** The student list with the same filters as on screen, as XLSX in the UI language. */
export async function downloadExport(
  query: Omit<StudentListQuery, 'page' | 'page_size'>,
  lang: Language,
  filename: string,
): Promise<void> {
  const params = new URLSearchParams({ lang })
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  saveBlob(await getBlob(`/api/v1/students/export?${params.toString()}`), filename)
}
