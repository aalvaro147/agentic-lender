/* Macro stress test (E5). Pure functions, no React.
   Stories: WEB-39 (market downturn: property value fall -> simulated LTV).
   Decision D13: stress-test figures are what-if simulations calculated in AL-Web and are
   always labelled "simulated"; the official ratios still come from the AI (D2, D8). */

import { LTV_BANDS, getLtvBand } from './pipelineFilters'

// Active portfolio: assessed by the AI and not finished (closed or rejected)
export const ACTIVE_STATUSES = ['AI_DELIBERATED', 'UNDERWRITER_APPROVED', 'FUNDED']
const FINISHED_STATUSES = ['CLOSED', 'REJECTED']

export const MAX_VALUE_FALL_PERCENT = 50
export const NEGATIVE_EQUITY_BPS = 10000 // LTV above 100%: the loan is larger than the value

// Splits pipeline rows into the active portfolio and the applications left out, with why
export function splitPortfolio(rows) {
  const active = []
  const notAssessed = []
  const finished = []
  for (const row of rows) {
    if (FINISHED_STATUSES.includes(row.status)) finished.push(row)
    else if (ACTIVE_STATUSES.includes(row.status) && row.ltvBps !== null) active.push(row)
    else notAssessed.push(row) // APPLIED, or an active status without AI figures
  }
  return { active, notAssessed, finished }
}

// A whole number of percent from 0 to MAX_VALUE_FALL_PERCENT
export function isValidValueFall(percent) {
  return Number.isInteger(percent) && percent >= 0 && percent <= MAX_VALUE_FALL_PERCENT
}

// LTV = loan / property value, so when the value falls by p%, LTV becomes LTV / (1 - p%).
// Needs no loan amount (Q1). Example: 8926 bps with a 10% fall -> 9918 bps (99.2%).
export function simulateLtvBps(ltvBps, valueFallPercent) {
  return Math.round((ltvBps * 100) / (100 - valueFallPercent))
}

const bandIndex = (ltvBps) => LTV_BANDS.indexOf(getLtvBand(ltvBps))

// WEB-39: simulated LTV for every active application and the summary counts
export function simulateDownturn(activeRows, valueFallPercent) {
  const rows = activeRows.map((row) => {
    const simulatedLtvBps = simulateLtvBps(row.ltvBps, valueFallPercent)
    return {
      ...row,
      simulatedLtvBps,
      bandBefore: getLtvBand(row.ltvBps),
      bandAfter: getLtvBand(simulatedLtvBps),
      movesUpBand: bandIndex(simulatedLtvBps) > bandIndex(row.ltvBps),
      negativeEquity: simulatedLtvBps > NEGATIVE_EQUITY_BPS,
    }
  })
  return {
    rows,
    movedUpBand: rows.filter((row) => row.movesUpBand).length,
    negativeEquity: rows.filter((row) => row.negativeEquity).length,
  }
}
