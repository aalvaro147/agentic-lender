/* AI agent committee on the audit console (mock-up screen 04).
   Stories: WEB-33 (committee consensus and final decision), WEB-32 (each agent's output),
   WEB-34 (expandable decision trail per agent), WEB-35 (which LLM produced each output,
   and whether it ran locally or in the cloud). Built from toCommittee().
   Verdicts and trails are TEMP(AI-COMMITTEE): shown when the AI engine provides them,
   otherwise the card says they are not provided yet. Status is always given in words. */

import { EMPTY, formatBps, formatCents, formatMultiple } from '../utils/format'
import { VERDICT_LABELS } from '../utils/statuses'

const VERDICT_CLASSES = {
  PASS: 'bg-risk-low-bg text-risk-low',
  FLAG: 'bg-risk-medium-bg text-risk-medium',
  FAIL: 'bg-risk-high-bg text-risk-high',
}

const LOCATION_TEXT = {
  local: 'Local (runs on the AI server)',
  cloud: 'Cloud',
  rules: 'Rule-based, no LLM',
  unknown: 'Unknown location',
}

function formatOutput({ value, kind }) {
  if (value === null || value === undefined) return EMPTY
  if (kind === 'cents') return formatCents(value)
  if (kind === 'bps') return formatBps(value)
  if (kind === 'multiple') return formatMultiple(value)
  return value
}

function VerdictBadge({ verdict }) {
  if (!verdict) return null
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${VERDICT_CLASSES[verdict] ?? 'bg-page text-muted'}`}
    >
      {VERDICT_LABELS[verdict] ?? verdict}
    </span>
  )
}

// WEB-35: the model behind one agent's output
function ModelLine({ model }) {
  let text
  if (model === null) text = 'Model: not reported by the AI engine'
  else if (!model.usesLlm) text = 'Model: no LLM (web search and fixed rules)'
  else if (model.location === 'rules') text = `Model: ${model.model ?? EMPTY} (rule-based, no LLM)`
  else text = `Model: ${model.model ?? EMPTY} \u00B7 ${LOCATION_TEXT[model.location] ?? EMPTY}`

  return (
    <p className="mt-1 text-sm text-muted">
      {text}
      {model?.fallbackUsed && (
        <span className="ml-2 rounded-full bg-risk-medium-bg px-2 py-0.5 text-xs font-medium text-risk-medium">
          Fallback used ({model.errorCount} {model.errorCount === 1 ? 'error' : 'errors'})
        </span>
      )}
    </p>
  )
}

// WEB-33: the committee's final decision and how the agents voted
function DecisionPanel({ decision }) {
  const { verdicts } = decision
  return (
    <div
      role="group"
      aria-label="Committee decision"
      className="rounded-md border border-line bg-page p-4"
    >
      <p className="text-sm text-muted">Committee decision (AI recommendation)</p>
      <p className="mt-1 text-2xl font-semibold">{decision.label ?? EMPTY}</p>
      <p className="mt-2 text-sm">
        {verdicts
          ? `Agent verdicts: ${verdicts.pass} pass, ${verdicts.flag} flag, ${verdicts.fail} fail (of ${verdicts.of} agents).`
          : 'Per-agent verdicts are not provided by the AI engine yet.'}
      </p>
      {decision.rationale.length > 0 && (
        <>
          <p className="mt-3 text-sm font-medium">Why</p>
          <ul className="mt-1 list-disc pl-5 text-sm">
            {decision.rationale.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </>
      )}
      <p className="mt-3 text-xs text-muted">
        A recommendation for human review: the underwriter makes the credit decision.
      </p>
    </div>
  )
}

function AgentCard({ agent }) {
  const headingId = `agent-${agent.id}`
  return (
    <li>
      <article aria-labelledby={headingId} className="rounded-lg border border-line p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id={headingId} className="text-lg font-semibold">
            <span className="text-muted">
              Step {agent.step} {'\u00B7'}{' '}
            </span>
            {agent.name}
          </h3>
          <VerdictBadge verdict={agent.verdict} />
        </div>
        <p className="text-sm text-muted">{agent.role}</p>
        <ModelLine model={agent.model} />
        {agent.ran === false && (
          <p className="mt-1 text-sm text-risk-medium">Not in the AI engine&apos;s run record.</p>
        )}
        {agent.summary && <p className="mt-3">{agent.summary}</p>}

        {/* WEB-32: the agent's output */}
        <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
          {agent.outputs.map((output) => (
            <div key={output.label} className="flex items-baseline justify-between gap-4">
              <dt className="text-muted">{output.label}</dt>
              <dd className="text-right tabular-nums">{formatOutput(output)}</dd>
            </div>
          ))}
        </dl>
        {agent.sources.length > 0 && (
          <p className="mt-2 text-sm">
            Sources:{' '}
            {agent.sources.map((source, index) => (
              <span key={source.url}>
                {index > 0 && ', '}
                <a
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-brand underline hover:text-brand-dark"
                >
                  {source.title}
                </a>
              </span>
            ))}
          </p>
        )}

        {/* WEB-34: the decision trail, collapsed until opened */}
        {agent.findings.length > 0 ? (
          <details className="mt-3">
            <summary className="cursor-pointer text-sm font-medium text-brand">
              Decision trail ({agent.findings.length} steps)
            </summary>
            <ol className="mt-2 list-decimal pl-5 text-sm">
              {agent.findings.map((finding) => (
                <li key={finding}>{finding}</li>
              ))}
            </ol>
          </details>
        ) : (
          <p className="mt-3 text-sm text-muted">
            Decision trail not provided by the AI engine yet.
          </p>
        )}
      </article>
    </li>
  )
}

export function AgentCommittee({ committee }) {
  return (
    <section aria-label="Agent committee" className="rounded-lg border border-line bg-white p-6">
      <h2 className="text-xl font-semibold">Agent committee</h2>
      {committee ? (
        <>
          <p className="mt-1 text-sm text-muted">
            Each agent in the order it ran, with its output, the model it used and its decision
            trail.
          </p>
          <div className="mt-4">
            <DecisionPanel decision={committee.decision} />
          </div>
          <ol className="mt-4 flex flex-col gap-4" aria-label="Agents">
            {committee.agents.map((agent) => (
              <AgentCard key={agent.id} agent={agent} />
            ))}
          </ol>
        </>
      ) : (
        <p className="mt-2 text-muted">
          The committee runs once the AI has assessed this application.
        </p>
      )}
    </section>
  )
}
