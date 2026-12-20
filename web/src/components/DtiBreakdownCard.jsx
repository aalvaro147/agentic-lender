/* Debt-to-income breakdown on the loan file (mock-up screen 03).
   Story: WEB-28 (net monthly income, the proposed repayment and existing debts that
   make up the DTI, plus expenses and what is left).
   Decision D2: the repayment, DTI and surplus are the AI's and show "-" until the AI
   has run; income, expenses and debt come from the application (contract section 4).
   The bar shows each part as a share of net monthly income, with the values as text. */

import { formatBps, formatCents } from '../utils/format'

function Row({ label, value, strong = false }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5">
      <dt className={strong ? 'font-semibold' : 'text-muted'}>{label}</dt>
      <dd className={`tabular-nums ${strong ? 'font-semibold' : ''}`}>{value}</dd>
    </div>
  )
}

const isAmount = (value) => Number.isInteger(value)

// The parts of net monthly income, in the order they are paid
function incomeParts(breakdown) {
  const parts = [
    {
      key: 'repayment',
      label: 'Proposed repayment',
      value: breakdown.monthlyRepaymentMinorUnits,
      colour: 'bg-brand',
    },
    {
      key: 'debt',
      label: 'Existing debts',
      value: breakdown.existingMonthlyDebtMinorUnits,
      colour: 'bg-navy-light',
    },
    {
      key: 'expenses',
      label: 'Living expenses',
      value: breakdown.monthlyExpensesMinorUnits,
      colour: 'bg-slate-400',
    },
    {
      key: 'surplus',
      label: 'Left over',
      value: breakdown.disposableSurplusMinorUnits,
      colour: 'bg-status-approved',
    },
  ]
  return parts.filter((part) => isAmount(part.value) && part.value > 0)
}

export function DtiBreakdownCard({ breakdown }) {
  const income = breakdown.netMonthlyIncomeMinorUnits
  const debt = breakdown.existingMonthlyDebtMinorUnits
  const repayment = breakdown.monthlyRepaymentMinorUnits
  const total = isAmount(repayment) && isAmount(debt) ? repayment + debt : null
  const aiHasRun = breakdown.dtiBps !== null
  // The bar needs the income and the AI's figures; otherwise the list says it all
  const parts = isAmount(income) && income > 0 && aiHasRun ? incomeParts(breakdown) : []

  return (
    <section aria-labelledby="dti-heading" className="rounded-lg border border-line bg-white p-6">
      <h2 id="dti-heading" className="text-xl font-semibold">
        Debt-to-income breakdown
      </h2>
      <p className="mt-1 text-sm text-muted">
        DTI = (proposed repayment + existing debt repayments) / net monthly income
      </p>

      <dl className="mt-4">
        <Row label="Net monthly income (after tax)" value={formatCents(income)} />
        <Row label="Proposed repayment (AI)" value={formatCents(repayment)} />
        <Row label="Existing debt repayments" value={formatCents(debt)} />
        <Row label="Total monthly debt payments" value={formatCents(total)} />
        <Row label="Debt-to-income (AI)" value={formatBps(breakdown.dtiBps)} strong />
        <Row label="Living expenses" value={formatCents(breakdown.monthlyExpensesMinorUnits)} />
        <Row
          label="Disposable surplus (AI)"
          value={formatCents(breakdown.disposableSurplusMinorUnits)}
          strong
        />
      </dl>

      {parts.length > 0 && (
        <figure className="mt-4">
          <figcaption className="text-sm font-medium">Net monthly income, by use</figcaption>
          <div aria-hidden="true" className="mt-2 flex h-3 overflow-hidden rounded-full bg-page">
            {parts.map((part) => (
              <span
                key={part.key}
                className={part.colour}
                style={{ width: `${(part.value / income) * 100}%` }}
              />
            ))}
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
            {parts.map((part) => (
              <li key={part.key} className="flex items-center gap-1.5">
                <span aria-hidden="true" className={`h-2 w-2 rounded-full ${part.colour}`} />
                {part.label}: {formatCents(part.value)} (
                {formatBps(Math.round((part.value / income) * 10000))})
              </li>
            ))}
          </ul>
        </figure>
      )}

      {!aiHasRun && (
        <p className="mt-3 text-xs text-muted">
          The repayment, DTI and surplus appear after the AI assessment.
        </p>
      )}
      {income === null && (
        <p className="mt-3 text-xs text-muted">
          Net monthly income is not recorded on this application, so the DTI cannot be broken down.
        </p>
      )}
    </section>
  )
}
