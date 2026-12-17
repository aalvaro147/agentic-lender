/* Macro stress test (E5), underwriter only.
   Stories: WEB-37 (interest-rate shock: +100 to +300 bps -> simulated repayments),
  WEB-39 (market downturn: property value fall -> simulated LTV per application),
   WEB-40 (before/after bars under each simulation, updating with the inputs).
   Decision D13: every stress figure is a what-if simulation calculated in AL-Web and
   labelled "simulated"; the official ratios on the pipeline and loan file stay the AI's.
   The portfolio updates live, like the pipeline (WEB-24). */

import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { useAuth } from '../auth/useAuth'
import { subscribeApplications } from '../services/applicationService'
import { BeforeAfterBars } from '../components/BeforeAfterBars'
import {
  MAX_VALUE_FALL_PERCENT,
  RATE_SHOCK,
  isValidValueFall,
  simulateDownturn,
  simulateRateShock,
  splitPortfolio,
} from '../utils/stressTest'
import { EMPTY, formatBps, formatCents, formatSignedCents, formatTerm } from '../utils/format'

const DEFAULT_VALUE_FALL = '10'

// What happens to one application, in words (status is never shown by colour alone)
function effectText(row) {
  if (row.negativeEquity) return 'Negative equity'
  if (row.movesUpBand) return 'Higher LTV band'
  return 'No band change'
}

export function StressTestPage() {
  const { profile } = useAuth()
  const [applications, setApplications] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [valueFall, setValueFall] = useState(DEFAULT_VALUE_FALL) // the input's text
  const [shockBps, setShockBps] = useState(RATE_SHOCK.defaultBps)

  /* ----------------------- LOAD DATA ----------------------- */

  useEffect(() => {
    return subscribeApplications(
      profile,
      (rows) => {
        setApplications(rows)
        setError('')
        setLoading(false)
      },
      () => {
        setError('Could not load applications. Please try again later.')
        setLoading(false)
      },
    )
  }, [profile])

  /* ----------------------- DERIVED DATA ----------------------- */

  const portfolio = useMemo(() => splitPortfolio(applications), [applications])
  const fallPercent = valueFall.trim() === '' ? NaN : Number(valueFall)
  const validFall = isValidValueFall(fallPercent)
  const downturn = useMemo(
    () => (validFall ? simulateDownturn(portfolio.active, fallPercent) : null),
    [portfolio, validFall, fallPercent],
  )
  const rateShock = useMemo(
    () => simulateRateShock(portfolio.active, shockBps),
    [portfolio, shockBps],
  )
  const totalChange = rateShock.totalSimulatedMinorUnits - rateShock.totalNowMinorUnits
  const leftOut = portfolio.notAssessed.length + portfolio.finished.length

  /* ----------------------- RENDER ----------------------- */

  const header = (
    <header>
      <h1 className="text-2xl font-semibold">Macro stress test</h1>
      <p className="mt-1 text-sm text-muted">
        Simulated shocks against the active portfolio (AI Deliberated, Underwriter Approved, Funded)
      </p>
    </header>
  )

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <p role="status" className="text-muted">
          Loading applications…
        </p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <p role="alert" className="rounded-md bg-risk-high-bg px-3 py-2 text-sm text-risk-high">
          {error}
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {header}

      <p className="text-sm">
        <span className="font-semibold">{portfolio.active.length} applications</span> in the active
        portfolio.
        {leftOut > 0 && (
          <span className="text-muted">
            {' '}
            Not included: {portfolio.notAssessed.length} not yet assessed by the AI,{' '}
            {portfolio.finished.length} closed or rejected.
          </span>
        )}
      </p>

      {portfolio.active.length === 0 ? (
        <p className="rounded-lg border border-line bg-white p-8 text-center text-muted">
          No applications in the active portfolio yet.
        </p>
      ) : (
        <>
          <section
            aria-label="Interest-rate shock"
            className="rounded-lg border border-line bg-white p-6"
          >
            <h2 className="text-xl font-semibold">Interest-rate shock</h2>
            <p className="mt-1 text-sm text-muted">
              How a rise in interest rates changes each monthly repayment.
            </p>

            <div className="mt-4 flex flex-col gap-1">
              <label htmlFor="rate-shock" className="text-sm font-medium">
                Rate increase: <span className="font-semibold">+{shockBps} bps</span> (
                {formatBps(shockBps, 2)})
              </label>
              <input
                id="rate-shock"
                type="range"
                min={RATE_SHOCK.minBps}
                max={RATE_SHOCK.maxBps}
                step={RATE_SHOCK.stepBps}
                value={shockBps}
                onChange={(e) => setShockBps(Number(e.target.value))}
                className="w-full max-w-md accent-brand"
              />
              <p className="flex max-w-md justify-between text-xs text-muted">
                <span>+{RATE_SHOCK.minBps} bps</span>
                <span>+{RATE_SHOCK.maxBps} bps</span>
              </p>
            </div>

            <p className="mt-4" aria-live="polite">
              Total monthly repayments:{' '}
              <span className="font-semibold">{formatCents(rateShock.totalNowMinorUnits)}</span>{' '}
              now,{' '}
              <span className="font-semibold">
                {formatCents(rateShock.totalSimulatedMinorUnits)}
              </span>{' '}
              simulated ({formatSignedCents(totalChange)} a month)
            </p>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full border-collapse text-sm tabular-nums">
                <thead className="bg-page text-left text-xs text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2">
                      Application
                    </th>
                    <th scope="col" className="px-4 py-2 text-right">
                      Loan principal
                    </th>
                    <th scope="col" className="px-4 py-2">
                      Term
                    </th>
                    <th scope="col" className="px-4 py-2 text-right">
                      Rate now (AI)
                    </th>
                    <th scope="col" className="px-4 py-2 text-right">
                      Simulated rate
                    </th>
                    <th scope="col" className="px-4 py-2 text-right">
                      Repayment now (AI)
                    </th>
                    <th scope="col" className="px-4 py-2 text-right">
                      Simulated repayment
                    </th>
                    <th scope="col" className="px-4 py-2 text-right">
                      Change a month
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rateShock.rows.map((row) => (
                    <tr key={row.id} className="border-t border-line">
                      <td className="px-4 py-2 font-mono text-xs">
                        <Link
                          to={`/applications/${row.id}`}
                          className="text-brand hover:text-brand-dark"
                        >
                          {row.id}
                        </Link>
                      </td>
                      <td className="px-4 py-2 text-right">
                        {formatCents(row.loanAmountMinorUnits)}
                      </td>
                      <td className="px-4 py-2">{formatTerm(row.termMonths)}</td>
                      <td className="px-4 py-2 text-right">{formatBps(row.aprBps, 2)}</td>
                      <td className="px-4 py-2 text-right">{formatBps(row.stressedAprBps, 2)}</td>
                      <td className="px-4 py-2 text-right">
                        {formatCents(row.monthlyRepaymentMinorUnits)}
                      </td>
                      <td className="px-4 py-2 text-right font-semibold">
                        {formatCents(row.simulatedRepaymentMinorUnits)}
                      </td>
                      <td className="px-4 py-2 text-right">
                        {formatSignedCents(row.changeMinorUnits)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <BeforeAfterBars
              title="Monthly repayment: now and simulated"
              items={rateShock.rows.map((row) => ({
                id: row.id,
                label: row.id,
                before: row.monthlyRepaymentMinorUnits,
                after: row.simulatedRepaymentMinorUnits,
              }))}
              format={formatCents}
              beforeLabel="Now (AI)"
              afterLabel="Simulated"
            />
            <p className="mt-4 text-xs text-muted">
              Simulated in AL-Web (D13) with the standard amortisation formula: AI rate + increase,
              same loan and term. Uses the requested principal; legacy applications without an
              explicit amount fall back to asking price minus deposit.
            </p>
          </section>

          <section
            aria-label="Market downturn"
            className="rounded-lg border border-line bg-white p-6"
          >
            <h2 className="text-xl font-semibold">Market downturn</h2>
            <p className="mt-1 text-sm text-muted">
              How a fall in property values changes each loan-to-value ratio.
            </p>

            <div className="mt-4 flex flex-col gap-1">
              <label htmlFor="value-fall" className="text-sm font-medium">
                Property value fall (%)
              </label>
              <input
                id="value-fall"
                type="number"
                min="0"
                max={MAX_VALUE_FALL_PERCENT}
                step="1"
                value={valueFall}
                onChange={(e) => setValueFall(e.target.value)}
                aria-invalid={!validFall}
                aria-describedby="value-fall-help"
                className="h-11 w-32 rounded-lg border border-slate-400 bg-white px-3"
              />
              <p
                id="value-fall-help"
                className={validFall ? 'text-xs text-muted' : 'text-xs font-medium text-risk-high'}
              >
                Enter a whole number from 0 to {MAX_VALUE_FALL_PERCENT}.
              </p>
            </div>

            {downturn && (
              <>
                <p className="mt-4" aria-live="polite">
                  <span className="font-semibold">
                    {downturn.movedUpBand} of {portfolio.active.length}
                  </span>{' '}
                  applications move into a higher LTV band ·{' '}
                  <span className="font-semibold">{downturn.negativeEquity}</span> in negative
                  equity (LTV above 100%)
                </p>

                <div className="mt-4 overflow-x-auto">
                  <table className="w-full border-collapse text-sm tabular-nums">
                    <thead className="bg-page text-left text-xs text-muted">
                      <tr>
                        <th scope="col" className="px-4 py-2">
                          Application
                        </th>
                        <th scope="col" className="px-4 py-2">
                          Borrower
                        </th>
                        <th scope="col" className="px-4 py-2 text-right">
                          LTV now (AI)
                        </th>
                        <th scope="col" className="px-4 py-2 text-right">
                          Simulated LTV
                        </th>
                        <th scope="col" className="px-4 py-2">
                          Band now
                        </th>
                        <th scope="col" className="px-4 py-2">
                          Simulated band
                        </th>
                        <th scope="col" className="px-4 py-2">
                          Effect
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {downturn.rows.map((row) => (
                        <tr key={row.id} className="border-t border-line">
                          <td className="px-4 py-2 font-mono text-xs">
                            <Link
                              to={`/applications/${row.id}`}
                              className="text-brand hover:text-brand-dark"
                            >
                              {row.id}
                            </Link>
                          </td>
                          <td className="px-4 py-2">{row.borrowerName ?? EMPTY}</td>
                          <td className="px-4 py-2 text-right">{formatBps(row.ltvBps)}</td>
                          <td className="px-4 py-2 text-right font-semibold">
                            {formatBps(row.simulatedLtvBps)}
                          </td>
                          <td className="px-4 py-2">{row.bandBefore.label}</td>
                          <td className="px-4 py-2">{row.bandAfter.label}</td>
                          <td className="px-4 py-2">{effectText(row)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <BeforeAfterBars
                  title="Loan-to-value: now and simulated"
                  items={downturn.rows.map((row) => ({
                    id: row.id,
                    label: row.id,
                    before: row.ltvBps,
                    after: row.simulatedLtvBps,
                  }))}
                  format={(bps) => formatBps(bps)}
                  beforeLabel="Now (AI)"
                  afterLabel="Simulated"
                />
              </>
            )}

            <p className="mt-4 text-xs text-muted">
              Simulated in AL-Web (D13): simulated LTV = LTV now / (1 - value fall). The official
              LTV comes from the AI assessment.
            </p>
          </section>
        </>
      )}
    </div>
  )
}
