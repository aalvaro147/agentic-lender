/* WEB-08: turns an AL-Core Firestore document (applications/{applicationId}) into the
   row the pipeline displays. Mock mode and live mode both go through this function,
   so the mocks test the same code path as real Firestore data.

   Source of truth: al-core-ledger/firebase/schemas/applications.schema.json
   Units stay as AL-Core stores them (cents, basis points); converting them for
   display is the formatters' job (utils/format.js).
   Missing values become null (shown as "—"), never 0. */
import { ROLES } from '../auth/roles'
import { APPLICATION_SUBMITTED, EVENT_LABELS } from '../utils/statuses'
import { toCommittee } from './committeeMapper'

// TEMP(Q4-RISK): AL-Core and the AI engine have no risk tier yet (decision D3).
// Until the AI returns one, the tier is derived from the AI recommendation.
// Replace with aiAssessment's own risk field when the AI provides it.
const RISK_BY_RECOMMENDATION = {
  APPROVE: 'low',
  CONDITIONALLY_APPROVE: 'medium',
  DECLINE: 'high',
}

// Firestore returns a Timestamp object; mocks store an ISO string
function toIsoString(value) {
  if (!value) return null
  if (typeof value.toDate === 'function') return value.toDate().toISOString()
  return String(value)
}

// "Cork" → "Co. Cork" (AL-Core stores the county only, no town)
function toLocation(county) {
  if (!county) return null
  return county.startsWith('Co.') ? county : `Co. ${county}`
}

// Q1 resolved: use financialSpecs.loanAmountMinorUnits if stored, else askingPriceMinorUnits - depositMinorUnits.
function toLoanAmount(propertySpecs, financialSpecs) {
  const explicitLoan = financialSpecs?.loanAmountMinorUnits
  if (Number.isInteger(explicitLoan) && explicitLoan > 0) return explicitLoan
  const asking = propertySpecs?.askingPriceMinorUnits
  const deposit = financialSpecs?.depositMinorUnits
  if (!Number.isInteger(asking) || !Number.isInteger(deposit)) return null
  const loan = asking - deposit
  return loan > 0 ? loan : null
}

// Q3 resolved: prefer borrowerName stored on the application document when present,
// falling back to users/{uid}.displayName (readable by underwriters).
function displayNameOf(uid, usersById) {
  if (!uid) return null
  return usersById[uid]?.displayName ?? null
}

/**
 * @param {object} doc        Firestore data, plus `id` (document ID) when read live
 * @param {object} usersById  { [uid]: { displayName } }, the profiles the user may read
 */
export function toPipelineRow(doc, usersById = {}) {
  const ai = doc.aiAssessment ?? null
  const recommendation = ai?.recommendation ?? null

  return {
    id: doc.applicationId ?? doc.id,
    status: doc.status,
    borrowerId: doc.borrowerId,
    borrowerName: doc.borrowerName ?? displayNameOf(doc.borrowerId, usersById),
    brokerId: doc.brokerId ?? null,
    brokerName: displayNameOf(doc.brokerId, usersById),
    location: toLocation(doc.propertySpecs?.county),
    loanAmountMinorUnits: toLoanAmount(doc.propertySpecs, doc.financialSpecs),

    // Calculated by the AI engine only (decision D2): null until AI_DELIBERATED
    ltvBps: ai?.valuation?.ltvBps ?? null,
    // TEMP(AI-FIELDS): AL-Core only says affordability is an object. These names come
    // from the AI engine (mock-0.2) and may change when it is aligned with Core.
    dtiBps: ai?.affordability?.dtiBps ?? null,
    lti: ai?.affordability?.loanToIncomeMultiple ?? null,
    // WEB-37: inputs for the rate-shock simulation (TEMP(AI-FIELDS) for the AI names)
    termMonths: doc.financialSpecs?.requestedTermMonths ?? null,
    aprBps: ai?.affordability?.aprBps ?? null,
    monthlyRepaymentMinorUnits: ai?.affordability?.monthlyRepaymentMinorUnits ?? null,
    // WEB-38: the AI's disposable surplus now and in each of its stress tests
    // (+100/+200/+300 bps). Negative surplus = unaffordable (contract section 5).
    disposableSurplusMinorUnits: ai?.affordability?.disposableSurplusMinorUnits ?? null,
    aiStressTests: (ai?.affordability?.stressTests ?? []).map((test) => ({
      rateIncreaseBps: test.rateIncreaseBps,
      disposableSurplusMinorUnits: test.disposableSurplusMinorUnits ?? null,
    })),
    recommendation,
    riskTier: RISK_BY_RECOMMENDATION[recommendation] ?? null,

    submittedAt: toIsoString(doc.createdAt),
  }
}

/**
 * WEB-26 / WEB-30: everything the loan file page shows.
 * Same values as the pipeline row, plus the property specification.
 * Optional AL-Core fields that are missing become null (shown as "—").
 */
export function toLoanFile(doc, usersById = {}) {
  const spec = doc.propertySpecs ?? {}
  const finance = doc.financialSpecs ?? {}
  const ai = doc.aiAssessment ?? null
  const row = toPipelineRow(doc, usersById)

  return {
    ...row,
    property: {
      location: toLocation(spec.county),
      propertyType: spec.propertyType ?? null,
      bedrooms: spec.bedrooms ?? null,
      floorAreaSquareMetres: spec.floorAreaSquareMetres ?? null,
      berRating: spec.berRating ?? null,
    },

    // WEB-27: asking price vs the AI's valuation (valuation fields null until AI_DELIBERATED)
    collateral: {
      askingPriceMinorUnits: spec.askingPriceMinorUnits ?? null,
      valuationMinorUnits: ai?.valuation?.estimatedValueMinorUnits ?? null,
      valuationModelVersion: ai?.valuation?.modelVersion ?? null,
      isMockValuation: ai?.isMock === true,
      ltvBps: row.ltvBps,
    },

    // WEB-29: how the purchase is funded
    loanStructure: {
      purchasePriceMinorUnits: spec.askingPriceMinorUnits ?? null,
      depositMinorUnits: finance.depositMinorUnits ?? null,
      loanAmountMinorUnits: row.loanAmountMinorUnits,
      termMonths: finance.requestedTermMonths ?? null,
      // TEMP(AI-FIELDS): names from the AI engine mock-0.2; aprBps already includes
      // any BER discount (D11)
      aprBps: ai?.affordability?.aprBps ?? null,
      monthlyRepaymentMinorUnits: ai?.affordability?.monthlyRepaymentMinorUnits ?? null,
    },

    // WEB-28: what makes up the DTI. Income, expenses and existing debt come from the
    // application (AL-Core, contract section 4); the repayment, DTI and surplus are the
    // AI's (D2). DTI = (new repayment + existing monthly debt) / net monthly income.
    dtiBreakdown: {
      netMonthlyIncomeMinorUnits: finance.netMonthlyIncomeMinorUnits ?? null,
      monthlyRepaymentMinorUnits: row.monthlyRepaymentMinorUnits,
      existingMonthlyDebtMinorUnits:
        finance.existingMonthlyDebtMinorUnits ?? finance.existingDebtMinorUnits ?? null,
      monthlyExpensesMinorUnits: finance.monthlyExpensesMinorUnits ?? null,
      dtiBps: row.dtiBps,
      disposableSurplusMinorUnits: row.disposableSurplusMinorUnits,
    },

    // WEB-31: when the AI finished, for the timeline until the AI writes an audit log
    aiAssessedAt: toIsoString(ai?.createdAt),

    // WEB-36: the AI's credit memorandum for the audit console (null until the AI has run)
    creditMemo: ai?.creditMemo
      ? {
          text: ai.creditMemo,
          modelVersion: ai.modelVersion ?? null,
          generatedAt: ai.createdAt ?? null,
          isMock: ai.isMock === true,
        }
      : null,

    // WEB-32 to WEB-35: the agent committee for the audit console (null until the AI has run)
    committee: toCommittee(ai),
  }
}

/* ----------------------- TIMELINE (WEB-31) ----------------------- */

// Lifecycle order of the events. It is also their time order, because AL-Core only
// allows each step after the one before it; the time decides between equal steps.
const EVENT_ORDER = [
  APPLICATION_SUBMITTED,
  'AI_ASSESSMENT_CREATED',
  'UNDERWRITER_APPROVED',
  'UNDERWRITER_REJECTED',
  'LEDGER_SETTLEMENT_CONFIRMED',
  'LOAN_FUNDED',
  'LOAN_CLOSED',
]

const AI_ENGINE = 'AI engine'
const UNDERWRITER = 'Underwriter'

// Every AL-Core audit log is written by an underwriter. Q3: a broker cannot read other
// users' profiles, so a broker sees "Underwriter" and an underwriter sees the name.
function actorOf(log, usersById, isUnderwriter) {
  if (log.eventType === 'AI_ASSESSMENT_CREATED') return AI_ENGINE
  if (!isUnderwriter) return UNDERWRITER
  return displayNameOf(log.actorUid, usersById) ?? UNDERWRITER
}

const event = (type, at, actor, reason = null) => ({
  type,
  label: EVENT_LABELS[type],
  at, // ISO date-time, or null when AL-Core has not recorded it
  actor, // null when AL-Core does not record who did it
  reason, // rejection reason, underwriters only
})

const rankOf = (type) => EVENT_ORDER.indexOf(type)
const byLifecycle = (a, b) =>
  rankOf(a.type) - rankOf(b.type) || (a.at ?? '').localeCompare(b.at ?? '')

/**
 * WEB-31: the loan file's timeline, oldest first.
 * @param {object} file       a loan file from toLoanFile()
 * @param {object[]} auditLogs AL-Core audit_logs documents of this application
 * @param {object} usersById  { [uid]: { displayName } }, the profiles the user may read
 * @param {string} role       the signed-in user's role
 */
export function toTimeline(file, auditLogs = [], usersById = {}, role) {
  const isUnderwriter = role === ROLES.UNDERWRITER
  // AL-Core does not record who created the application, so it has no actor
  const events = file.submittedAt ? [event(APPLICATION_SUBMITTED, file.submittedAt, null)] : []

  for (const log of auditLogs) {
    if (!EVENT_LABELS[log.eventType]) continue // an event type AL-Web does not know yet
    const reason =
      isUnderwriter && log.eventType === 'UNDERWRITER_REJECTED'
        ? (log.details?.reason ?? null)
        : null
    events.push(
      event(
        log.eventType,
        toIsoString(log.createdAt),
        actorOf(log, usersById, isUnderwriter),
        reason,
      ),
    )
  }

  const has = (type) => events.some((e) => e.type === type)

  // TEMP(AI-AUDIT): the AI engine does not write an AI_ASSESSMENT_CREATED audit log yet,
  // so the AI's own createdAt is used. Remove when the AI writes the event.
  if (file.aiAssessedAt && !has('AI_ASSESSMENT_CREATED')) {
    events.push(event('AI_ASSESSMENT_CREATED', file.aiAssessedAt, AI_ENGINE))
  }

  // A FUNDED or CLOSED loan without its event shows "Date not recorded", never a guess
  if (['FUNDED', 'CLOSED'].includes(file.status) && !has('LOAN_FUNDED')) {
    events.push(event('LOAN_FUNDED', null, null))
  }
  if (file.status === 'CLOSED' && !has('LOAN_CLOSED')) {
    events.push(event('LOAN_CLOSED', null, null))
  }

  return events.sort(byLifecycle)
}
