import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

export function ForbiddenPage() {
  const { t } = useTranslation('auth')
  return (
    <section className="mx-auto flex max-w-md flex-col items-center gap-4 py-16 text-center">
      <h1 className="text-xl font-semibold">{t('forbidden.title')}</h1>
      <p className="text-sm text-muted-foreground">{t('forbidden.body')}</p>
      <Button asChild>
        <Link to="/">{t('forbidden.back')}</Link>
      </Button>
    </section>
  )
}
