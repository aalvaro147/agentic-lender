/* WEB-32 to WEB-35: the agent committee built from an aiAssessment */

import { describe, it, expect } from 'vitest'
import { AGENTS, modelLocation, toCommittee } from './committeeMapper'
import mockApplications from '../mocks/applications.json'

const aiOf = (id) => mockApplications.find((a) => a.applicationId === id).aiAssessment

// A minimal assessment with only the fields the AI engine always writes
const BARE = {
  recommendation: 'APPROVE',
  creditMemo: 'Memo text',
  valuation: { estimatedValueMinorUnits: 30000000, ltvBps: 7000, modelVersion: 'avm-0.2' },
  affordability: { monthlyRepaymentMinorUnits: 120000, dtiBps: 2000, stressTests: [] },
}

describe('toCommittee', () => {
  it('returns null before the AI has run', () => {
    expect(toCommittee(null)).toBeNull()
  })

  it('lists the four agents in the order of committeeTrace', () => {
    const committee = toCommittee({
      ...BARE,
      committeeTrace: [
        'AffordabilityAgent',
        'ValuationAgent',
        'MarketSearchAgent',
        'StrategistAgent',
      ],
    })
    expect(committee.agents.map((a) => [a.step, a.id])).toEqual([
      [1, 'AffordabilityAgent'],
      [2, 'ValuationAgent'],
      [3, 'MarketSearchAgent'],
      [4, 'StrategistAgent'],
    ])
  })

  it('keeps the default order and leaves "ran" unknown when there is no trace', () => {
    const committee = toCommittee(BARE)
    expect(committee.agents.map((a) => a.id)).toEqual(AGENTS.map((a) => a.id))
    expect(committee.agents.every((a) => a.ran === null)).toBe(true)
  })

  it("shows each agent's output from the fields it fills in (WEB-32)", () => {
    const [valuation, affordability, , strategist] = toCommittee(aiOf('AL-2026-0148')).agents

    expect(valuation.outputs).toEqual([
      { label: 'Estimated value', value: 38315000, kind: 'cents' },
      { label: 'Loan-to-value', value: 8926, kind: 'bps' },
      { label: 'Valuation model', value: 'mock-0.2', kind: 'text' },
    ])
    expect(affordability.outputs).toContainEqual({
      label: 'Rate stress tests',
      value: '+100 bps, +200 bps, +300 bps',
      kind: 'text',
    })
    expect(strategist.outputs[0]).toEqual({
      label: 'Recommendation',
      value: 'Approve with conditions',
      kind: 'text',
    })
  })

  it('gives the market search agent its sources', () => {
    const market = toCommittee(aiOf('AL-2026-0148')).agents[2]
    expect(market.sources.map((s) => s.title)).toEqual([
      'European Central Bank',
      'Central Bank of Ireland',
    ])
  })

  it('counts the agent verdicts and keeps the rationale (WEB-33)', () => {
    const { decision } = toCommittee(aiOf('AL-2026-0148'))
    expect(decision).toEqual({
      recommendation: 'CONDITIONALLY_APPROVE',
      label: 'Approve with conditions',
      rationale: ['LTV above conditional threshold'],
      verdicts: { pass: 2, flag: 2, fail: 0, of: 4 },
    })
  })

  it('has no verdicts or trails when the AI gives no committee detail (TEMP(AI-COMMITTEE))', () => {
    const committee = toCommittee(BARE)
    expect(committee.decision.verdicts).toBeNull()
    expect(committee.agents.every((a) => a.verdict === null && a.findings.length === 0)).toBe(true)
  })

  it('keeps the ordered decision trail of each agent (WEB-34)', () => {
    const valuation = toCommittee(aiOf('AL-2026-0144')).agents[0]
    expect(valuation.verdict).toBe('FAIL')
    expect(valuation.findings).toEqual([
      'Estimated value EUR 407,400 (mock-0.2)',
      'Asking price EUR 420,000 is 3.1% above the estimate',
      'LTV 97.7% on the lower of asking price and estimate',
      'Above the 90.0% maximum LTV',
    ])
  })

  it('maps each agent to the model that produced its output (WEB-35)', () => {
    const agents = toCommittee(aiOf('AL-2026-0144')).agents
    const model = (id) => agents.find((a) => a.id === id).model

    expect(model('ValuationAgent')).toMatchObject({ model: 'qwen2.5:7b', location: 'local' })
    expect(model('AffordabilityAgent')).toMatchObject({
      model: 'claude-3-5-haiku-latest',
      location: 'cloud',
      fallbackUsed: true,
      errorCount: 1,
    })
    expect(model('MarketSearchAgent')).toEqual({ usesLlm: false })
    expect(toCommittee(BARE).agents[0].model).toBeNull() // not reported
  })
})

describe('modelLocation', () => {
  it('reads local, cloud and rule-based from the provider name', () => {
    expect(modelLocation('ollama_local')).toBe('local')
    expect(modelLocation('cloud_primary')).toBe('cloud')
    expect(modelLocation('cloud_secondary')).toBe('cloud')
    expect(modelLocation('deterministic')).toBe('rules')
    expect(modelLocation('something_else')).toBe('unknown')
    expect(modelLocation(null)).toBeNull()
  })
})
