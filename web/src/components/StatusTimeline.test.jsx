/* WEB-31: the timeline card's states and event lines (WEB-52 states) */

import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { StatusTimeline } from './StatusTimeline'

const event = (overrides) => ({
  type: 'UNDERWRITER_APPROVED',
  label: 'Approved by underwriter',
  at: '2026-09-04T09:00:00Z',
  actor: 'Orla Hennessy',
  reason: null,
  ...overrides,
})

describe('StatusTimeline', () => {
  it('shows a loading message', () => {
    render(<StatusTimeline loading events={[]} error="" />)
    expect(screen.getByRole('status')).toHaveTextContent('Loading timeline')
  })

  it('shows an error message', () => {
    render(<StatusTimeline loading={false} events={[]} error="Could not load the timeline." />)
    expect(screen.getByRole('alert')).toHaveTextContent('Could not load the timeline.')
  })

  it('shows "No events recorded yet" when there are no events', () => {
    render(<StatusTimeline loading={false} events={[]} error="" />)
    expect(screen.getByText('No events recorded yet')).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
  })

  it('shows the event name, date and time, and actor', () => {
    render(<StatusTimeline loading={false} events={[event()]} error="" />)

    expect(screen.getByText('Approved by underwriter')).toBeInTheDocument()
    const time = screen.getByText('04 Sept 2026, 10:00')
    expect(time).toHaveAttribute('datetime', '2026-09-04T09:00:00Z')
    expect(screen.getByText(/Orla Hennessy/)).toBeInTheDocument()
  })

  it('shows "Date not recorded" and "\u2014" when AL-Core has no date or actor', () => {
    const funded = event({ type: 'LOAN_FUNDED', label: 'Loan funded', at: null, actor: null })
    render(<StatusTimeline loading={false} events={[funded]} error="" />)

    const line = screen.getByText(/Date not recorded/)
    expect(line).toHaveTextContent('Date not recorded \u00B7 \u2014')
    expect(screen.queryByRole('time')).not.toBeInTheDocument()
  })

  it('shows a reason only when the event has one', () => {
    const rejected = event({
      type: 'UNDERWRITER_REJECTED',
      label: 'Rejected by underwriter',
      reason: 'Low surplus',
    })
    render(<StatusTimeline loading={false} events={[rejected]} error="" />)
    expect(screen.getByText('Reason: Low surplus')).toBeInTheDocument()
  })
})
