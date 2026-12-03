import { createContext, useContext } from 'react'

import type { Me, Permission, Tokens } from '@/lib/auth/session'

export type AuthState =
  { status: 'loading' } | { status: 'anonymous' } | { status: 'authenticated'; user: Me }

export interface AuthContextValue {
  state: AuthState
  login: (username: string, password: string) => Promise<Me>
  logout: () => Promise<void>
  /** Adopt new tokens (after a password change). */
  acceptTokens: (tokens: Tokens) => Me
  /** Replace the current user (after a profile update). */
  setUser: (user: Me) => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth() must be used inside <AuthProvider>')
  return value
}

/** The signed-in user; only call where the route is behind <RequireAuth>. */
export function useCurrentUser(): Me {
  const { state } = useAuth()
  if (state.status !== 'authenticated') throw new Error('useCurrentUser() needs a signed-in user')
  return state.user
}

/** Whether the signed-in user holds `permission` (UI convenience; the server decides). */
export function useCan(permission: Permission): boolean {
  const { state } = useAuth()
  return state.status === 'authenticated' && state.user.permissions.includes(permission)
}
