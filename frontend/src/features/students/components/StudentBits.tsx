import { cn } from 'cn'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import { usePhotoUrl, type StudentStatus } from '@/features/students/api'

/** The student's photo, or their initials while there is none (or it is loading). */
export function StudentAvatar({
  name,
  photoUrl,
  className,
}: {
  name: string
  photoUrl: string | null | undefined
  className?: string
}) {
  const src = usePhotoUrl(photoUrl)
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
  return (
    <span
      className={cn(
        'flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-muted text-xs font-medium',
        className,
      )}
    >
      {src ? (
        <img src={src} alt="" className="size-full object-cover" />
      ) : (
        <span aria-hidden="true">{initials}</span>
      )}
    </span>
  )
}

export function StatusBadge({ status }: { status: StudentStatus }) {
  const { t } = useTranslation('students')
  return (
    <Badge
      variant={status === 'active' ? 'success' : status === 'suspended' ? 'warning' : 'secondary'}
    >
      {t(`status.${status}`)}
    </Badge>
  )
}
