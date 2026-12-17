/*  Macro stress test (E5). Pure functions, no React.
    Stories: WEB-39 (market downturn: property value fall -> simulated LTV),
    WEB-37 (interest-rate shock: +100 to +300 bps -> simulated monthly repayment),
    WEB-38 (applications that become unaffordable under the shock, from the AI).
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

// WEB-39: what happens to one application, in words (never shown by colour alone).
// Used by the page and by the CSV export (WEB-41).
export function downturnEffect(row) {
  if (row.negativeEquity) return 'Negative equity'
  if (row.movesUpBand) return 'Higher LTV band'
  return 'No band change'
}

/* ----------------------- INTEREST-RATE SHOCK (WEB-37) ----------------------- */

export const RATE_SHOCK = { minBps: 100, maxBps: 300, stepBps: 25, defaultBps: 200 }

// Standard amortisation formula: M = P x r / (1 - (1 + r)^-n), r = APR / 12, n = months.
// Cents in, cents out (rounded). Returns null when an input is missing.
// Matches the AI engine's own repayments and stress tests (see stressTest.test.js).
export function monthlyRepaymentMinorUnits(principalMinorUnits, aprBps, termMonths) {
  if (!Number.isInteger(principalMinorUnits) || principalMinorUnits <= 0) return null
  if (!Number.isInteger(termMonths) || termMonths <= 0) return null
  if (!Number.isInteger(aprBps) || aprBps < 0) return null
  const monthlyRate = aprBps / 10000 / 12
  if (monthlyRate === 0) return Math.round(principalMinorUnits / termMonths)
  return Math.round((principalMinorUnits * monthlyRate) / (1 - (1 + monthlyRate) ** -termMonths))
}

// WEB-37: the repayment of every active application at its AI rate + shockBps.
// "Now" is the AI's repayment; the change is simulated minus now.
// loanAmountMinorUnits comes from the requested principal, with a legacy fallback in the mapper.
export function simulateRateShock(activeRows, shockBps) {
  const rows = activeRows.map((row) => {
    const stressedAprBps = Number.isInteger(row.aprBps) ? row.aprBps + shockBps : null
    const simulated = monthlyRepaymentMinorUnits(
      row.loanAmountMinorUnits,
      stressedAprBps,
      row.termMonths,
    )
    const now = row.monthlyRepaymentMinorUnits
    return {
      ...row,
      stressedAprBps,
      simulatedRepaymentMinorUnits: simulated,
      changeMinorUnits: simulated !== null && Number.isInteger(now) ? simulated - now : null,
    }
  })
  const complete = rows.filter((row) => row.changeMinorUnits !== null)
  const sum = (key) => complete.reduce((total, row) => total + row[key], 0)
  return {
    rows,
    totalNowMinorUnits: sum('monthlyRepaymentMinorUnits'),
    totalSimulatedMinorUnits: sum('simulatedRepaymentMinorUnits'),
    missingInputs: rows.length - complete.length,
  }
}

/* ----------------------- UNAFFORDABLE UNDER THE SHOCK (WEB-38) ----------------------- */

// The rate increases the AI engine runs its own stress tests at
export const AI_STRESS_LEVELS_BPS = [100, 200, 300]

export const isAiStressLevel = (shockBps) => AI_STRESS_LEVELS_BPS.includes(shockBps)

// WEB-38: which active applications become unaffordable at shockBps.
// Contract section 5: "unaffordable" = a negative disposableSurplusMinorUnits in the
// AI's stress test for that shock; zero is break-even, not unaffordable. This is the
// AI's own result, not an AL-Web simulation, so it exists only at the AI's levels:
// at any other shock this returns null.
export function findUnaffordable(activeRows, shockBps) {
  if (!isAiStressLevel(shockBps)) return null
  const rows = activeRows.map((row) => {
    const test = row.aiStressTests?.find((t) => t.rateIncreaseBps === shockBps)
    const surplus = test?.disposableSurplusMinorUnits
    const stressedSurplusMinorUnits = Number.isInteger(surplus) ? surplus : null
    return {
      ...row,
      stressedSurplusMinorUnits,
      unaffordable: stressedSurplusMinorUnits === null ? null : stressedSurplusMinorUnits < 0,
    }
  })
  return {
    rows,
    unaffordable: rows.filter((row) => row.unaffordable === true).length,
    noAiResult: rows.filter((row) => row.unaffordable === null).length,
  }
}
