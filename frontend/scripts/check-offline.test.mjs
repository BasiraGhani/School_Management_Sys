import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { findExternalUrls } from './check-offline.mjs'

function makeDist(files) {
  const dir = mkdtempSync(join(tmpdir(), 'dist-'))
  for (const [name, content] of Object.entries(files)) {
    const path = join(dir, name)
    mkdirSync(join(path, '..'), { recursive: true })
    writeFileSync(path, content)
  }
  return dir
}

describe('check-offline', () => {
  it('passes for local references and XML namespaces', () => {
    const dist = makeDist({
      'index.html': '<link href="/assets/index.css"><svg xmlns="http://www.w3.org/2000/svg"></svg>',
      'assets/index.css': '@font-face{src:url(/assets/font.woff2)}',
    })

    expect(findExternalUrls(dist)).toEqual([])
  })

  it('reports external hosts in HTML and CSS', () => {
    const dist = makeDist({
      'index.html': '<link href="https://fonts.googleapis.com/css2?family=Inter">',
      'assets/index.css': '@import url(http://cdn.example.com/x.css);',
    })

    expect(findExternalUrls(dist)).toEqual([
      { file: 'assets/index.css', url: 'http://cdn.example.com/x.css' },
      { file: 'index.html', url: 'https://fonts.googleapis.com/css2?family=Inter' },
    ])
  })

  it('ignores URLs inside comments but not in real references', () => {
    const dist = makeDist({
      'assets/index.css':
        '/*! tailwindcss v4 | MIT License | https://tailwindcss.com */' +
        '.a{background:url(https://cdn.example.com/bg.png)}',
      'index.html': '<!-- see https://example.com/docs --><p>ok</p>',
    })

    expect(findExternalUrls(dist)).toEqual([
      { file: 'assets/index.css', url: 'https://cdn.example.com/bg.png' },
    ])
  })

  it('ignores other file types', () => {
    const dist = makeDist({ 'assets/app.js': 'fetch("https://example.com")' })

    expect(findExternalUrls(dist)).toEqual([])
  })
})
