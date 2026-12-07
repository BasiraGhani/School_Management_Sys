/**
 * The payment preview's allocation, as the server does it (`fees/allocation.py`): oldest due
 * date first (equal due dates by invoice id), each invoice taking at most its balance.
 */

export interface OpenInvoice {
  id: number
  due_date: string
  balance: number
}

/** How much of `amount` goes to each invoice, by invoice id (only invoices that get some). */
export function oldestFirst(amount: number, invoices: readonly OpenInvoice[]): Map<number, number> {
  const shares = new Map<number, number>()
  let left = Math.max(0, amount)
  const ordered = [...invoices].sort((a, b) =>
    a.due_date === b.due_date ? a.id - b.id : a.due_date < b.due_date ? -1 : 1,
  )
  for (const invoice of ordered) {
    if (left <= 0) break
    const share = Math.min(left, invoice.balance)
    if (share > 0) {
      shares.set(invoice.id, share)
      left -= share
    }
  }
  return shares
}

export type AllocationProblem = 'exceeds_balance' | 'sum_mismatch'

/** What is wrong with a manual allocation, per invoice id and for the whole (`null`). */
export function checkManual(
  amount: number,
  invoices: readonly OpenInvoice[],
  manual: ReadonlyMap<number, number>,
): Map<number | null, AllocationProblem> {
  const problems = new Map<number | null, AllocationProblem>()
  let sum = 0
  for (const invoice of invoices) {
    const share = manual.get(invoice.id) ?? 0
    sum += share
    if (share > invoice.balance) problems.set(invoice.id, 'exceeds_balance')
  }
  if (sum !== amount) problems.set(null, 'sum_mismatch')
  return problems
}
