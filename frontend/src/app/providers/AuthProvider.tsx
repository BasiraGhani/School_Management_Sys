import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import i18n from '@/i18n'
import { isLanguage } from '@/i18n/languages'
import { api } from '@/lib/api/client'
import { AuthContext, type AuthContextValue, type AuthState } from '@/lib/auth/context'
import {
  endSession,
  refreshSession,
  startSession,
  subscribe,
  updateSessionUser,
  type Me,
  type Tokens,
} from '@/lib/auth/session'

/** Use the user's saved language, if they have one (FR-I18N-1). */
function applySavedLanguage(user: Me): void {
  const saved = user.preferred_language
  if (isLanguage(saved) && i18n.language !== saved) void i18n.changeLanguage(saved)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [state, setState] = useState<AuthState>({ status: 'loading' })

  useEffect(() => {
    const unsubscribe = subscribe((user) =>
      setState(user ? { status: 'authenticated', user } : { status: 'anonymous' }),
    )
    // A reload: restore the session from the refresh cookie, if there is one.
    refreshSession()
      .then((user) => {
        if (user) applySavedLanguage(user)
        else setState({ status: 'anonymous' })
      })
      .catch(() => setState({ status: 'anonymous' }))
    return unsubscribe
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    const user = startSession(
      await api.post('/api/v1/auth/login', { body: { username, password } }),
    )
    applySavedLanguage(user)
    return user
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.post('/api/v1/auth/logout')
    } catch {
      // Signing out locally still works if the server cannot be reached.
    } finally {
      endSession()
      queryClient.clear()
    }
  }, [queryClient])

  const acceptTokens = useCallback((tokens: Tokens) => startSession(tokens), [])
  const setUser = useCallback((user: Me) => updateSessionUser(user), [])

  const value = useMemo<AuthContextValue>(
    () => ({ state, login, logout, acceptTokens, setUser }),
    [state, login, logout, acceptTokens, setUser],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
