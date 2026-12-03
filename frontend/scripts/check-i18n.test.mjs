import { execFileSync } from 'node:child_process'
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { checkLocales } from './check-i18n.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const realLocales = join(here, '..', 'src', 'i18n', 'locales')

/** A temporary copy of the real locales, so the test can break it. */
function copyOfLocales() {
  const dir = mkdtempSync(join(tmpdir(), 'locales-'))
  cpSync(realLocales, dir, { recursive: true })
  return dir
}

function editJson(path, edit) {
  const json = JSON.parse(readFileSync(path, 'utf8'))
  edit(json)
  writeFileSync(path, JSON.stringify(json))
}

function runScript(localesDir) {
  try {
    const stdout = execFileSync('node', [join(here, 'check-i18n.mjs'), localesDir], {
      encoding: 'utf8',
      stdio: 'pipe',
    })
    return { code: 0, output: stdout }
  } catch (error) {
    return { code: error.status, output: `${error.stdout}${error.stderr}` }
  }
}

describe('check-i18n', () => {
  it('passes on the real locales', () => {
    expect(checkLocales(realLocales)).toEqual([])
    expect(runScript(realLocales).code).toBe(0)
  })

  it('fails when a key is removed from one language', () => {
    const dir = copyOfLocales()
    editJson(join(dir, 'ps', 'common.json'), (json) => delete json.nav.dashboard)

    expect(checkLocales(dir)).toEqual(['ps: missing key "common:nav.dashboard"'])
    const result = runScript(dir)
    expect(result.code).toBe(1)
    expect(result.output).toContain('ps: missing key "common:nav.dashboard"')
  })

  it('fails when a key exists only in one language', () => {
    const dir = copyOfLocales()
    editJson(join(dir, 'fa', 'errors.json'), (json) => (json.extra = 'فقط دری'))

    expect(checkLocales(dir)).toEqual([
      'en: missing key "errors:extra"',
      'ps: missing key "errors:extra"',
    ])
  })

  it('fails on a missing namespace file and on empty values', () => {
    const dir = copyOfLocales()
    rmSync(join(dir, 'en', 'dashboard.json'))
    editJson(join(dir, 'fa', 'common.json'), (json) => (json.app.title = '  '))

    expect(checkLocales(dir)).toEqual([
      'fa: empty or non-text value for "common:app.title"',
      'en: missing namespace "dashboard"',
    ])
  })
})
