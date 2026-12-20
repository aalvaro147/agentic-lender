# AL-Web mock data

Used when `VITE_USE_MOCKS=true` (local development and every automated test).
Mock **mode** is permanent; the mock **content** below is temporary where marked
`TEMP(...)`. JSON files cannot hold comments, so the notes live here.
All people, addresses and hashes are synthetic.

## applications.json

Eight documents in the AL-Core shape of `applications/{applicationId}`
(`al-core-ledger/firebase/schemas/applications.schema.json`): uppercase statuses
and amounts in cents. New `APPLIED` examples include the explicit financial
inputs required by AL-AI.

| Application                | Status                 | Sample of                                                |
| -------------------------- | ---------------------- | -------------------------------------------------------- |
| AL-2026-0146, AL-2026-0142 | `APPLIED`              | No `aiAssessment` yet                                    |
| AL-2026-0148, AL-2026-0144 | `AI_DELIBERATED`       | Deliberation mock (`aiAssessment`)                       |
| AL-2026-0147               | `UNDERWRITER_APPROVED` | `underwriterApproval` + `blockchainTx` (settlement mock) |
| AL-2026-0145               | `FUNDED`               | as above                                                 |
| AL-2026-0143               | `CLOSED`               | as above                                                 |
| AL-2026-0149               | `REJECTED`             | `underwriterDecision`                                    |

- **TEMP(AI-MOCK):** existing `aiAssessment` objects are illustrative historical
  mock outputs, not assessments of the newly explicit `APPLIED` input fields.
  The `APPLIED` examples' net income and expenses are synthetic values supplied
  directly for mock use; they are not derived from annual gross income.
- **WEB-38 demo case:** AL-2026-0144's AI disposable surplus (now and in its three
  `stressTests`) was lowered by EUR 3,850 a month, as if its monthly expenses were
  that much higher, so one application becomes unaffordable: surplus EUR 116.72 at
  +100 bps, -EUR 126.47 at +200 bps and -EUR 382.30 at +300 bps. Its credit memo
  text was updated to match. Repayments, DTI and the other figures are unchanged.
- **WEB-28 inputs:** the six AI-assessed applications also carry the AI's financial
  inputs (`loanAmountMinorUnits`, `netMonthlyIncomeMinorUnits`,
  `monthlyExpensesMinorUnits`, `existingMonthlyDebtMinorUnits`), set to the values the
  mock AI was run with: net income = annual gross / 12 (rounded down), expenses 0
  (AL-2026-0144: EUR 3,850) and monthly debt = `existingDebtMinorUnits`. With these, each
  AI disposable surplus equals income - expenses - debt - repayment to the cent.
- **WEB-32 to WEB-35 committee:** the six AI-assessed applications also carry
  `rationale`, `marketContext`, `committeeTrace` and `llmTelemetry` (real AI fields, PR
  #26) and `committee` (proposed, `TEMP(AI-COMMITTEE)`). Verdicts and rationale follow
  the AI engine's own thresholds (LTV 80% / 90%, LTI 4.5x, +200 bps stress) and match
  each recommendation. Models follow `llm_routing.json`; AL-2026-0144's affordability
  agent shows a cloud fallback with one error. Market summaries are marked "(mock)".
- Hashes, token IDs and block numbers in `underwriterApproval`, `underwriterDecision`
  and `blockchainTx` are made-up SHA-256 values, not real transactions.

  ## auditLogs.json

Ten documents in the AL-Core shape of `audit_logs/{logId}`
(`al-core-ledger/firebase/schemas/audit_logs.schema.json`), keyed by the document IDs
the Core API uses (`approval-`, `settlement-`, `rejection-`, `funding-` and
`closure-{applicationId}`). Used by the loan file timeline (WEB-31).

| Application  | Events                                                |
| ------------ | ----------------------------------------------------- |
| AL-2026-0147 | `UNDERWRITER_APPROVED`, `LEDGER_SETTLEMENT_CONFIRMED` |
| AL-2026-0145 | as above, plus `LOAN_FUNDED`                          |
| AL-2026-0143 | as above, plus `LOAN_FUNDED` and `LOAN_CLOSED`        |
| AL-2026-0149 | `UNDERWRITER_REJECTED` (with a reason)                |

- Approval, rejection and settlement events reuse the hashes, dates and chain values of
  the matching application; funding and closure hashes are made-up SHA-256 values.
- There is no `AI_ASSESSMENT_CREATED` event: the AI engine does not write one yet
  (`TEMP(AI-AUDIT)`), so the timeline uses `aiAssessment.createdAt`.

## users.json

Profiles in the AL-Core `users/{uid}` shape: `uid`, `email`, `role`, `displayName`,
`createdAt`, plus `walletAddress` for borrowers.

- A broker is identified by their **uid**; applications store it in `brokerId`.
- `password` exists only so mock sign-in works. It is not an AL-Core field and
  real passwords never go into Firestore (Firebase Authentication holds them).
- Borrowers have no password: they use AL-Mobile, not AL-Web.

| Account                      | Role               | Password    |
| ---------------------------- | ------------------ | ----------- |
| orla.hennessy@bank.example   | underwriter        | password123 |
| ciaran.oneill@broker.example | broker (3 clients) | password123 |
| emma.byrne@broker.example    | broker (2 clients) | password123 |
| sean.kelly@broker.example    | broker (3 clients) | password123 |
