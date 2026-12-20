/* Human-readable labels for the status codes AL-Core stores (case-sensitive).
   Source: al-core-ledger/docs/team-integration-guide.md, "Shared application lifecycle".
   Order here = order of the pipeline summary cards and of status sorting. */

export const STATUS_LABELS = {
  APPLIED: 'Applied',
  AI_DELIBERATED: 'AI Deliberated',
  UNDERWRITER_APPROVED: 'Underwriter Approved',
  FUNDED: 'Funded',
  CLOSED: 'Closed',
  REJECTED: 'Rejected',
}

// TEMP(Q4-RISK): AL-Web's own provisional tiers, derived from the AI recommendation
// in services/applicationMapper.js until the AI returns a real risk tier.
export const RISK_LABELS = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
}

/* WEB-31: names of the timeline events on the loan file.
   The event types are AL-Core's audit_logs eventType values
   (al-core-ledger/firebase/schemas/audit_logs.schema.json); APPLICATION_SUBMITTED is
   AL-Web's own key for the application's createdAt, which has no audit log. */
export const APPLICATION_SUBMITTED = 'APPLICATION_SUBMITTED'

export const EVENT_LABELS = {
  [APPLICATION_SUBMITTED]: 'Application submitted',
  AI_ASSESSMENT_CREATED: 'AI assessment completed',
  UNDERWRITER_APPROVED: 'Approved by underwriter',
  UNDERWRITER_REJECTED: 'Rejected by underwriter',
  LEDGER_SETTLEMENT_CONFIRMED: 'Settlement recorded on-chain',
  LOAN_FUNDED: 'Loan funded',
  LOAN_CLOSED: 'Loan closed',
}

/* WEB-33: the AI committee's recommendation, in words. REFER is new in the AI engine
   (PR #26) and is not produced yet; it is listed so it never shows as a raw code. */
export const RECOMMENDATION_LABELS = {
  APPROVE: 'Approve',
  CONDITIONALLY_APPROVE: 'Approve with conditions',
  REFER: 'Refer for manual review',
  DECLINE: 'Decline',
}

/* WEB-33 / WEB-34: one agent's verdict (TEMP(AI-COMMITTEE): proposed values) */
export const VERDICT_LABELS = { PASS: 'Pass', FLAG: 'Flag', FAIL: 'Fail' }
