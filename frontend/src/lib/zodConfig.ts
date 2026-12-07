import { z } from 'zod'

// Zod normally probes `new Function` to compile faster validators. The app's Content Security
// Policy forbids eval (security-headers.ts), and the browser reports even the caught probe as a
// violation, so Zod runs without it.
z.config({ jitless: true })
