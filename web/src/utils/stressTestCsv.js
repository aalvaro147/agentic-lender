/* WEB-41: the stress-test results as CSV, one file per simulation, with the same rows
   as the tables on the page. Column names say which figures are the AI's and which are
   simulated in AL-Web (D13). Missing values are empty cells, never 0. */

import { csvEuros, csvPercent, csvText, toCsv } from './csv'
import { downturnEffect } from './stressTest'

// WEB-38: "Yes" / "No", or an empty cell when the AI has no result for this shock
const affordableText = (row) =>
  row === undefined || row.unaffordable === null ? null : row.unaffordable ? 'No' : 'Yes'

// "2026-12-17": the local date, for file names
export function fileDate(date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

// WEB-37 + WEB-38: rate-shock rows (from simulateRateShock) and, at the AI's levels,
// the AI's surplus and affordability (from findUnaffordable; null between levels)
export function rateShockCsv(rateShock, unaffordable, shockBps) {
  const affordability = new Map((unaffordable?.rows ?? []).map((row) => [row.id, row]))
  const header = [
    'Application ID',
    'Borrower',
    'Rate increase (bps)',
    'Loan principal (EUR)',
    'Term (months)',
    'AI rate now (%)',
    'Simulated rate (%)',
    'AI repayment now (EUR)',
    'Simulated repayment (EUR)',
    'Simulated change a month (EUR)',
    'AI surplus after shock (EUR)',
    'AI affordable after shock',
  ]
  const rows = rateShock.rows.map((row) => {
    const ai = affordability.get(row.id)
    return [
      row.id,
      csvText(row.borrowerName),
      shockBps,
      csvEuros(row.loanAmountMinorUnits),
      row.termMonths,
      csvPercent(row.aprBps),
      csvPercent(row.stressedAprBps),
      csvEuros(row.monthlyRepaymentMinorUnits),
      csvEuros(row.simulatedRepaymentMinorUnits),
      csvEuros(row.changeMinorUnits),
      csvEuros(ai?.stressedSurplusMinorUnits ?? null),
      affordableText(ai),
    ]
  })
  return toCsv([header, ...rows])
}

// WEB-39: market-downturn rows (from simulateDownturn)
export function downturnCsv(downturn, valueFallPercent) {
  const header = [
    'Application ID',
    'Borrower',
    'Value fall (%)',
    'AI LTV now (%)',
    'Simulated LTV (%)',
    'Band now',
    'Simulated band',
    'Effect',
  ]
  const rows = downturn.rows.map((row) => [
    row.id,
    csvText(row.borrowerName),
    valueFallPercent,
    csvPercent(row.ltvBps),
    csvPercent(row.simulatedLtvBps),
    row.bandBefore.label,
    row.bandAfter.label,
    downturnEffect(row),
  ])
  return toCsv([header, ...rows])
}

export const rateShockFileName = (shockBps, date) =>
  `stress-test-rate-shock-${shockBps}bps-${fileDate(date)}.csv`
export const downturnFileName = (valueFallPercent, date) =>
  `stress-test-downturn-${valueFallPercent}pct-${fileDate(date)}.csv`
