#!/usr/bin/env node
// Fails on physical-direction styling (CLAUDE.md rule 21, ARCHITECTURE.md §7).
// Use logical utilities instead: ms-/me-/ps-/pe-/start-/end-/border-s/border-e/rounded-s/
// rounded-e/text-start/text-end. A line containing `rtl-ignore` is skipped (explain why there).
// Usage: node scripts/check-rtl.mjs [srcDir]   (default: src)

import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

// Tailwind utilities, matched as whole class tokens (optionally behind variants like `md:`).
// Group 1 always continues with "-" (ml-2, -mr-1, left-0, scroll-pl-4).
// Group 2 may stand alone (border-l, rounded-r, text-left, float-right).
const CLASS_PATTERN = new RegExp(
  String.raw`(?<![\w-])(` +
    String.raw`-?(?:m[lr]|p[lr]|scroll-[mp][lr]|left|right)-[\w.\[\]/%-]+` +
    String.raw`|(?:border-[lr]|rounded-(?:[lr]|[tb][lr])|text-(?:left|right)|float-(?:left|right)|clear-(?:left|right))(?![\w])(?:-[\w.\[\]/%-]+)?` +
    String.raw`)`,
  'g',
)

// Plain CSS properties and values in .css files.
const CSS_PATTERN =
  /(?:(?:margin|padding|border|inset|scroll-margin|scroll-padding)-(?:left|right)\b|(?<![\w-])(?:left|right)\s*:|text-align\s*:\s*(?:left|right)|float\s*:\s*(?:left|right))/g

const SCANNED = /\.(tsx?|css)$/
const SKIPPED = /\.(test|spec)\.tsx?$|\.d\.ts$/

function listFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? listFiles(path) : [path]
  })
}

/** Returns `[{ file, line, match }]` for every physical-direction utility or property. */
export function findPhysicalStyles(srcDir) {
  const findings = []
  for (const file of listFiles(srcDir)) {
    if (!SCANNED.test(file) || SKIPPED.test(file)) continue
    const pattern = file.endsWith('.css') ? CSS_PATTERN : CLASS_PATTERN
    readFileSync(file, 'utf8')
      .split('\n')
      .forEach((text, index) => {
        if (text.includes('rtl-ignore')) return
        for (const [match] of text.matchAll(pattern)) {
          findings.push({ file: relative(srcDir, file), line: index + 1, match })
        }
      })
  }
  return findings
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const srcDir = process.argv[2] ?? 'src'
  const findings = findPhysicalStyles(srcDir)
  if (findings.length > 0) {
    console.error('Physical-direction styles found (use logical ones so RTL works):')
    for (const { file, line, match } of findings) console.error(`  ${file}:${line}  ${match}`)
    process.exit(1)
  }
  console.log(`check:rtl: no physical-direction styles under ${srcDir}/`)
}
