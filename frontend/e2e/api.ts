/** A small client for the real API, used to seed the school and to check results. */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

export const API_PORT = 8011
export const WEB_PORT = 4181
export const ADMIN_PASSWORD = 'e2e-Admin-password-1'
export const API = `http://127.0.0.1:${API_PORT}/api/v1`
export const SEED_FILE = join(import.meta.dirname, '.data', 'seed.json')

export interface Seed {
  admin: { username: string; password: string }
  teacher: { username: string; password: string; fullName: string }
  newUser: { username: string; temporaryPassword: string }
  year: { id: number; name: string }
  gradeId: number
  sectionA: { id: number; name: string }
  sectionB: { id: number; name: string }
  subjectId: number
  students: { id: number; name: string; enrollmentId: number }[]
  finalExamId: number
}

export function readSeed(): Seed {
  return JSON.parse(readFileSync(SEED_FILE, 'utf8')) as Seed
}

export class Api {
  private readonly token: string

  constructor(token: string) {
    this.token = token
  }

  static async signIn(username: string, password: string): Promise<Api> {
    const body = await request<{ access_token: string }>('POST', '/auth/login', null, {
      username,
      password,
    })
    return new Api(body.access_token)
  }

  get<T>(path: string): Promise<T> {
    return request<T>('GET', path, this.token)
  }

  post<T>(path: string, body: unknown = undefined): Promise<T> {
    return request<T>('POST', path, this.token, body)
  }

  patch<T>(path: string, body: unknown): Promise<T> {
    return request<T>('PATCH', path, this.token, body)
  }

  put<T>(path: string, body: unknown): Promise<T> {
    return request<T>('PUT', path, this.token, body)
  }
}

async function request<T>(
  method: string,
  path: string,
  token: string | null,
  body: unknown = undefined,
): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    method,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`)
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

/** `YYYY-MM-DD` of `days` from today, in Kabul. */
export function isoDay(days = 0): string {
  const now = new Date(Date.now() + days * 86_400_000)
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kabul' }).format(now)
}
