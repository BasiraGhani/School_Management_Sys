import { cn } from 'cn'
import { ArrowLeft, Printer } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { useSchoolSettings } from '@/lib/settings/context'
import { useFormat } from '@/lib/settings/useFormat'

interface PrintLayoutProps {
  title: string
  subtitle?: string
  /** A4 portrait (default) or landscape, e.g. for a timetable. */
  orientation?: 'portrait' | 'landscape'
  children: ReactNode
}

/**
 * A printable page (ARCHITECTURE.md §8): A4, the school's header from settings (logo, name,
 * address, phone, document header), the UI language and direction, no navigation. The
 * toolbar is for the screen only. Rows and cards should carry `break-inside-avoid`.
 */
export function PrintLayout({
  title,
  subtitle,
  orientation = 'portrait',
  children,
}: PrintLayoutProps) {
  const { t } = useTranslation()
  const format = useFormat()

  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <PrintToolbar />

      <article
        className={cn(
          'mx-auto my-6 w-full bg-white p-[12mm] text-black shadow',
          'print:my-0 print:max-w-none print:p-0 print:shadow-none',
          // The landscape sheet uses the named page in index.css.
          orientation === 'landscape' ? 'print-landscape max-w-[297mm]' : 'max-w-[210mm]',
        )}
      >
        <SchoolHeader />
        <h1 className="text-xl font-semibold">{title}</h1>
        {subtitle && <p className="mb-3 text-sm">{subtitle}</p>}
        <div className="mt-3">{children}</div>
        <footer className="mt-6 border-t pt-2 text-xs">
          {t('print.printedOn', { date: format.date(format.today()) })}
        </footer>
      </article>
    </div>
  )
}

/** The screen-only bar above a printout: Back and Print. */
export function PrintToolbar() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <div className="flex items-center gap-2 border-b bg-background p-3 print:hidden">
      <Button variant="outline" onClick={() => void navigate(-1)}>
        <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
        {t('print.back')}
      </Button>
      <Button onClick={() => window.print()}>
        <Printer aria-hidden="true" />
        {t('print.print')}
      </Button>
    </div>
  )
}

/** The school's header on printed pages: logo, name, document header, address and phone,
 * all from settings. `aside` sits at the far end (e.g. a report card's title). */
export function SchoolHeader({ aside }: { aside?: ReactNode }) {
  const { t } = useTranslation()
  const { schoolName, logoUrl, address, phone, documentHeader } = useSchoolSettings()
  return (
    <header className="mb-4 flex items-center gap-4 border-b-2 border-black pb-3">
      {logoUrl && <img src={logoUrl} alt="" className="size-16 shrink-0 object-contain" />}
      <div className="flex min-w-0 flex-1 flex-col">
        <p className="text-lg font-bold">{schoolName || t('app.title')}</p>
        {documentHeader && <p className="text-sm whitespace-pre-line">{documentHeader}</p>}
        {(address || phone) && (
          <p className="text-xs">
            {address}
            {address && phone ? ' · ' : ''}
            {phone && <span dir="ltr">{phone}</span>}
          </p>
        )}
      </div>
      {aside}
    </header>
  )
}
