/* WEB-32 to WEB-35: the agent committee card */

import { describe, it, expect } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AgentCommittee } from './AgentCommittee'
import { toCommittee } from '../services/committeeMapper'
import mockApplications from '../mocks/applications.json'

const committeeOf = (id) =>
  toCommittee(mockApplications.find((a) => a.applicationId === id).aiAssessment)
const agentCard = (name) => screen.getByRole('article', { name: new RegExp(name) })

describe('AgentCommittee', () => {
  it('shows the final decision, the verdict count and the reasons (WEB-33)', () => {
    render(<AgentCommittee committee={committeeOf('AL-2026-0144')} />)
    const decision = screen.getByRole('group', { name: 'Committee decision' })

    expect(within(decision).getByText('Decline')).toBeInTheDocument()
    expect(
      within(decision).getByText('Agent verdicts: 1 pass, 0 flag, 3 fail (of 4 agents).'),
    ).toBeInTheDocument()
    expect(within(decision).getByText('loan-to-income 5.04x exceeds cap')).toBeInTheDocument()
    expect(
      within(decision).getByText(/the underwriter makes the credit decision/),
    ).toBeInTheDocument()
  })

  it('lists the four agents in run order, each with its verdict in words (WEB-32)', () => {
    render(<AgentCommittee committee={committeeOf('AL-2026-0148')} />)

    const agents = within(screen.getByRole('list', { name: 'Agents' })).getAllByRole('article')
    expect(agents.map((a) => within(a).getByRole('heading').textContent)).toEqual([
      'Step 1 \u00B7 Valuation agent',
      'Step 2 \u00B7 Affordability agent',
      'Step 3 \u00B7 Market search agent',
      'Step 4 \u00B7 Strategist agent',
    ])
    expect(within(agentCard('Valuation agent')).getByText('Flag')).toBeInTheDocument()
    expect(within(agentCard('Affordability agent')).getByText('Pass')).toBeInTheDocument()
  })

  it("shows each agent's output values and the market sources as links", () => {
    render(<AgentCommittee committee={committeeOf('AL-2026-0148')} />)

    const valuation = agentCard('Valuation agent')
    expect(within(valuation).getByText('\u20AC383,150')).toBeInTheDocument()
    expect(within(valuation).getByText('89.3%')).toBeInTheDocument()
    const market = agentCard('Market search agent')
    expect(within(market).getByRole('link', { name: 'European Central Bank' })).toHaveAttribute(
      'href',
      'https://www.ecb.europa.eu',
    )
  })

  it('opens the decision trail of an agent on request (WEB-34)', async () => {
    const user = userEvent.setup()
    render(<AgentCommittee committee={committeeOf('AL-2026-0144')} />)

    const valuation = agentCard('Valuation agent')
    const trail = within(valuation).getByText('Decision trail (4 steps)')
    expect(trail.closest('details')).not.toHaveAttribute('open')
    await user.click(trail)
    expect(trail.closest('details')).toHaveAttribute('open')
    expect(within(valuation).getByText('Above the 90.0% maximum LTV')).toBeVisible()
  })

  it('says which model produced each output, where it ran, and any fallback (WEB-35)', () => {
    render(<AgentCommittee committee={committeeOf('AL-2026-0144')} />)

    expect(
      within(agentCard('Valuation agent')).getByText(
        'Model: qwen2.5:7b \u00B7 Local (runs on the AI server)',
      ),
    ).toBeInTheDocument()
    const affordability = agentCard('Affordability agent')
    expect(
      within(affordability).getByText(/Model: claude-3-5-haiku-latest \u00B7 Cloud/),
    ).toBeInTheDocument()
    expect(within(affordability).getByText('Fallback used (1 error)')).toBeInTheDocument()
    expect(
      within(agentCard('Market search agent')).getByText(
        'Model: no LLM (web search and fixed rules)',
      ),
    ).toBeInTheDocument()
  })

  it('says when verdicts, trails and models are not provided yet', () => {
    const bare = toCommittee({
      recommendation: 'APPROVE',
      valuation: {},
      affordability: { stressTests: [] },
    })
    render(<AgentCommittee committee={bare} />)

    expect(
      screen.getByText('Per-agent verdicts are not provided by the AI engine yet.'),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Decision trail not provided by the AI engine yet.')).toHaveLength(4)
    expect(screen.getAllByText('Model: not reported by the AI engine')).toHaveLength(3)
  })

  it('explains that the committee runs after the AI assessment', () => {
    render(<AgentCommittee committee={null} />)
    expect(
      screen.getByText('The committee runs once the AI has assessed this application.'),
    ).toBeInTheDocument()
  })
})
