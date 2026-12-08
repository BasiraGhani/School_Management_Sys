/**
 * Security headers for the built single-page app (NFR-SEC-4, P9-02).
 *
 * Everything the app needs is bundled and served from its own origin (NFR-OFF-1), so the policy
 * allows only 'self'. Exceptions, each needed by the bundle:
 * - `style-src 'unsafe-inline'`: Radix UI (scroll lock) and sonner (toasts) add `<style>` tags
 *   at run time. Inline styles cannot run code; scripts stay strictly 'self'.
 * - `img-src data: blob:`: the school logo preview and photo previews before upload.
 *
 * `vite preview` sends these headers, and so does the production web server (`Caddyfile`;
 * `scripts/caddyfile.test.mjs` checks they are equal).
 * The development server is not covered: Vite's hot reload needs inline scripts.
 */
export const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join('; ')

export const SECURITY_HEADERS: Record<string, string> = {
  'Content-Security-Policy': CONTENT_SECURITY_POLICY,
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Cross-Origin-Opener-Policy': 'same-origin',
}
