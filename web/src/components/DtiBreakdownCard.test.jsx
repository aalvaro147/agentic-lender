/* WEB-28: debt-to-income breakdown card */

import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { DtiBreakdownCard } from './DtiBreakdownCard'

const ASSESSED = {
  netMonthlyIncomeMinorUnits: 658333,
  monthlyRepaymentMinorUnits: 178720,
  existingMonthlyDebtMinorUnits: 60000,
  monthlyExpensesMinorUnits: 385000,
  dtiBps: 3626,
  disposableSurplusMinorUnits: 34613,
}
const valueOf = (label) => screen.getByText(label).nextElementSibling

describe('DtiBreakdownCard', () => {
  it('lists income, repayment, debts, their total, the DTI and the surplus', () => {
    render(<DtiBreakdownCard breakdown={ASSESSED} />)

    expect(valueOf('Net monthly income (after tax)')).toHaveTextContent('\u20AC6,583')
    expect(valueOf('Proposed repayment (AI)')).toHaveTextContent('\u20AC1,787')
    expect(valueOf('Existing debt repayments')).toHaveTextContent('\u20AC600')
    expect(valueOf('Total monthly debt payments')).toHaveTextContent('\u20AC2,387')
    expect(valueOf('Debt-to-income (AI)')).toHaveTextContent('36.3%')
    expect(valueOf('Living expenses')).toHaveTextContent('\u20AC3,850')
    expect(valueOf('Disposable surplus (AI)')).toHaveTextContent('\u20AC346')
  })

  it('states the DTI formula', () => {
    render(<DtiBreakdownCard breakdown={ASSESSED} />)
    expect(
      screen.getByText(
        'DTI = (proposed repayment + existing debt repayments) / net monthly income',
      ),
    ).toBeInTheDocument()
  })

  it('shows each use of income as a share, in words as well as in the bar', () => {
    render(<DtiBreakdownCard breakdown={ASSESSED} />)

    expect(screen.getByText('Proposed repayment: \u20AC1,787 (27.1%)')).toBeInTheDocument()
    expect(screen.getByText('Existing debts: \u20AC600 (9.1%)')).toBeInTheDocument()
    expect(screen.getByText('Living expenses: \u20AC3,850 (58.5%)')).toBeInTheDocument()
    expect(screen.getByText('Left over: \u20AC346 (5.3%)')).toBeInTheDocument()
  })

  it('waits for the AI: dashes, a note and no bar (D2)', () => {
    const beforeAi = {
      ...ASSESSED,
      monthlyRepaymentMinorUnits: null,
      dtiBps: null,
      disposableSurplusMinorUnits: null,
    }
    render(<DtiBreakdownCard breakdown={beforeAi} />)

    expect(valueOf('Debt-to-income (AI)')).toHaveTextContent('\u2014')
    expect(valueOf('Total monthly debt payments')).toHaveTextContent('\u2014')
    expect(
      screen.getByText('The repayment, DTI and surplus appear after the AI assessment.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Net monthly income, by use')).not.toBeInTheDocument()
  })

  it('says when net monthly income is not recorded (older applications)', () => {
    render(<DtiBreakdownCard breakdown={{ ...ASSESSED, netMonthlyIncomeMinorUnits: null }} />)

    expect(valueOf('Net monthly income (after tax)')).toHaveTextContent('\u2014')
    expect(screen.getByText(/Net monthly income is not recorded/)).toBeInTheDocument()
    expect(screen.queryByText('Net monthly income, by use')).not.toBeInTheDocument()
  })
})
