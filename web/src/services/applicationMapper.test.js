/* WEB-08: the mapper reads AL-Core Firestore documents correctly.
   Sample documents follow applications.schema.json; all data is synthetic. */

import { describe, expect, it } from 'vitest'
import { toPipelineRow, toLoanFile, toTimeline } from './applicationMapper'

const USERS = {
  'uid-borrower-01': { displayName: 'Aoife Murphy' },
  'uid-broker-01': { displayName: "Ciarán O'Neill" },
}

// An application the AI has already assessed
const DELIBERATED = {
  applicationId: 'AL-2026-0148',
  borrowerId: 'uid-borrower-01',
  brokerId: 'uid-broker-01',
  status: 'AI_DELIBERATED',
  financialSpecs: {
    grossIncomeMinorUnits: 8600000,
    existingDebtMinorUnits: 25000,
    depositMinorUnits: 3800000,
    requestedTermMonths: 360,
  },
  propertySpecs: { askingPriceMinorUnits: 38000000, berRating: 'B2', county: 'Cork' },
  aiAssessment: {
    recommendation: 'CONDITIONALLY_APPROVE',
    createdAt: '2026-10-08T10:00:00Z',
    valuation: { estimatedValueMinorUnits: 36860000, ltvBps: 9278 },
    affordability: { dtiBps: 2810, loanToIncomeMultiple: 3.98 },
  },
  createdAt: '2026-10-08T09:30:00Z',
}

// A new application: no AI assessment yet, created by the borrower (no broker)
const APPLIED = {
  applicationId: 'AL-2026-0150',
  borrowerId: 'uid-borrower-02',
  brokerId: null,
  status: 'APPLIED',
  financialSpecs: {
    grossIncomeMinorUnits: 7000000,
    existingDebtMinorUnits: 0,
    depositMinorUnits: 3000000,
    requestedTermMonths: 300,
  },
  propertySpecs: { askingPriceMinorUnits: 30000000, berRating: 'UNKNOWN', county: 'Dublin' },
  createdAt: '2026-10-10T08:00:00Z',
}

describe('toPipelineRow', () => {
  it('maps an AI-deliberated application, keeping AL-Core units', () => {
    expect(toPipelineRow(DELIBERATED, USERS)).toEqual({
      id: 'AL-2026-0148',
      status: 'AI_DELIBERATED',
      borrowerId: 'uid-borrower-01',
      borrowerName: 'Aoife Murphy',
      brokerId: 'uid-broker-01',
      brokerName: "Ciarán O'Neill",
      location: 'Co. Cork',
      loanAmountMinorUnits: 34200000, // 380,000 asking − 38,000 deposit (TEMP Q1-LOAN)
      ltvBps: 9278,
      dtiBps: 2810,
      lti: 3.98,
      termMonths: 360,
      aprBps: null, // this sample has no aprBps or repayment from the AI
      monthlyRepaymentMinorUnits: null,
      disposableSurplusMinorUnits: null, // nor a surplus or stress tests (WEB-38)
      aiStressTests: [],
      recommendation: 'CONDITIONALLY_APPROVE',
      riskTier: 'medium',
      submittedAt: '2026-10-08T09:30:00Z',
    })
  })

  it('leaves AI figures empty before the AI has run (D2)', () => {
    const row = toPipelineRow(APPLIED, USERS)
    expect(row.ltvBps).toBeNull()
    expect(row.dtiBps).toBeNull()
    expect(row.lti).toBeNull()
    expect(row.recommendation).toBeNull()
    expect(row.riskTier).toBeNull()
    expect(row.loanAmountMinorUnits).toBe(27000000) // the loan is known from intake
  })

  it('returns null names when profiles cannot be read or there is no broker (Q3)', () => {
    const row = toPipelineRow(APPLIED, USERS)
    expect(row.borrowerName).toBeNull() // uid-borrower-02 not readable
    expect(row.brokerId).toBeNull()
    expect(row.brokerName).toBeNull()
    expect(toPipelineRow(DELIBERATED).borrowerName).toBeNull() // no profiles passed at all
  })

  it('derives the provisional risk tier from the AI recommendation (D3)', () => {
    const withRecommendation = (recommendation) =>
      toPipelineRow({
        ...DELIBERATED,
        aiAssessment: { ...DELIBERATED.aiAssessment, recommendation },
      })
    expect(withRecommendation('APPROVE').riskTier).toBe('low')
    expect(withRecommendation('CONDITIONALLY_APPROVE').riskTier).toBe('medium')
    expect(withRecommendation('DECLINE').riskTier).toBe('high')
  })

  it('accepts a Firestore Timestamp and the document ID from a live read', () => {
    const { applicationId, ...live } = DELIBERATED
    const row = toPipelineRow({
      ...live,
      id: applicationId,
      createdAt: { toDate: () => new Date('2026-10-08T09:30:00Z') },
    })
    expect(row.id).toBe('AL-2026-0148')
    expect(row.submittedAt).toBe('2026-10-08T09:30:00.000Z')
  })

  it('never turns missing inputs into a zero loan amount', () => {
    const noDeposit = { ...APPLIED, financialSpecs: { ...APPLIED.financialSpecs } }
    delete noDeposit.financialSpecs.depositMinorUnits
    expect(toPipelineRow(noDeposit).loanAmountMinorUnits).toBeNull()

    const depositCoversPrice = {
      ...APPLIED,
      financialSpecs: { ...APPLIED.financialSpecs, depositMinorUnits: 30000000 },
    }
    expect(toPipelineRow(depositCoversPrice).loanAmountMinorUnits).toBeNull()
  })

  it('does not change the document it is given', () => {
    const copy = structuredClone(DELIBERATED)
    toPipelineRow(DELIBERATED, USERS)
    expect(DELIBERATED).toEqual(copy)
  })
})

describe('toLoanFile (WEB-26, WEB-30)', () => {
  it('adds the property specification to the pipeline row', () => {
    const file = toLoanFile(DELIBERATED, USERS)
    expect(file).toMatchObject(toPipelineRow(DELIBERATED, USERS))
    expect(file.property).toEqual({
      location: 'Co. Cork',
      propertyType: null,
      bedrooms: null,
      floorAreaSquareMetres: null,
      berRating: 'B2',
    })
  })

  it('reads the optional property fields when AL-Core has them', () => {
    const withDetails = {
      ...APPLIED,
      propertySpecs: {
        ...APPLIED.propertySpecs,
        propertyType: 'Detached house',
        bedrooms: 4,
        floorAreaSquareMetres: 165,
      },
    }
    expect(toLoanFile(withDetails).property).toEqual({
      location: 'Co. Dublin',
      propertyType: 'Detached house',
      bedrooms: 4,
      floorAreaSquareMetres: 165,
      berRating: 'UNKNOWN',
    })
  })
})

describe('toLoanFile collateral and loan structure (WEB-27, WEB-29)', () => {
  it('maps asking price, valuation and AI LTV for an assessed application', () => {
    expect(toLoanFile(DELIBERATED, USERS).collateral).toEqual({
      askingPriceMinorUnits: 38000000,
      valuationMinorUnits: 36860000,
      valuationModelVersion: null,
      isMockValuation: false,
      ltvBps: 9278,
    })
  })

  it('maps the loan structure, leaving AI figures null when the AI did not send them', () => {
    expect(toLoanFile(DELIBERATED, USERS).loanStructure).toEqual({
      purchasePriceMinorUnits: 38000000,
      depositMinorUnits: 3800000,
      loanAmountMinorUnits: 34200000,
      termMonths: 360,
      aprBps: null,
      monthlyRepaymentMinorUnits: null,
    })
  })

  it('has no valuation, LTV, rate or repayment before the AI has run (D10)', () => {
    const file = toLoanFile(APPLIED)
    expect(file.collateral).toMatchObject({
      askingPriceMinorUnits: 30000000,
      valuationMinorUnits: null,
      ltvBps: null,
    })
    expect(file.loanStructure).toMatchObject({ aprBps: null, monthlyRepaymentMinorUnits: null })
  })
})

describe('toLoanFile credit memo (WEB-36)', () => {
  it('maps the memo text with the model version, date and mock flag', () => {
    const withMemo = {
      ...DELIBERATED,
      aiAssessment: {
        ...DELIBERATED.aiAssessment,
        modelVersion: 'mock-0.2',
        isMock: true,
        creditMemo: 'MOCK credit memo. Recommendation: CONDITIONALLY_APPROVE.',
      },
    }
    expect(toLoanFile(withMemo, USERS).creditMemo).toEqual({
      text: 'MOCK credit memo. Recommendation: CONDITIONALLY_APPROVE.',
      modelVersion: 'mock-0.2',
      generatedAt: '2026-10-08T10:00:00Z',
      isMock: true,
    })
  })

  it('has no credit memo before the AI has run, or when the AI sent none', () => {
    expect(toLoanFile(APPLIED).creditMemo).toBeNull()
    expect(toLoanFile(DELIBERATED, USERS).creditMemo).toBeNull()
  })
})

describe('Core contract resolutions (Q1, Q3)', () => {
  it('uses borrowerName on the application document when users cannot be read (Q3)', () => {
    const withName = { ...DELIBERATED, borrowerName: 'Aoife Murphy' }
    expect(toPipelineRow(withName).borrowerName).toBe('Aoife Murphy')
  })

  it('prefers explicit financialSpecs.loanAmountMinorUnits when provided (Q1)', () => {
    const withExplicitLoan = {
      ...APPLIED,
      financialSpecs: { ...APPLIED.financialSpecs, loanAmountMinorUnits: 25500000 },
    }
    expect(toPipelineRow(withExplicitLoan).loanAmountMinorUnits).toBe(25500000)
  })
})

describe('toTimeline (WEB-31)', () => {
  const NAMES = { 'uid-underwriter-01': { displayName: 'Orla Hennessy' } }
  const log = (eventType, createdAt, details = {}) => ({
    applicationId: 'AL-2026-0143',
    eventType,
    actorUid: 'uid-underwriter-01',
    createdAt,
    details,
  })
  const fileOf = (status, extra = {}) => ({
    id: 'AL-2026-0143',
    status,
    submittedAt: '2026-09-02T09:00:00Z',
    aiAssessedAt: '2026-09-02T10:00:00Z',
    ...extra,
  })
  const CLOSED_LOGS = [
    log('LOAN_CLOSED', '2026-11-27T15:00:00Z'),
    log('UNDERWRITER_APPROVED', '2026-09-04T09:00:00Z'),
    log('LOAN_FUNDED', '2026-09-09T11:00:00Z'),
    log('LEDGER_SETTLEMENT_CONFIRMED', '2026-09-04T09:02:00Z'),
  ]
  const types = (events) => events.map((e) => e.type)

  it('lists the events oldest first, starting with "Application submitted"', () => {
    const events = toTimeline(fileOf('CLOSED'), CLOSED_LOGS, NAMES, 'underwriter')

    expect(types(events)).toEqual([
      'APPLICATION_SUBMITTED',
      'AI_ASSESSMENT_CREATED',
      'UNDERWRITER_APPROVED',
      'LEDGER_SETTLEMENT_CONFIRMED',
      'LOAN_FUNDED',
      'LOAN_CLOSED',
    ])
    expect(events[0]).toMatchObject({
      label: 'Application submitted',
      at: '2026-09-02T09:00:00Z',
      actor: null,
    })
  })

  it('uses the AI createdAt until the AI writes its own event (TEMP(AI-AUDIT))', () => {
    const fallback = toTimeline(fileOf('AI_DELIBERATED'), [], NAMES, 'underwriter')
    expect(fallback[1]).toMatchObject({
      type: 'AI_ASSESSMENT_CREATED',
      at: '2026-09-02T10:00:00Z',
      actor: 'AI engine',
    })

    const withLog = toTimeline(
      fileOf('AI_DELIBERATED'),
      [log('AI_ASSESSMENT_CREATED', '2026-09-02T10:05:00Z')],
      NAMES,
      'underwriter',
    )
    expect(withLog.filter((e) => e.type === 'AI_ASSESSMENT_CREATED')).toHaveLength(1)
    expect(withLog[1]).toMatchObject({ at: '2026-09-02T10:05:00Z', actor: 'AI engine' })
  })

  it('shows Funded and Closed without a date when AL-Core has no event for them', () => {
    const approvalOnly = [log('UNDERWRITER_APPROVED', '2026-09-04T09:00:00Z')]
    const events = toTimeline(fileOf('CLOSED'), approvalOnly, NAMES, 'underwriter')

    expect(events.slice(-2)).toEqual([
      expect.objectContaining({ type: 'LOAN_FUNDED', at: null, actor: null }),
      expect.objectContaining({ type: 'LOAN_CLOSED', at: null, actor: null }),
    ])
    expect(types(toTimeline(fileOf('FUNDED'), approvalOnly, NAMES, 'underwriter'))).toContain(
      'LOAN_FUNDED',
    )
    expect(types(toTimeline(fileOf('FUNDED'), approvalOnly, NAMES, 'underwriter'))).not.toContain(
      'LOAN_CLOSED',
    )
  })

  it('shows the rejection reason to an underwriter only', () => {
    const rejection = [
      log('UNDERWRITER_REJECTED', '2026-10-11T10:15:00Z', { reason: 'Low surplus' }),
    ]

    const forOrla = toTimeline(fileOf('REJECTED'), rejection, NAMES, 'underwriter')
    expect(forOrla.at(-1)).toMatchObject({
      label: 'Rejected by underwriter',
      reason: 'Low surplus',
    })

    const forBroker = toTimeline(fileOf('REJECTED'), rejection, NAMES, 'broker')
    expect(forBroker.at(-1)).toMatchObject({ label: 'Rejected by underwriter', reason: null })
  })

  it('shows the underwriter\u2019s name to an underwriter and "Underwriter" to a broker (Q3)', () => {
    const approval = [log('UNDERWRITER_APPROVED', '2026-09-04T09:00:00Z')]

    expect(
      toTimeline(fileOf('UNDERWRITER_APPROVED'), approval, NAMES, 'underwriter').at(-1).actor,
    ).toBe('Orla Hennessy')
    expect(toTimeline(fileOf('UNDERWRITER_APPROVED'), approval, NAMES, 'broker').at(-1).actor).toBe(
      'Underwriter',
    )
    // an underwriter whose profile cannot be read
    expect(
      toTimeline(fileOf('UNDERWRITER_APPROVED'), approval, {}, 'underwriter').at(-1).actor,
    ).toBe('Underwriter')
  })

  it('reads Firestore Timestamps and ignores event types AL-Web does not know', () => {
    const timestamp = { toDate: () => new Date('2026-09-04T09:00:00Z') }
    const events = toTimeline(
      fileOf('UNDERWRITER_APPROVED', { aiAssessedAt: null }),
      [log('UNDERWRITER_APPROVED', timestamp), log('SOMETHING_NEW', '2026-09-05T09:00:00Z')],
      NAMES,
      'underwriter',
    )

    expect(types(events)).toEqual(['APPLICATION_SUBMITTED', 'UNDERWRITER_APPROVED'])
    expect(events[1].at).toBe('2026-09-04T09:00:00.000Z')
  })

  it('returns an empty list when nothing is recorded', () => {
    expect(toTimeline(fileOf('APPLIED', { submittedAt: null, aiAssessedAt: null }))).toEqual([])
  })
})

describe('toLoanFile aiAssessedAt (WEB-31)', () => {
  it('keeps the AI createdAt, or null before the AI has run', () => {
    expect(toLoanFile(DELIBERATED, USERS).aiAssessedAt).toBe('2026-10-08T10:00:00Z')
    expect(toLoanFile(APPLIED, USERS).aiAssessedAt).toBeNull()
  })
})

describe('toPipelineRow AI stress results (WEB-38)', () => {
  it('keeps the AI surplus now and per stress test, and nothing before the AI has run', () => {
    const withStress = {
      ...DELIBERATED,
      aiAssessment: {
        ...DELIBERATED.aiAssessment,
        affordability: {
          disposableSurplusMinorUnits: 34613,
          stressTests: [
            { rateIncreaseBps: 100, aprBps: 450, disposableSurplusMinorUnits: 11672 },
            { rateIncreaseBps: 200, aprBps: 550, disposableSurplusMinorUnits: -12647 },
          ],
        },
      },
    }
    const row = toPipelineRow(withStress)

    expect(row.disposableSurplusMinorUnits).toBe(34613)
    expect(row.aiStressTests).toEqual([
      { rateIncreaseBps: 100, disposableSurplusMinorUnits: 11672 },
      { rateIncreaseBps: 200, disposableSurplusMinorUnits: -12647 },
    ])
    expect(toPipelineRow(APPLIED).aiStressTests).toEqual([])
    expect(toPipelineRow(APPLIED).disposableSurplusMinorUnits).toBeNull()
  })
})

describe('toLoanFile dtiBreakdown (WEB-28)', () => {
  it('takes income, expenses and debt from the application and the rest from the AI', () => {
    const withInputs = {
      ...DELIBERATED,
      financialSpecs: {
        ...DELIBERATED.financialSpecs,
        netMonthlyIncomeMinorUnits: 716666,
        monthlyExpensesMinorUnits: 0,
        existingMonthlyDebtMinorUnits: 25000,
      },
      aiAssessment: {
        ...DELIBERATED.aiAssessment,
        affordability: {
          dtiBps: 2491,
          monthlyRepaymentMinorUnits: 153573,
          disposableSurplusMinorUnits: 538093,
        },
      },
    }

    expect(toLoanFile(withInputs).dtiBreakdown).toEqual({
      netMonthlyIncomeMinorUnits: 716666,
      monthlyRepaymentMinorUnits: 153573,
      existingMonthlyDebtMinorUnits: 25000,
      monthlyExpensesMinorUnits: 0,
      dtiBps: 2491,
      disposableSurplusMinorUnits: 538093,
    })
  })

  it('falls back to existingDebtMinorUnits and leaves unknown values null (legacy, D2)', () => {
    expect(toLoanFile(APPLIED).dtiBreakdown).toEqual({
      netMonthlyIncomeMinorUnits: null, // not recorded on this older application
      monthlyRepaymentMinorUnits: null,
      existingMonthlyDebtMinorUnits: 0,
      monthlyExpensesMinorUnits: null,
      dtiBps: null,
      disposableSurplusMinorUnits: null,
    })
  })
})
