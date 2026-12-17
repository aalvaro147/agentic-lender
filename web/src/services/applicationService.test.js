import { describe, it, expect, vi } from 'vitest'
import { subscribeApplications, getApplication, getApplicationEvents } from './applicationService'

// Profiles as AL-Core stores them: a broker is identified by their uid (no brokerId field)
const orla = { uid: 'mock-underwriter-01', role: 'underwriter' }
const ciaran = { uid: 'mock-broker-01', role: 'broker' }
const emma = { uid: 'mock-broker-02', role: 'broker' }

// The rows a profile receives from subscribeApplications (mock mode sends them once)
const getApplications = (profile) =>
  new Promise((resolve) => subscribeApplications(profile, resolve))

describe('subscribeApplications in mock mode', () => {
  it('returns every application to an underwriter', async () => {
    const apps = await getApplications(orla)
    expect(apps).toHaveLength(8)
  })

  it('returns only Ciarán’s own clients to Ciarán', async () => {
    const apps = await getApplications(ciaran)
    expect(apps).toHaveLength(3)
    expect(apps.every((a) => a.brokerId === 'mock-broker-01')).toBe(true)
  })

  it('never returns another broker’s clients', async () => {
    const apps = await getApplications(emma)
    expect(apps.map((a) => a.borrowerName)).not.toContain('Aoife Murphy') // Ciarán's client
    expect(apps.every((a) => a.brokerId === 'mock-broker-02')).toBe(true)
  })

  it('returns pipeline rows built by the mapper, not raw Firestore documents', async () => {
    const [aoife] = (await getApplications(ciaran)).filter((a) => a.id === 'AL-2026-0148')
    expect(aoife).toMatchObject({
      borrowerName: 'Aoife Murphy',
      brokerName: "Ciarán O'Neill",
      status: 'AI_DELIBERATED',
      loanAmountMinorUnits: 34200000,
    })
    expect(aoife).not.toHaveProperty('financialSpecs')
  })

  it('sends the rows once and returns a stop function (WEB-24)', () => {
    const onRows = vi.fn()
    const stop = subscribeApplications(orla, onRows, vi.fn())
    expect(onRows).toHaveBeenCalledTimes(1)
    expect(typeof stop).toBe('function')
    expect(() => stop()).not.toThrow()
  })
})

describe('getApplication (WEB-26)', () => {
  it('returns the loan file of an application the user may open', async () => {
    const file = await getApplication(ciaran, 'AL-2026-0148')
    expect(file).toMatchObject({ id: 'AL-2026-0148', borrowerName: 'Aoife Murphy' })
    expect(file.property).toMatchObject({ location: 'Co. Cork', berRating: 'B2' })
  })

  it('lets an underwriter open any application', async () => {
    expect(await getApplication(orla, 'AL-2026-0147')).not.toBeNull()
  })

  it('returns null for another broker’s application, the same as an unknown ID (D5)', async () => {
    expect(await getApplication(ciaran, 'AL-2026-0147')).toBeNull() // Emma's client
    expect(await getApplication(ciaran, 'AL-2026-9999')).toBeNull()
  })
})

describe('getApplicationEvents in mock mode (WEB-31)', () => {
  it('returns only the events of the given application, oldest first', async () => {
    const file = await getApplication(orla, 'AL-2026-0143')
    const events = await getApplicationEvents(orla, file)

    expect(events.map((e) => e.label)).toEqual([
      'Application submitted',
      'AI assessment completed',
      'Approved by underwriter',
      'Settlement recorded on-chain',
      'Loan funded',
      'Loan closed',
    ])
  })

  it('returns only "Application submitted" for an application nobody has acted on', async () => {
    const file = await getApplication(ciaran, 'AL-2026-0142')
    const events = await getApplicationEvents(ciaran, file)
    expect(events.map((e) => e.label)).toEqual(['Application submitted'])
  })
})
