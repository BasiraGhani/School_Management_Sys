import { describe, expect, it } from 'vitest'

import { CONTENT_SECURITY_POLICY, SECURITY_HEADERS } from '../../security-headers'

const directives = new Map(
  CONTENT_SECURITY_POLICY.split(';').map((part) => {
    const [name = '', ...values] = part.trim().split(/\s+/)
    return [name, values] as const
  }),
)

describe('the SPA security headers', () => {
  it('lets scripts come only from the app itself', () => {
    expect(directives.get('script-src')).toEqual(["'self'"])
    expect(CONTENT_SECURITY_POLICY).not.toContain('unsafe-eval')
  })

  it('loads nothing from another host', () => {
    for (const values of directives.values()) {
      expect(values.filter((v) => /^(https?:|\*)/.test(v))).toEqual([])
    }
  })

  it('forbids framing and plugins', () => {
    expect(directives.get('frame-ancestors')).toEqual(["'none'"])
    expect(directives.get('object-src')).toEqual(["'none'"])
    expect(SECURITY_HEADERS['X-Frame-Options']).toBe('DENY')
    expect(SECURITY_HEADERS['X-Content-Type-Options']).toBe('nosniff')
  })
})
