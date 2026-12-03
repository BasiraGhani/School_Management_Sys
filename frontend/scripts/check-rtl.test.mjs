import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { findPhysicalStyles } from './check-rtl.mjs'

function makeSrc(files) {
  const dir = mkdtempSync(join(tmpdir(), 'src-'))
  for (const [name, content] of Object.entries(files)) {
    const path = join(dir, name)
    mkdirSync(dirname(path), { recursive: true })
    writeFileSync(path, content)
  }
  return dir
}

const matches = (findings) => findings.map((f) => f.match)

describe('check-rtl', () => {
  it('flags physical Tailwind utilities, also behind variants and with negatives', () => {
    const src = makeSrc({
      'a.tsx': [
        '<div className="ml-2 pr-4 md:mr-auto -ml-1 left-0 right-[3px]" />',
        '<p className="text-left sm:text-right border-l rounded-r-lg float-right" />',
        "cn('pl-2', isOpen && 'scroll-mr-4')",
      ].join('\n'),
    })

    expect(matches(findPhysicalStyles(src))).toEqual([
      'ml-2', 'pr-4', 'mr-auto', '-ml-1', 'left-0', 'right-[3px]',
      'text-left', 'text-right', 'border-l', 'rounded-r-lg', 'float-right',
      'pl-2', 'scroll-mr-4',
    ]) // prettier-ignore
  })

  it('reports file and line', () => {
    const src = makeSrc({ 'nested/b.tsx': 'const a = 1\n<div className="mr-2" />' })

    expect(findPhysicalStyles(src)).toEqual([{ file: 'nested/b.tsx', line: 2, match: 'mr-2' }])
  })

  it('accepts logical utilities and words that only contain left/right', () => {
    const src = makeSrc({
      'ok.tsx': [
        '<div className="ms-2 pe-4 start-0 end-2 border-e rounded-s-lg text-start text-end" />',
        '<div className="data-[side=left]:slide-in-from-right-2 rtl:-scale-x-100" />',
        "const side = 'right'; // copyright, leftover",
      ].join('\n'),
    })

    expect(findPhysicalStyles(src)).toEqual([])
  })

  it('flags physical CSS properties in .css files', () => {
    const src = makeSrc({
      'x.css': '.a { margin-left: 1px; padding-right: 2px; left: 0; text-align: right; }',
      'y.css': '.b { margin-inline-start: 1px; inset-inline-end: 0; text-align: start; }',
    })

    expect(matches(findPhysicalStyles(src))).toEqual([
      'margin-left',
      'padding-right',
      'left:',
      'text-align: right',
    ])
  })

  it('skips tests and lines marked rtl-ignore', () => {
    const src = makeSrc({
      'a.test.tsx': '<div className="ml-2" />',
      'b.tsx': '<div className="ml-2" /> {/* rtl-ignore: chart axis is always LTR */}',
    })

    expect(findPhysicalStyles(src)).toEqual([])
  })

  it('passes on the real source tree', () => {
    const src = join(dirname(fileURLToPath(import.meta.url)), '..', 'src')

    expect(findPhysicalStyles(src)).toEqual([])
  })
})
