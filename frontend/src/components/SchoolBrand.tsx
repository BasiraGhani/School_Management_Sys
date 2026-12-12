import { cn } from 'cn'
import { GraduationCap } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useSchoolSettings } from '@/lib/settings/context'

interface SchoolBrandProps {
  /** Hide the name visually (collapsed sidebar); it stays available to screen readers. */
  nameHidden?: boolean
  /** `sm` for the top bar and sidebar, `lg` for the sign-in page. */
  size?: 'sm' | 'lg'
  /** `onDark` on the navy sidebar and sign-in panel. */
  tone?: 'default' | 'onDark'
  className?: string
}

/** The school's logo and name from settings; the app title while no name is set. */
export function SchoolBrand({
  nameHidden = false,
  size = 'sm',
  tone = 'default',
  className,
}: SchoolBrandProps) {
  const { t } = useTranslation()
  const { schoolName } = useSchoolSettings()
  const name = schoolName || t('app.title')

  return (
    <span className={cn('flex min-w-0 items-center gap-2', className)}>
      <SchoolEmblem size={size} />
      <span
        className={cn(
          'truncate font-semibold',
          size === 'lg' && 'text-xl',
          tone === 'onDark' && 'text-white',
          nameHidden && 'md:sr-only',
        )}
      >
        {name}
      </span>
    </span>
  )
}

/** The school's logo, or a neutral emblem in the theme's gold while there is none. */
export function SchoolEmblem({ size = 'sm' }: { size?: 'sm' | 'lg' | 'xl' }) {
  const { logoUrl } = useSchoolSettings()
  const box = size === 'xl' ? 'size-24' : size === 'lg' ? 'size-16' : 'size-9'
  return logoUrl ? (
    <img
      src={logoUrl}
      alt=""
      className={cn('shrink-0 rounded-lg bg-white object-contain p-0.5', box)}
    />
  ) : (
    <span
      aria-hidden="true"
      className={cn(
        'grid shrink-0 place-items-center rounded-2xl bg-gold text-gold-foreground shadow-sm',
        box,
      )}
    >
      <GraduationCap className={size === 'xl' ? 'size-14' : size === 'lg' ? 'size-9' : 'size-5'} />
    </span>
  )
}
