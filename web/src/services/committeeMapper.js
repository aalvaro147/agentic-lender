/* WEB-32 to WEB-35: the AI agent committee for the audit console, built from an AL-Core
   aiAssessment. Pure functions, no React.
   Real AI fields (PR #19, #26): committeeTrace (agents in run order), llmTelemetry (model
   per AI task), marketContext, rationale, recommendation and the figures of each agent.
   TEMP(AI-COMMITTEE): `committee` (per-agent verdict, summary and ordered findings) is the
   shape proposed to the AI engine; until it exists, verdicts and trails are null / empty. */

import { RECOMMENDATION_LABELS } from '../utils/statuses'

// The four agents of committee_graph.py, in their default run order.
// TEMP(AI-TELEMETRY): llmTask is the llmTelemetry key each agent writes, read from
// committee_graph.py (the market search agent calls no LLM). To be confirmed by the AI.
export const AGENTS = [
  {
    id: 'ValuationAgent',
    name: 'Valuation agent',
    role: 'Values the property and works out the loan-to-value ratio.',
    llmTask: 'valuation_reviewer',
  },
  {
    id: 'AffordabilityAgent',
    name: 'Affordability agent',
    role: 'Works out the repayment, debt-to-income, surplus and rate stress tests.',
    llmTask: 'credit_committee',
  },
  {
    id: 'MarketSearchAgent',
    name: 'Market search agent',
    role: 'Gathers central bank rates and mortgage benchmarks as context.',
    llmTask: null,
  },
  {
    id: 'StrategistAgent',
    name: 'Strategist agent',
    role: 'Weighs the findings and recommends a decision.',
    llmTask: 'memo_writer',
  },
]

// WEB-35: where a model runs, from the AI engine's provider names (llm_routing.json)
export function modelLocation(provider) {
  if (!provider) return null
  if (provider === 'deterministic') return 'rules'
  if (provider.startsWith('ollama')) return 'local'
  if (provider.startsWith('cloud')) return 'cloud'
  return 'unknown'
}

function modelOf(agent, telemetry) {
  if (!agent.llmTask) return { usesLlm: false }
  const entry = telemetry?.[agent.llmTask]
  if (!entry) return null // the AI engine did not report this task
  return {
    usesLlm: true,
    task: agent.llmTask,
    provider: entry.provider ?? null,
    model: entry.model ?? null,
    location: modelLocation(entry.provider),
    fallbackUsed: entry.fallbackUsed === true,
    errorCount: Number.isInteger(entry.errorCount) ? entry.errorCount : 0,
  }
}

// WEB-32: what each agent produced, from the fields it fills in. kind tells the page how
// to format the value: 'cents', 'bps', 'multiple' or 'text'.
function outputsOf(agentId, ai) {
  const val = ai.valuation ?? {}
  const aff = ai.affordability ?? {}
  const market = ai.marketContext ?? {}
  const item = (label, value, kind) => ({ label, value: value ?? null, kind })

  switch (agentId) {
    case 'ValuationAgent':
      return [
        item('Estimated value', val.estimatedValueMinorUnits, 'cents'),
        item('Loan-to-value', val.ltvBps, 'bps'),
        item('Valuation model', val.modelVersion, 'text'),
        ...(typeof val.overvaluedFlag === 'boolean'
          ? [item('Overvalued', val.overvaluedFlag ? 'Yes' : 'No', 'text')]
          : []),
      ]
    case 'AffordabilityAgent':
      return [
        item('Monthly repayment', aff.monthlyRepaymentMinorUnits, 'cents'),
        item('Debt-to-income', aff.dtiBps, 'bps'),
        item('Disposable surplus', aff.disposableSurplusMinorUnits, 'cents'),
        item('Loan-to-income', aff.loanToIncomeMultiple, 'multiple'),
        item(
          'Rate stress tests',
          (aff.stressTests ?? []).map((t) => `+${t.rateIncreaseBps} bps`).join(', ') || null,
          'text',
        ),
      ]
    case 'MarketSearchAgent':
      return [
        item('Central bank rate', market.centralBankRateSummary || null, 'text'),
        item('Mortgage benchmark', market.mortgageBenchmarkSummary || null, 'text'),
      ]
    case 'StrategistAgent':
      return [
        item(
          'Recommendation',
          RECOMMENDATION_LABELS[ai.recommendation] ?? ai.recommendation,
          'text',
        ),
        item('Credit memorandum', ai.creditMemo ? 'Shown above' : null, 'text'),
      ]
    default:
      return []
  }
}

// Agents in the order they ran: committeeTrace first, then any not in the trace
function orderedAgents(trace) {
  const ran = (trace ?? []).map((id) => AGENTS.find((a) => a.id === id)).filter(Boolean)
  return [...ran, ...AGENTS.filter((a) => !ran.includes(a))]
}

/**
 * WEB-32 to WEB-35: the committee view of one assessment, or null before the AI has run.
 * @param {object|null} ai  the application's aiAssessment
 */
export function toCommittee(ai) {
  if (!ai) return null
  const trace = Array.isArray(ai.committeeTrace) ? ai.committeeTrace : []
  const detail = Array.isArray(ai.committee) ? ai.committee : [] // TEMP(AI-COMMITTEE)

  const agents = orderedAgents(trace).map((agent, index) => {
    const entry = detail.find((d) => d.agent === agent.id)
    return {
      id: agent.id,
      name: agent.name,
      role: agent.role,
      step: index + 1,
      ran: trace.length === 0 ? null : trace.includes(agent.id), // null: AI did not say
      verdict: entry?.verdict ?? null,
      summary: entry?.summary ?? null,
      findings: Array.isArray(entry?.findings) ? entry.findings : [],
      outputs: outputsOf(agent.id, ai),
      sources: agent.id === 'MarketSearchAgent' ? (ai.marketContext?.sources ?? []) : [],
      model: modelOf(agent, ai.llmTelemetry),
    }
  })

  // WEB-33: how the agents voted, when the AI gives per-agent verdicts
  const verdicts = agents.map((a) => a.verdict).filter(Boolean)
  const count = (verdict) => verdicts.filter((v) => v === verdict).length

  return {
    decision: {
      recommendation: ai.recommendation ?? null,
      label: RECOMMENDATION_LABELS[ai.recommendation] ?? ai.recommendation ?? null,
      rationale: Array.isArray(ai.rationale) ? ai.rationale : [],
      verdicts:
        verdicts.length > 0
          ? { pass: count('PASS'), flag: count('FLAG'), fail: count('FAIL'), of: agents.length }
          : null,
    },
    agents,
  }
}
