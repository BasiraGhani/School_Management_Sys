import { FileDown } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { downloadExport } from '@/features/imports/api'
import type { StudentListQuery } from '@/features/students/api'
import { useLanguage } from '@/i18n/useLanguage'
import { useFormat } from '@/lib/settings/useFormat'
import { notifyError } from '@/lib/toast'

/** Download the student list with the filters on screen as XLSX, in the UI language. */
export function ExportButton({ query }: { query: Omit<StudentListQuery, 'page' | 'page_size'> }) {
  const { t } = useTranslation('imports')
  const { language } = useLanguage()
  const format = useFormat()
  const [busy, setBusy] = useState(false)

  const run = async () => {
    setBusy(true)
    try {
      await downloadExport(query, language, `students-${format.today()}.xlsx`)
    } catch (error) {
      notifyError(error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Button variant="outline" disabled={busy} onClick={() => void run()}>
      <FileDown aria-hidden="true" />
      {busy ? t('exporting') : t('export')}
    </Button>
  )
}
