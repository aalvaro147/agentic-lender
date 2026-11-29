import { describe, it, expect } from 'vitest'
import { isValidValueFall, simulateDownturn, simulateLtvBps, splitPortfolio } from './stressTest'

const row = (id, status, ltvBps) => ({ id, status, ltvBps })

describe('splitPortfolio', () => {
  it('keeps AI-assessed applications that are not closed or rejected', () => {
    const { active, notAssessed, finished } = splitPortfolio([
      row('A', 'AI_DELIBERATED', 8926),
      row('B', 'UNDERWRITER_APPROVED', 8247),
      row('C', 'FUNDED', 7267),
      row('D', 'APPLIED', null),
      row('E', 'CLOSED', 7732),
      row('F', 'REJECTED', 9263),
    ])
    expect(active.map((r) => r.id)).toEqual(['A', 'B', 'C'])
    expect(notAssessed.map((r) => r.id)).toEqual(['D'])
    expect(finished.map((r) => r.id)).toEqual(['E', 'F'])
  })

  it('leaves out an active status that has no AI figures yet', () => {
    const { active, notAssessed } = splitPortfolio([row('A', 'AI_DELIBERATED', null)])
    expect(active).toEqual([])
    expect(notAssessed.map((r) => r.id)).toEqual(['A'])
  })
})

describe('isValidValueFall', () => {
  it('accepts whole percentages from 0 to 50', () => {
    expect([0, 10, 50].every(isValidValueFall)).toBe(true)
  })

  it('rejects negative, too large, decimal and missing values', () => {
    expect([-1, 51, 2.5, NaN, null].some(isValidValueFall)).toBe(false)
  })
})

describe('simulateLtvBps (WEB-39)', () => {
  it('divides the LTV by what is left of the property value', () => {
    expect(simulateLtvBps(8926, 10)).toBe(9918) // 89.26% -> 99.18%
    expect(simulateLtvBps(8000, 20)).toBe(10000) // 80% -> exactly 100%
  })

  it('leaves the LTV unchanged when the value does not fall', () => {
    expect(simulateLtvBps(7267, 0)).toBe(7267)
  })
})

describe('simulateDownturn (WEB-39)', () => {
  const active = [
    row('AL-2026-0148', 'AI_DELIBERATED', 8926), // > 80% to 90%
    row('AL-2026-0147', 'UNDERWRITER_APPROVED', 8247), // > 80% to 90%
    row('AL-2026-0145', 'FUNDED', 7267), // <= 80%
    row('AL-2026-0144', 'AI_DELIBERATED', 9769), // > 90%
  ]

  it('counts the applications that move into a higher LTV band', () => {
    const result = simulateDownturn(active, 10)
    expect(result.movedUpBand).toBe(3)
    expect(result.rows.find((r) => r.id === 'AL-2026-0145')).toMatchObject({
      simulatedLtvBps: 8074,
      movesUpBand: true,
      bandBefore: { id: 'up-to-80' },
      bandAfter: { id: '80-to-90' },
    })
  })

  it('counts negative equity (simulated LTV above 100%) separately from band moves', () => {
    const result = simulateDownturn(active, 10)
    expect(result.negativeEquity).toBe(1)
    expect(result.rows.find((r) => r.id === 'AL-2026-0144')).toMatchObject({
      simulatedLtvBps: 10854,
      movesUpBand: false, // already in the top band
      negativeEquity: true,
    })
  })

  it('reports no moves for a 0% fall', () => {
    const result = simulateDownturn(active, 0)
    expect(result.movedUpBand).toBe(0)
    expect(result.negativeEquity).toBe(0)
  })
})
