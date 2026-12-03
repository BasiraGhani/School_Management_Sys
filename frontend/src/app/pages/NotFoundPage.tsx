import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { useLanguage } from '@/i18n/useLanguage'
import { formatNumber } from '@/lib/format'

export function NotFoundPage() {
  const { t } = useTranslation()
  const { language } = useLanguage()

  return (
    <section className="mx-auto flex max-w-md flex-col items-center gap-4 py-16 text-center">
      <p className="text-5xl font-bold text-muted-foreground" aria-hidden="true">
        {formatNumber(404, { lang: language, useGrouping: false })}
      </p>
      <h1 className="text-xl font-semibold">{t('notFound.title')}</h1>
      <p className="text-sm text-muted-foreground">{t('notFound.body')}</p>
      <Button asChild>
        <Link to="/">{t('notFound.back')}</Link>
      </Button>
    </section>
  )
}
