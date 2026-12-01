/* WEB-40: before/after bars for the stress test */

import { describe, it, expect } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { BeforeAfterBars } from './BeforeAfterBars'

const format = (value) => `${value} units`

function renderBars(items) {
  return render(
    <BeforeAfterBars
      title="Test chart"
      items={items}
      format={format}
      beforeLabel="Now"
      afterLabel="Simulated"
    />,
  )
}

describe('BeforeAfterBars (WEB-40)', () => {
  it('shows a labelled pair of bars with their values as text', () => {
    renderBars([{ id: 'a', label: 'AL-1', before: 50, after: 100 }])

    const chart = screen.getByRole('figure', { name: 'Test chart' })
    const item = within(chart).getByRole('listitem', { name: 'AL-1' })
    expect(within(item).getByText('Now: 50 units')).toBeInTheDocument()
    expect(within(item).getByText('Simulated: 100 units')).toBeInTheDocument()
  })

  it('scales every bar to the largest value in the chart', () => {
    renderBars([
      { id: 'a', label: 'AL-1', before: 50, after: 100 },
      { id: 'b', label: 'AL-2', before: 25, after: 75 },
    ])

    const widths = (testId) => screen.getAllByTestId(testId).map((bar) => bar.style.width)
    expect(widths('bar-before')).toEqual(['50%', '25%'])
    expect(widths('bar-after')).toEqual(['100%', '75%'])
  })

  it('shows an empty bar and a dash for a missing value', () => {
    renderBars([{ id: 'a', label: 'AL-1', before: 40, after: null }])

    expect(screen.getByText('Simulated: \u2014')).toBeInTheDocument()
    expect(screen.getByTestId('bar-after').style.width).toBe('0%')
  })
})
