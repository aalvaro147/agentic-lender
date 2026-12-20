/* WEB-37 (interest-rate shock), WEB-39 (market downturn), WEB-40 (before/after bars),
   WEB-38 (unaffordable under the shock) and WEB-41 (CSV export) on the stress test page
   (mock mode: 8 applications, 4 in the active portfolio - AL-2026-0148, 0147, 0145, 0144) */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { AuthContext } from '../auth/AuthContext'
import { StressTestPage } from './StressTestPage'
import { downloadCsv } from '../utils/csv'

// WEB-41: the download itself is tested in csv.test.js; here we check what is downloaded
vi.mock('../utils/csv', async (importOriginal) => ({
  ...(await importOriginal()),
  downloadCsv: vi.fn(),
}))

const orla = { uid: 'mock-underwriter-01', role: 'underwriter', displayName: 'Orla Hennessy' }

function renderPage() {
  return render(
    <AuthContext.Provider
      value={{ user: { uid: orla.uid }, profile: orla, role: orla.role, loading: false }}
    >
      <MemoryRouter>
        <StressTestPage />
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

const downturnSection = () => screen.getByRole('region', { name: 'Market downturn' })
const rowFor = (id) =>
  within(downturnSection())
    .getAllByRole('row')
    .find((row) => within(row).queryByText(id))

async function setValueFall(user, value) {
  const input = screen.getByLabelText('Property value fall (%)')
  await user.clear(input)
  if (value !== '') await user.type(input, value)
}

describe('StressTestPage market downturn (WEB-39)', () => {
  it('uses only the active portfolio and says what is left out', () => {
    renderPage()

    expect(screen.getByText('4 applications')).toBeInTheDocument()
    expect(
      screen.getByText(/Not included: 2 not yet assessed by the AI, 2 closed or rejected/),
    ).toBeInTheDocument()
    expect(within(downturnSection()).getAllByRole('row')).toHaveLength(5) // header + 4
  })

  it('shows the simulated LTV per application for the default 10% fall', () => {
    renderPage()

    expect(screen.getByLabelText('Property value fall (%)')).toHaveValue(10)
    const aoife = rowFor('AL-2026-0148')
    expect(within(aoife).getByText('89.3%')).toBeInTheDocument() // AI's LTV
    expect(within(aoife).getByText('99.2%')).toBeInTheDocument() // simulated
    expect(within(aoife).getByText('Higher LTV band')).toBeInTheDocument()
  })

  it('counts band moves and negative equity', () => {
    renderPage()

    const section = downturnSection()
    expect(within(section).getByText('3 of 4')).toBeInTheDocument()
    expect(within(rowFor('AL-2026-0144')).getByText('Negative equity')).toBeInTheDocument()
    expect(within(rowFor('AL-2026-0144')).getByText('108.5%')).toBeInTheDocument()
  })

  it('recalculates when the value fall changes', async () => {
    const user = userEvent.setup()
    renderPage()

    await setValueFall(user, '0')
    expect(within(downturnSection()).getByText('0 of 4')).toBeInTheDocument()
    expect(within(rowFor('AL-2026-0148')).getByText('No band change')).toBeInTheDocument()

    await setValueFall(user, '30')
    // every application is above 100% LTV after a 30% fall
    expect(within(downturnSection()).getAllByText('Negative equity')).toHaveLength(4)
  })

  it('asks for a valid number and hides the results when the input is out of range', async () => {
    const user = userEvent.setup()
    renderPage()

    await setValueFall(user, '60')
    expect(screen.getByLabelText('Property value fall (%)')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('Enter a whole number from 0 to 50.')).toBeInTheDocument()
    expect(within(downturnSection()).queryByRole('table')).not.toBeInTheDocument()
  })

  it('labels the figures as simulated by AL-Web (D13)', () => {
    renderPage()
    expect(within(downturnSection()).getByText(/Simulated in AL-Web \(D13\)/)).toBeInTheDocument()
  })
})

const shockSection = () => screen.getByRole('region', { name: 'Interest-rate shock' })
const shockRowFor = (id) =>
  within(shockSection())
    .getAllByRole('row')
    .find((row) => within(row).queryByText(id))
const moveSlider = (bps) => fireEvent.change(screen.getByRole('slider'), { target: { value: bps } })

describe('StressTestPage interest-rate shock (WEB-37)', () => {
  it('limits the slider to +100 to +300 bps, starting at +200', () => {
    renderPage()

    const slider = screen.getByRole('slider')
    expect(slider).toHaveAttribute('min', '100')
    expect(slider).toHaveAttribute('max', '300')
    expect(slider).toHaveValue('200')
    expect(screen.getByText(/Rate increase/)).toHaveTextContent('Rate increase: +200 bps (2.00%)')
  })

  it('recalculates the repayment of every active application', () => {
    renderPage()

    expect(within(shockSection()).getAllByRole('row')).toHaveLength(5) // header + 4
    const aoife = shockRowFor('AL-2026-0148')
    expect(within(aoife).getByText('3.50%')).toBeInTheDocument() // AI rate
    expect(within(aoife).getByText('5.50%')).toBeInTheDocument() // +200 bps
    expect(within(aoife).getByText('\u20AC1,536')).toBeInTheDocument() // AI repayment
    expect(within(aoife).getByText('\u20AC1,942')).toBeInTheDocument() // simulated
    expect(within(aoife).getByText('+\u20AC406')).toBeInTheDocument()
  })

  it('updates the repayments and the portfolio total when the slider moves', () => {
    renderPage()

    moveSlider(300)
    expect(screen.getByText(/Rate increase/)).toHaveTextContent('Rate increase: +300 bps (3.00%)')
    expect(within(shockRowFor('AL-2026-0148')).getByText('\u20AC2,162')).toBeInTheDocument()
    // 4 active loans: EUR 5,565.62 now, EUR 7,779.12 at +300 bps
    expect(within(shockSection()).getByText(/\+\u20AC2,214 a month/)).toBeInTheDocument()
  })

  it('labels the figures as simulated with the amortisation formula (D13)', () => {
    renderPage()
    expect(
      within(shockSection()).getByText(
        /Simulated in AL-Web \(D13\) with the standard amortisation/,
      ),
    ).toBeInTheDocument()
  })
})

describe('StressTestPage before/after bars (WEB-40)', () => {
  const chartItem = (chartName, id) =>
    within(screen.getByRole('figure', { name: chartName })).getByRole('listitem', { name: id })

  it('compares the repayment now and simulated, and updates with the slider', () => {
    renderPage()
    const repayments = 'Monthly repayment: now and simulated'

    expect(
      within(chartItem(repayments, 'AL-2026-0148')).getByText('Now (AI): \u20AC1,536'),
    ).toBeInTheDocument()
    expect(
      within(chartItem(repayments, 'AL-2026-0148')).getByText('Simulated: \u20AC1,942'),
    ).toBeInTheDocument()

    moveSlider(300)
    expect(
      within(chartItem(repayments, 'AL-2026-0148')).getByText('Simulated: \u20AC2,162'),
    ).toBeInTheDocument()
  })

  it('compares the LTV now and simulated, and updates with the value fall', async () => {
    const user = userEvent.setup()
    renderPage()
    const ltv = 'Loan-to-value: now and simulated'

    expect(
      within(chartItem(ltv, 'AL-2026-0144')).getByText('Simulated: 108.5%'),
    ).toBeInTheDocument()

    await setValueFall(user, '0')
    expect(within(chartItem(ltv, 'AL-2026-0144')).getByText('Simulated: 97.7%')).toBeInTheDocument()
  })
})

describe('StressTestPage unaffordable under the shock (WEB-38)', () => {
  it('counts and marks the applications the AI finds unaffordable at +200 bps', () => {
    renderPage()

    expect(
      within(shockSection()).getByText(/applications become unaffordable at \+200 bps/),
    ).toHaveTextContent('1 of 4 applications become unaffordable at +200 bps')
    const rachel = shockRowFor('AL-2026-0144')
    expect(within(rachel).getByText('Unaffordable')).toBeInTheDocument()
    expect(within(rachel).getByText('-\u20AC126')).toBeInTheDocument() // AI surplus
    expect(within(shockRowFor('AL-2026-0148')).getByText('Affordable')).toBeInTheDocument()
  })

  it('updates with the slider: none at +100, one at +300', () => {
    renderPage()

    moveSlider(100)
    expect(within(shockSection()).getByText(/become unaffordable/)).toHaveTextContent(
      '0 of 4 applications become unaffordable at +100 bps',
    )
    expect(within(shockSection()).queryByText('Unaffordable')).not.toBeInTheDocument()

    moveSlider(300)
    expect(within(shockSection()).getByText(/become unaffordable/)).toHaveTextContent(
      '1 of 4 applications become unaffordable at +300 bps',
    )
  })

  it('explains that the AI result exists only at +100, +200 and +300 bps', () => {
    renderPage()
    moveSlider(225)

    expect(
      within(shockSection()).getByText(/AI stress tests at \+100, \+200, \+300 bps/),
    ).toBeInTheDocument()
    expect(within(shockSection()).queryByText('Unaffordable')).not.toBeInTheDocument()
    expect(within(shockSection()).queryByText('Affordable')).not.toBeInTheDocument()
  })
})

describe('StressTestPage CSV export (WEB-41)', () => {
  beforeEach(() => vi.mocked(downloadCsv).mockClear())

  it('downloads the rate-shock results at the current shock', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.click(
      screen.getByRole('button', { name: 'Download interest-rate shock results as CSV' }),
    )

    expect(downloadCsv).toHaveBeenCalledTimes(1)
    const [fileName, csv] = vi.mocked(downloadCsv).mock.calls[0]
    expect(fileName).toMatch(/^stress-test-rate-shock-200bps-\d{4}-\d{2}-\d{2}\.csv$/)
    const lines = csv.trimEnd().split('\r\n')
    expect(lines).toHaveLength(5) // header + the 4 active applications
    expect(lines.find((line) => line.startsWith('AL-2026-0144'))).toMatch(/,-126\.47,No$/)
  })

  it('downloads the downturn results at the current value fall', async () => {
    const user = userEvent.setup()
    renderPage()
    await setValueFall(user, '20')
    await user.click(
      screen.getByRole('button', { name: 'Download market downturn results as CSV' }),
    )

    const [fileName, csv] = vi.mocked(downloadCsv).mock.calls[0]
    expect(fileName).toMatch(/^stress-test-downturn-20pct-/)
    expect(csv).toContain('AI LTV now (%),Simulated LTV (%)')
    expect(csv.trimEnd().split('\r\n')).toHaveLength(5)
  })

  it('offers no downturn download while the value fall is not valid', async () => {
    const user = userEvent.setup()
    renderPage()
    await setValueFall(user, '60')

    expect(
      screen.queryByRole('button', { name: 'Download market downturn results as CSV' }),
    ).not.toBeInTheDocument()
  })
})
