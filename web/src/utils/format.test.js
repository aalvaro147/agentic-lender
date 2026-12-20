/* WEB-08: formatters for AL-Core units (cents, basis points) */

import { describe, expect, it } from 'vitest'
import {
  EMPTY,
  formatBps,
  formatCents,
  formatDate,
  formatDateTime,
  formatMultiple,
  formatPercent,
  formatArea,
  formatSignedCents,
  formatTerm,
} from './format'

describe('formatCents', () => {
  it('turns cents into whole euros', () => {
    expect(formatCents(34200000)).toBe('€342,000')
    expect(formatCents(0)).toBe('€0')
  })

  it('rounds to the nearest euro and keeps the minus sign', () => {
    expect(formatCents(140175)).toBe('€1,402')
    expect(formatCents(-123450)).toBe('-€1,235')
  })
})

describe('formatBps', () => {
  it('shows LTV and DTI with 1 decimal by default', () => {
    expect(formatBps(8247)).toBe('82.5%')
    expect(formatBps(9000)).toBe('90.0%')
  })

  it('can show APR with 2 decimals', () => {
    expect(formatBps(350, 2)).toBe('3.50%')
  })
})

describe('existing formatters still work', () => {
  it('formats percentages, multiples and dates', () => {
    expect(formatPercent(90)).toBe('90.0%')
    expect(formatMultiple(3.98)).toBe('3.98\u00D7')
    expect(formatDate('2026-10-08')).toBe('08 Oct 2026')
  })

  it('formats a full ISO timestamp from AL-Core', () => {
    expect(formatDate('2026-10-08T09:30:00Z')).toBe('08 Oct 2026')
  })
})

describe('formatSignedCents (WEB-27)', () => {
  it('shows a plus or minus sign, and no sign for zero', () => {
    expect(formatSignedCents(1185000)).toBe('+€11,850')
    expect(formatSignedCents(-1185000)).toBe('-€11,850')
    expect(formatSignedCents(0)).toBe('€0')
    expect(formatSignedCents(null)).toBe(EMPTY)
  })
})

describe('formatTerm (WEB-29)', () => {
  it('shows months as years and months', () => {
    expect(formatTerm(360)).toBe('30 years')
    expect(formatTerm(306)).toBe('25 years 6 months')
    expect(formatTerm(13)).toBe('1 year 1 month')
    expect(formatTerm(null)).toBe(EMPTY)
  })
})

describe('formatArea (WEB-30)', () => {
  it('shows floor area in square metres', () => {
    expect(formatArea(110)).toBe('110 m²')
    expect(formatArea(null)).toBe(EMPTY)
  })
})

describe('missing values', () => {
  it('shows a dash instead of crashing or printing 0', () => {
    for (const formatter of [formatCents, formatBps, formatPercent, formatMultiple]) {
      expect(formatter(null)).toBe(EMPTY)
      expect(formatter(undefined)).toBe(EMPTY)
    }
    expect(formatDate(null)).toBe(EMPTY)
    expect(formatDate('not a date')).toBe(EMPTY)
  })
})

describe('formatDateTime (WEB-31)', () => {
  it('shows the date and time in Irish time, summer (UTC+1) and winter (UTC)', () => {
    expect(formatDateTime('2026-10-11T10:15:00Z')).toBe('11 Oct 2026, 11:15')
    expect(formatDateTime('2026-11-27T15:00:00Z')).toBe('27 Nov 2026, 15:00')
  })

  it('shows "\u2014" when the value is missing or not a date', () => {
    expect(formatDateTime(null)).toBe(EMPTY)
    expect(formatDateTime('not a date')).toBe(EMPTY)
  })
})
