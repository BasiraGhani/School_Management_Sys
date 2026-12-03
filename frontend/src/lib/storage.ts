/**
 * Browser storage for UI preferences only (ARCHITECTURE.md §7). Never store tokens here.
 * Every access is wrapped: storage can be missing or throw (private mode, blocked site data).
 */

export function readPreference(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

export function writePreference(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // Not persisted; the preference still applies for this page load.
  }
}
