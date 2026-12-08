import { describe, expect, it } from 'vitest'

import { checkManual, oldestFirst } from '@/features/payments/allocation'

const JAN = { id: 1, due_date: '2026-01-10', balance: 1000 }
const FEB = { id: 2, due_date: '2026-02-10', balance: 1000 }
const MAR = { id: 3, due_date: '2026-03-10', balance: 500 }

describe('oldestFirst', () => {
  it.each([
    [1000, [[1, 1000]]],
    [400, [[1, 400]]],
    [
      2300,
      [
        [1, 1000],
        [2, 1000],
        [3, 300],
      ],
    ],
    [
      9999,
      [
        [1, 1000],
        [2, 1000],
        [3, 500],
      ],
    ],
    [0, []],
  ])('pays %i oldest first', (amount, expected) => {
    expect([...oldestFirst(amount, [MAR, FEB, JAN])]).toEqual(expected)
  })

  it('takes equal due dates by invoice id', () => {
    const a = { id: 7, due_date: '2026-01-10', balance: 300 }
    const b = { id: 4, due_date: '2026-01-10', balance: 300 }
    expect([...oldestFirst(500, [a, b])]).toEqual([
      [4, 300],
      [7, 200],
    ])
  })
})

describe('checkManual', () => {
  it('accepts amounts that add up and fit', () => {
    expect(
      checkManual(
        1200,
        [JAN, FEB],
        new Map([
          [2, 1000],
          [1, 200],
        ]),
      ).size,
    ).toBe(0)
  })

  it('flags an invoice given more than its balance and a total that does not add up', () => {
    const problems = checkManual(600, [JAN, MAR], new Map([[3, 600]]))
    expect(problems.get(3)).toBe('exceeds_balance')
    expect(problems.has(null)).toBe(false)
    expect(checkManual(900, [JAN], new Map([[1, 800]])).get(null)).toBe('sum_mismatch')
  })
})
