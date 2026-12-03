import { toast } from 'sonner'

import { errorMessage } from '@/lib/api/errorMessage'

/** A short success message. */
export function notifySuccess(message: string): void {
  toast.success(message)
}

/** The translated message for `error`. The same message is shown once, not stacked. */
export function notifyError(error: unknown): void {
  const message = errorMessage(error)
  toast.error(message, { id: message })
}
