// The production web server (Caddyfile) sends the same security headers as
// security-headers.ts, which `vite preview` uses and the tests check (P9-04, F-7 of
// docs/SECURITY_REVIEW.md).
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

import { SECURITY_HEADERS } from '../security-headers.ts'

// Tests run from frontend/ (npm run test).
const caddyfile = readFileSync(join(process.cwd(), 'Caddyfile'), 'utf8')

/** Header name → value set in the Caddyfile's `header { … }` blocks. */
function caddyHeaders(text) {
  const found = {}
  for (const match of text.matchAll(/^\s*([A-Za-z-]+)\s+"([^"]*)"\s*$/gm)) {
    found[match[1]] = match[2]
  }
  return found
}

describe('the Caddyfile', () => {
  it('sends every security header of the app with the same value', () => {
    const headers = caddyHeaders(caddyfile)
    for (const [name, value] of Object.entries(SECURITY_HEADERS)) {
      expect(headers[name], name).toBe(value)
    }
  })

  it('serves the app over HTTPS only, with HSTS', () => {
    expect(caddyfile).toMatch(/tls \{\$TLS_MODE\}/)
    expect(caddyHeaders(caddyfile)['Strict-Transport-Security']).toMatch(/^max-age=\d+/)
  })
})
