/* WEB-26 / WEB-30 / WEB-31 / WEB-28: loan file page */

import { describe, it, expect } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { AuthContext } from '../auth/AuthContext'
import { LoanFilePage } from './LoanFilePage'

const orla = { uid: 'mock-underwriter-01', role: 'underwriter', displayName: 'Orla Hennessy' }
const ciaran = { uid: 'mock-broker-01', role: 'broker', displayName: "Ciarán O'Neill" }

function openAs(profile, applicationId) {
  return render(
    <AuthContext.Provider
      value={{ user: { uid: profile.uid }, profile, role: profile.role, loading: false }}
    >
      <MemoryRouter initialEntries={[`/applications/${applicationId}`]}>
        <Routes>
          <Route path="/applications/:id" element={<LoanFilePage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

describe('LoanFilePage', () => {
  it('shows the borrower summary and headline figures to an underwriter (WEB-26)', async () => {
    openAs(orla, 'AL-2026-0148')

    expect(await screen.findByRole('heading', { name: 'Aoife Murphy' })).toBeInTheDocument()
    expect(screen.getByText('AI Deliberated')).toBeInTheDocument()
    expect(screen.getByText('Medium risk')).toBeInTheDocument()
    expect(screen.getByText(/Broker: Ciarán O'Neill/)).toBeInTheDocument()
    expect(screen.getByText(/Submitted 08 Oct 2026/)).toBeInTheDocument()
    const figures = screen.getByRole('region', { name: 'Headline figures' })
    expect(within(figures).getByText('€342,000')).toBeInTheDocument()
    expect(within(figures).getByText('89.3%')).toBeInTheDocument()
    expect(within(figures).getByText('3.98×')).toBeInTheDocument()
    expect(within(figures).getByText('24.9%')).toBeInTheDocument()
  })

  it('shows the property specification (WEB-30)', async () => {
    openAs(orla, 'AL-2026-0148')
    const property = await screen.findByRole('region', { name: 'Property' })

    expect(within(property).getByText('Co. Cork')).toBeInTheDocument()
    expect(within(property).getByText('Semi-detached house')).toBeInTheDocument()
    expect(within(property).getByText('3')).toBeInTheDocument()
    expect(within(property).getByText('110 m²')).toBeInTheDocument()
    expect(within(property).getByText('B2')).toBeInTheDocument()
  })

  it('has no placeholders left: every section is built (D7, WEB-28)', async () => {
    openAs(orla, 'AL-2026-0148')
    await screen.findByRole('heading', { name: 'Aoife Murphy' })

    expect(screen.queryByText(/^Coming in WEB-/)).not.toBeInTheDocument()
  })

  it('shows "—" and "Waiting for AI assessment" before the AI has run (D2)', async () => {
    openAs(orla, 'AL-2026-0146')
    await screen.findByRole('heading', { name: 'Sinéad & Mark Brennan' })

    expect(screen.getAllByText('Waiting for AI assessment')).toHaveLength(3)
    expect(screen.queryByText(/risk$/)).not.toBeInTheDocument()
  })

  it('shows a broker their own client without the broker line, linking back to "My clients"', async () => {
    openAs(ciaran, 'AL-2026-0148')

    expect(await screen.findByRole('heading', { name: 'Aoife Murphy' })).toBeInTheDocument()
    expect(screen.queryByText(/Broker:/)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'My clients' })).toHaveAttribute('href', '/pipeline')
  })

  it('treats another broker’s application exactly like an unknown ID (WEB-15, D5)', async () => {
    openAs(ciaran, 'AL-2026-0147') // Emma's client

    expect(
      await screen.findByRole('heading', { name: 'Application not found' }),
    ).toBeInTheDocument()
    expect(screen.queryByText('Tomasz Nowak')).not.toBeInTheDocument()
  })

  it('shows "Application not found" for an unknown ID (WEB-26)', async () => {
    openAs(orla, 'AL-2026-9999')

    expect(
      await screen.findByRole('heading', { name: 'Application not found' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to pipeline' })).toHaveAttribute(
      'href',
      '/pipeline',
    )
  })

  it('shows the collateral and loan structure cards instead of placeholders (WEB-27, WEB-29)', async () => {
    openAs(orla, 'AL-2026-0148')

    const collateral = await screen.findByRole('region', { name: 'Collateral assessment' })
    expect(within(collateral).getByText('Asking price 3.1% above valuation')).toBeInTheDocument()
    const loan = screen.getByRole('region', { name: 'Loan structure' })
    expect(within(loan).getByText('€53,000 (13.4%)')).toBeInTheDocument()
    expect(screen.queryByText('Coming in WEB-27')).not.toBeInTheDocument()
    expect(screen.queryByText('Coming in WEB-29')).not.toBeInTheDocument()
  })

  it('shows the asking price but no valuation before the AI has run (D10)', async () => {
    openAs(orla, 'AL-2026-0146')

    const collateral = await screen.findByRole('region', { name: 'Collateral assessment' })
    expect(within(collateral).getByText('€525,000')).toBeInTheDocument()
    expect(within(collateral).getByText('Valuation pending AI assessment.')).toBeInTheDocument()
  })

  it('links to the AI audit console for the same application (WEB-36)', async () => {
    openAs(orla, 'AL-2026-0148')
    await screen.findByRole('heading', { name: 'Aoife Murphy' })

    expect(screen.getByRole('link', { name: 'Open AI audit console' })).toHaveAttribute(
      'href',
      '/applications/AL-2026-0148/audit',
    )
  })
})

describe('LoanFilePage timeline (WEB-31)', () => {
  // The text of each timeline event, oldest first
  async function timelineOf() {
    const timeline = await screen.findByRole('region', { name: 'Timeline' })
    const list = await within(timeline).findByRole('list')
    return within(list)
      .getAllByRole('listitem')
      .map((item) => item.textContent)
  }

  it('shows every event of a closed loan to an underwriter, with names', async () => {
    openAs(orla, 'AL-2026-0143')
    const items = await timelineOf()

    expect(items).toHaveLength(6)
    expect(items[0]).toBe('Application submitted02 Sept 2026, 10:00 \u00B7 \u2014')
    expect(items[1]).toContain('AI assessment completed')
    expect(items[1]).toContain('AI engine')
    expect(items[2]).toContain('Approved by underwriter')
    expect(items[2]).toContain('Orla Hennessy')
    expect(items[4]).toContain('Loan funded')
    expect(items[5]).toBe('Loan closed27 Nov 2026, 15:00 \u00B7 Orla Hennessy')
  })

  it('shows the rejection reason to an underwriter', async () => {
    openAs(orla, 'AL-2026-0149')
    const items = await timelineOf()

    expect(items.at(-1)).toContain('Rejected by underwriter')
    expect(items.at(-1)).toContain('Reason: Disposable surplus is negative')
  })

  it('shows a broker "Underwriter" instead of names, and no rejection reason', async () => {
    openAs(ciaran, 'AL-2026-0145') // Ciaran's funded client
    const items = await timelineOf()

    expect(items.at(-1)).toContain('Loan funded')
    expect(items.join(' ')).toContain('Underwriter')
    expect(items.join(' ')).not.toContain('Orla Hennessy')
    expect(screen.queryByText(/^Reason:/)).not.toBeInTheDocument()
  })

  it('shows only "Application submitted" before anyone has acted', async () => {
    openAs(orla, 'AL-2026-0146')
    const items = await timelineOf()

    expect(items).toHaveLength(1)
    expect(items[0]).toContain('Application submitted')
  })
})

describe('LoanFilePage debt-to-income breakdown (WEB-28)', () => {
  const breakdown = () => screen.findByRole('region', { name: 'Debt-to-income breakdown' })
  const valueOf = (section, label) => within(section).getByText(label).nextElementSibling

  it('shows what makes up the DTI for an assessed application', async () => {
    openAs(orla, 'AL-2026-0148')
    const section = await breakdown()

    expect(valueOf(section, 'Net monthly income (after tax)')).toHaveTextContent('\u20AC7,167')
    expect(valueOf(section, 'Proposed repayment (AI)')).toHaveTextContent('\u20AC1,536')
    expect(valueOf(section, 'Existing debt repayments')).toHaveTextContent('\u20AC250')
    expect(valueOf(section, 'Total monthly debt payments')).toHaveTextContent('\u20AC1,786')
    expect(valueOf(section, 'Debt-to-income (AI)')).toHaveTextContent('24.9%')
    expect(valueOf(section, 'Disposable surplus (AI)')).toHaveTextContent('\u20AC5,381')
    expect(within(section).getByText('Net monthly income, by use')).toBeInTheDocument()
  })

  it('shows the application figures but waits for the AI before it has run (D2)', async () => {
    openAs(orla, 'AL-2026-0146')
    const section = await breakdown()

    expect(valueOf(section, 'Net monthly income (after tax)')).toHaveTextContent('\u20AC7,400')
    expect(valueOf(section, 'Living expenses')).toHaveTextContent('\u20AC2,300')
    expect(valueOf(section, 'Debt-to-income (AI)')).toHaveTextContent('\u2014')
    expect(
      within(section).getByText('The repayment, DTI and surplus appear after the AI assessment.'),
    ).toBeInTheDocument()
    expect(within(section).queryByText('Net monthly income, by use')).not.toBeInTheDocument()
  })
})
