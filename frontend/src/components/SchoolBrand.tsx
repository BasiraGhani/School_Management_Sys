import { cn } from 'cn'
import { useTranslation } from 'react-i18next'

import { useSchoolSettings } from '@/lib/settings/context'

interface SchoolBrandProps {
  /** Hide the name visually (collapsed sidebar); it stays available to screen readers. */
  nameHidden?: boolean
  /** `sm` for the top bar and sidebar, `lg` for the sign-in page. */
  size?: 'sm' | 'lg'
  className?: string
}

/** The school's logo and name from settings; the app title while no name is set. */
export function SchoolBrand({ nameHidden = false, size = 'sm', className }: SchoolBrandProps) {
  const { t } = useTranslation()
  const { schoolName, logoUrl } = useSchoolSettings()
  const name = schoolName || t('app.title')

  return (
    <span className={cn('flex min-w-0 items-center gap-2', className)}>
      {logoUrl && (
        <img
          src={logoUrl}
          alt=""
          className={cn('shrink-0 object-contain', size === 'lg' ? 'size-16' : 'size-8')}
        />
      )}
      <span
        className={cn(
          'truncate font-semibold',
          size === 'lg' && 'text-lg',
          nameHidden && 'md:sr-only',
        )}
      >
        {name}
      </span>
    </span>
  )
}
