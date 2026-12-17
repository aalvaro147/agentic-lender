/* WEB-41: stress-test results as CSV (WEB-37/38 rate shock, WEB-39 downturn) */

import { describe, it, expect } from 'vitest'
import { findUnaffordable, simulateDownturn, simulateRateShock } from './stressTest'
import {
  downturnCsv,
  downturnFileName,
  fileDate,
  rateShockCsv,
  rateShockFileName,
} from './stressTestCsv'

const ROW = {
  id: 'AL-2026-0144',
  borrowerName: 'Rachel Kinsella',
  loanAmountMinorUnits: 39800000,
  termMonths: 360,
  aprBps: 350,
  monthlyRepaymentMinorUnits: 178720,
  ltvBps: 9769,
  aiStressTests: [{ rateIncreaseBps: 200, disposableSurplusMinorUnits: -12647 }],
}
const lines = (csv) => csv.trimEnd().split('\r\n')

describe('rateShockCsv', () => {
  it('has one header line and one line per application, with the AI verdict', () => {
    const csv = rateShockCsv(simulateRateShock([ROW], 200), findUnaffordable([ROW], 200), 200)

    expect(lines(csv)).toEqual([
      'Application ID,Borrower,Rate increase (bps),Loan principal (EUR),Term (months),' +
        'AI rate now (%),Simulated rate (%),AI repayment now (EUR),Simulated repayment (EUR),' +
        'Simulated change a month (EUR),AI surplus after shock (EUR),AI affordable after shock',
      'AL-2026-0144,Rachel Kinsella,200,398000.00,360,3.50,5.50,1787.20,2259.80,472.60,-126.47,No',
    ])
  })

  it('leaves the AI columns empty between the AI levels', () => {
    const csv = rateShockCsv(simulateRateShock([ROW], 225), findUnaffordable([ROW], 225), 225)
    expect(lines(csv)[1]).toMatch(/^AL-2026-0144,Rachel Kinsella,225,.*,,$/)
  })
})

describe('downturnCsv', () => {
  it('has the simulated LTV, bands and effect in words', () => {
    const csv = downturnCsv(simulateDownturn([ROW], 10), 10)

    expect(lines(csv)).toEqual([
      'Application ID,Borrower,Value fall (%),AI LTV now (%),Simulated LTV (%),Band now,' +
        'Simulated band,Effect',
      'AL-2026-0144,Rachel Kinsella,10,97.69,108.54,> 90%,> 90%,Negative equity',
    ])
  })
})

describe('file names', () => {
  const date = new Date(2026, 11, 17) // 17 Dec 2026, local time

  it('say which simulation, which input and which day', () => {
    expect(fileDate(date)).toBe('2026-12-17')
    expect(rateShockFileName(200, date)).toBe('stress-test-rate-shock-200bps-2026-12-17.csv')
    expect(downturnFileName(10, date)).toBe('stress-test-downturn-10pct-2026-12-17.csv')
  })
})
