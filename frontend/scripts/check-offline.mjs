#!/usr/bin/env node
// Fails when built HTML or CSS references an external host (NFR-OFF-1).
// Usage: node scripts/check-offline.mjs [distDir]   (default: dist)

import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

// XML namespace identifiers look like URLs but are never fetched.
const ALLOWED_PREFIXES = ['http://www.w3.org/']

const URL_PATTERN = /https?:\/\/[^\s"'()<>]+/g

// Comments are never fetched (e.g. Tailwind's `/*! tailwindcss … | https://tailwindcss.com */`).
const COMMENT_PATTERNS = {
  css: /\/\*[\s\S]*?\*\//g,
  html: /<!--[\s\S]*?-->/g,
}

function withoutComments(file, text) {
  const pattern = file.endsWith('.css') ? COMMENT_PATTERNS.css : COMMENT_PATTERNS.html
  return text.replace(pattern, '')
}

function listFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? listFiles(path) : [path]
  })
}

/** Returns `[{ file, url }]` for every external URL in .html and .css files under `distDir`. */
export function findExternalUrls(distDir) {
  const findings = []
  for (const file of listFiles(distDir)) {
    if (!/\.(html|css)$/.test(file)) continue
    const text = withoutComments(file, readFileSync(file, 'utf8'))
    for (const [url] of text.matchAll(URL_PATTERN)) {
      if (!ALLOWED_PREFIXES.some((prefix) => url.startsWith(prefix))) {
        findings.push({ file: relative(distDir, file), url })
      }
    }
  }
  return findings
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const distDir = process.argv[2] ?? 'dist'
  const findings = findExternalUrls(distDir)
  if (findings.length > 0) {
    console.error('Built files reference external hosts (the app must work offline):')
    for (const { file, url } of findings) console.error(`  ${file}: ${url}`)
    process.exit(1)
  }
  console.log(`check-offline: no external URLs in HTML or CSS under ${distDir}/`)
}
