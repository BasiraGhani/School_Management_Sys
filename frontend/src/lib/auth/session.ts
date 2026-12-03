/**
 * The signed-in session, outside React (ARCHITECTURE.md §4.1, D-007).
 *
 * - The access token lives only in this module's memory; it is never written to browser
 *   storage. A page reload starts empty and `refreshSession()` gets a new token from the
 *   httpOnly refresh cookie.
 * - `refreshSession()` is single-flight: every caller during one refresh (e.g. several
 *   requests that all got 401) shares the same POST /auth/refresh.
 * - The API client calls it on 401 and retries once with the new token.
 */

import { api, setAccessTokenProvider, setUnauthorizedHandler } from '@/lib/api/client'
import { isApiError } from '@/lib/api/errors'
import type { components } from '@/types/api'

export type Me = components['schemas']['MeRead']
export type Tokens = components['schemas']['TokenRead']
export type Permission = components['schemas']['Permission']

type Listener = (user: Me | null) => void

let accessToken: string | null = null
let refreshing: Promise<Me | null> | null = null
const listeners = new Set<Listener>()

function emit(user: Me | null): void {
  for (const listener of listeners) listener(user)
}

/** Be told whenever the session starts, ends or its user changes. Returns an unsubscribe. */
export function subscribe(listener: Listener): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function getAccessToken(): string | null {
  return accessToken
}

/** Start (or renew) the session from a login/refresh/change-password response. */
export function startSession(tokens: Tokens): Me {
  accessToken = tokens.access_token
  emit(tokens.user)
  return tokens.user
}

/** The user changed (e.g. profile saved) but the token did not. */
export function updateSessionUser(user: Me): void {
  emit(user)
}

export function endSession(): void {
  accessToken = null
  emit(null)
}

/** Get a new access token from the refresh cookie. Resolves to null when there is no session. */
export function refreshSession(): Promise<Me | null> {
  refreshing ??= (async () => {
    try {
      return startSession(await api.post('/api/v1/auth/refresh'))
    } catch (error) {
      if (isApiError(error) && error.status === 401) {
        endSession()
        return null
      }
      throw error
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

setAccessTokenProvider(getAccessToken)
setUnauthorizedHandler(async () => ((await refreshSession()) ? accessToken : null))
