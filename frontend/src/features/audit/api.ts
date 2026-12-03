import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api } from '@/lib/api/client'
import type { components, paths } from '@/types/api'

export type AuditEntry = components['schemas']['AuditLogRead']
export type AuditAction = components['schemas']['AuditAction']
export type AuditQuery = NonNullable<paths['/api/v1/audit-logs']['get']['parameters']['query']>

/** Every action verb (ARCHITECTURE.md §12), for the filter. */
export const AUDIT_ACTIONS: readonly AuditAction[] = [
  'create',
  'update',
  'delete',
  'void',
  'lock',
  'unlock',
  'override',
  'login',
  'login_failed',
  'logout',
  'password_change',
  'generate',
  'finalize',
  'promote',
  'import',
  'backup',
]

export const auditKeys = {
  all: ['audit'] as const,
  list: (query: AuditQuery) => [...auditKeys.all, 'list', query] as const,
}

/** GET /audit-logs, newest first. */
export function useAuditLogs(query: AuditQuery) {
  return useQuery({
    queryKey: auditKeys.list(query),
    queryFn: ({ signal }) => api.get('/api/v1/audit-logs', { query, signal }),
    placeholderData: keepPreviousData,
    meta: { silentErrors: true }, // the table shows its own error state
  })
}
