#!/usr/bin/env node
// Fails when translations differ between languages (CLAUDE.md rule 20, ARCHITECTURE.md §6):
// every language must have the same namespaces and keys, and no value may be empty.
// Usage: node scripts/check-i18n.mjs [localesDir]   (default: src/i18n/locales)

import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

function flatten(value, prefix, out) {
  if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
    for (const [key, child] of Object.entries(value)) {
      flatten(child, prefix ? `${prefix}.${key}` : key, out)
    }
  } else {
    out.set(prefix, value)
  }
  return out
}

function readLanguage(dir) {
  const namespaces = new Map()
  for (const file of readdirSync(dir).filter((name) => name.endsWith('.json'))) {
    const namespace = file.replace(/\.json$/, '')
    const json = JSON.parse(readFileSync(join(dir, file), 'utf8'))
    namespaces.set(namespace, flatten(json, '', new Map()))
  }
  return namespaces
}

/** Returns a list of human-readable problems; empty when all languages match. */
export function checkLocales(localesDir) {
  const languages = readdirSync(localesDir).filter((name) =>
    statSync(join(localesDir, name)).isDirectory(),
  )
  const data = new Map(languages.map((lang) => [lang, readLanguage(join(localesDir, lang))]))
  const problems = []

  const allNamespaces = new Set(languages.flatMap((lang) => [...data.get(lang).keys()]))
  for (const namespace of [...allNamespaces].sort()) {
    const allKeys = new Set()
    for (const lang of languages) {
      for (const key of data.get(lang).get(namespace)?.keys() ?? []) allKeys.add(key)
    }
    for (const lang of languages) {
      const keys = data.get(lang).get(namespace)
      if (!keys) {
        problems.push(`${lang}: missing namespace "${namespace}"`)
        continue
      }
      for (const key of [...allKeys].sort()) {
        if (!keys.has(key)) {
          problems.push(`${lang}: missing key "${namespace}:${key}"`)
        } else if (typeof keys.get(key) !== 'string' || keys.get(key).trim() === '') {
          problems.push(`${lang}: empty or non-text value for "${namespace}:${key}"`)
        }
      }
    }
  }
  return problems
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const localesDir = process.argv[2] ?? 'src/i18n/locales'
  const problems = checkLocales(localesDir)
  if (problems.length > 0) {
    console.error('Translation files do not match:')
    for (const problem of problems) console.error(`  ${problem}`)
    process.exit(1)
  }
  console.log(`check:i18n: all languages under ${localesDir}/ have the same keys`)
}
