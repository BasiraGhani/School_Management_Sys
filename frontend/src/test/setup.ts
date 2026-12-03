import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach } from 'vitest'

import i18n from '@/i18n'
import { endSession } from '@/lib/auth/session'
import { mockApi } from '@/test/http'

// jsdom lacks a few browser APIs that Radix primitives (dropdown, select) call.
if (!Element.prototype.hasPointerCapture) {
  Element.prototype.hasPointerCapture = () => false
  Element.prototype.releasePointerCapture = () => {}
  Element.prototype.setPointerCapture = () => {}
}
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {}
}
if (!('ResizeObserver' in globalThis)) {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
}

beforeEach(async () => {
  // Every test starts with a working backend and a signed-in user; tests override routes.
  mockApi()
  window.localStorage.clear()
  // Tests read in English unless they switch language themselves.
  await i18n.changeLanguage('en')
})

afterEach(() => {
  cleanup()
  endSession() // the access token lives in module memory; do not leak it between tests
})
