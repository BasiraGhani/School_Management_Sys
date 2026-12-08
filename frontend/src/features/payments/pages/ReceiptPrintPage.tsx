import { cn } from 'cn'
import { ArrowLeft, Printer } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { usePayment } from '@/features/payments/api'
import { Receipt } from '@/features/payments/components/Receipt'
import { errorMessage } from '@/lib/api/errorMessage'

const selectClass = 'h-8 rounded-lg border border-input bg-transparent px-2 text-sm'
type Paper = 'a5' | 'a4' | 'a4x2'
const PAPERS: readonly Paper[] = ['a5', 'a4', 'a4x2']

/**
 * `/print/receipt/:paymentId?paper=a5|a4|a4x2` (FR-PAY-2): a receipt on A5, on A4, or twice on
 * one A4 sheet (a school copy and the payer's) with a cut line between them. Print has the
 * focus, so a cashier arriving from the collect screen prints with Enter.
 */
export function ReceiptPrintPage() {
  const { t } = useTranslation(['payments', 'common'])
  const navigate = useNavigate()
  const id = Number(useParams().paymentId)
  const [params, setParams] = useSearchParams()
  const paper: Paper = PAPERS.find((p) => p === params.get('paper')) ?? 'a5'
  const payment = usePayment(id)
  const printRef = useRef<HTMLButtonElement>(null)
  const loaded = payment.isSuccess

  // Focus Print once the receipt is there, so the cashier prints with Enter.
  useEffect(() => {
    if (loaded) printRef.current?.focus()
  }, [loaded])

  let body
  if (payment.isPending) {
    body = <Skeleton className="h-96 w-full" aria-busy="true" />
  } else if (payment.isError) {
    body = (
      <p role="alert" className="text-sm text-destructive">
        {errorMessage(payment.error)}
      </p>
    )
  } else if (paper === 'a4x2') {
    body = (
      <div className="flex flex-col">
        <Receipt payment={payment.data} copy={t('receipt.schoolCopy')} />
        <div aria-hidden="true" className="my-[8mm] border-t-2 border-dashed border-black" />
        <Receipt payment={payment.data} copy={t('receipt.payerCopy')} />
      </div>
    )
  } else {
    body = <Receipt payment={payment.data} />
  }

  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <div className="flex flex-wrap items-center gap-2 border-b bg-background p-3 print:hidden">
        <Button variant="outline" onClick={() => void navigate(-1)}>
          <ArrowLeft className="rtl:-scale-x-100" aria-hidden="true" />
          {t('common:print.back')}
        </Button>
        <label className="flex items-center gap-2 text-sm">
          {t('receipt.size')}
          <select
            className={selectClass}
            value={paper}
            onChange={(e) => setParams({ paper: e.target.value }, { replace: true })}
          >
            <option value="a5">{t('receipt.a5')}</option>
            <option value="a4">{t('receipt.a4')}</option>
            <option value="a4x2">{t('receipt.twoCopies')}</option>
          </select>
        </label>
        <Button ref={printRef} disabled={!payment.isSuccess} onClick={() => window.print()}>
          <Printer aria-hidden="true" />
          {t('common:print.print')}
        </Button>
      </div>
      <article
        className={cn(
          'mx-auto my-6 w-full bg-white p-[8mm] text-black shadow',
          'print:my-0 print:max-w-none print:p-0 print:shadow-none',
          paper === 'a5' ? 'print-a5 max-w-[148mm]' : 'max-w-[210mm]',
        )}
      >
        {body}
      </article>
    </div>
  )
}
