import { HandCoins } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { usePeriodLabel } from '@/features/fees/period'
import { useLedger } from '@/features/payments/api'
import { errorMessage } from '@/lib/api/errorMessage'
import { useCurrentUser } from '@/lib/auth/context'
import { useFormat } from '@/lib/settings/useFormat'

/** A student's invoices and payments in date order with the running balance (FR-PAY-4); void
 * entries are shown, struck through and not counted. Part of the profile's Fees tab. */
export function LedgerSection({ studentId }: { studentId: number }) {
  const { t } = useTranslation('payments')
  const format = useFormat()
  const periodLabel = usePeriodLabel()
  const canCollect = useCurrentUser().permissions.includes('payments:collect')
  const ledger = useLedger(studentId)

  let body
  if (ledger.isPending) body = <Skeleton className="h-32 w-full" aria-busy="true" />
  else if (ledger.isError) {
    body = (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-destructive">{errorMessage(ledger.error)}</p>
        <Button variant="outline" onClick={() => void ledger.refetch()}>
          {t('retry')}
        </Button>
      </div>
    )
  } else if (ledger.data.entries.length === 0) {
    body = <p className="text-sm text-muted-foreground">{t('ledger.empty')}</p>
  } else {
    const { totals } = ledger.data
    body = (
      <div className="flex flex-col gap-2">
        <p className="text-sm font-medium">
          {t('ledger.totals', {
            billed: format.money(totals.billed),
            paid: format.money(totals.paid),
            balance: format.money(totals.balance),
          })}
        </p>
        <div className="overflow-x-auto rounded-lg border">
          <table aria-label={t('ledger.title')} className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th scope="col" className="p-2 text-start">
                  {t('ledger.columns.date')}
                </th>
                <th scope="col" className="p-2 text-start">
                  {t('ledger.columns.entry')}
                </th>
                <th scope="col" className="p-2 text-end">
                  {t('ledger.columns.debit')}
                </th>
                <th scope="col" className="p-2 text-end">
                  {t('ledger.columns.credit')}
                </th>
                <th scope="col" className="p-2 text-end">
                  {t('ledger.columns.balance')}
                </th>
              </tr>
            </thead>
            <tbody>
              {ledger.data.entries.map((e) => {
                const struck = e.void ? 'text-muted-foreground line-through' : ''
                const period = periodLabel(e.period_year ?? null, e.period_month ?? null)
                return (
                  <tr key={`${e.kind}-${e.id}`} className="border-b last:border-b-0">
                    <td className="p-2 whitespace-nowrap">{format.date(e.date)}</td>
                    <td className="p-2">
                      <span className="flex flex-wrap items-center gap-2">
                        {e.kind === 'invoice' ? (
                          <Link
                            to={`/invoices/${e.id}`}
                            className={`underline-offset-4 hover:underline ${struck}`}
                          >
                            {t('ledger.invoice', { number: e.number })}
                          </Link>
                        ) : (
                          <Link
                            to={`/print/receipt/${e.id}`}
                            className={`underline-offset-4 hover:underline ${struck}`}
                          >
                            {t('ledger.payment', { number: e.number })}
                          </Link>
                        )}
                        {period && <span className="text-muted-foreground">{period}</span>}
                        {e.void && <Badge variant="destructive">{t('ledger.voidNote')}</Badge>}
                      </span>
                    </td>
                    <td className={`p-2 text-end ${struck}`}>
                      {e.debit ? format.money(e.debit) : ''}
                    </td>
                    <td className={`p-2 text-end ${struck}`}>
                      {e.credit ? format.money(e.credit) : ''}
                    </td>
                    <td className="p-2 text-end font-medium">{format.money(e.balance)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  return (
    <section aria-labelledby="fees-ledger" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="fees-ledger" className="text-lg font-semibold">
          {t('ledger.title')}
        </h2>
        {canCollect && (
          <Button asChild size="sm">
            <Link to={`/payments/collect?student=${studentId}`}>
              <HandCoins aria-hidden="true" />
              {t('ledger.collect')}
            </Link>
          </Button>
        )}
      </div>
      {body}
    </section>
  )
}
