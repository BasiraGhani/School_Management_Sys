/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Origin of the API, e.g. "https://school.example". Empty: same origin. */
  readonly VITE_API_BASE_URL?: string
  /** Dev server only: where /api is proxied to. Default http://localhost:8000. */
  readonly VITE_API_PROXY_TARGET?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
