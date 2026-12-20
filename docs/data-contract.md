# AL Data Contract (v0.4)

How AL-Web reads and displays the shared AL data. Prepared by AL-Web for group agreement.

- **Source of truth:** AL-Core's JSON schemas in
  `al-core-ledger/firebase/schemas/` (`applications.schema.json`, `users.schema.json`) and
  the API contract in `al-core-ledger/docs/integration-api.md`. If this file and those
  disagree, **the schemas win** and this file must be corrected.
- **Agreed (group, Nov 2026):** the whole project uses the AL-Core schemas; the AI engine is
  being aligned to them.
- **Change process:** change shared field names through a pull request reviewed by the
  module owners (team-integration-guide.md, section 5).
- **Temporary items** are marked `TEMP(<tag>)` in the code. List them with
  `grep -rn "TEMP(" web/src docs`. The register is in section 10.

## 1. Units and conventions

| Kind            | Stored as                     | Example                | AL-Web shows   |
| --------------- | ----------------------------- | ---------------------- | -------------- |
| Money           | integer cents ("minor units") | `34200000`             | €342,000       |
| Rates, LTV, DTI | integer basis points (bps)    | `8926` (100 bps = 1%)  | 89.3%          |
| APR             | integer bps                   | `350`                  | 3.50%          |
| Term            | integer months                | `360`                  | 360 months     |
| Dates           | ISO 8601 date-time with zone  | `2026-10-08T09:30:00Z` | 08 Oct 2026    |
| Status, roles   | exact strings (case matters)  | `AI_DELIBERATED`       | AI Deliberated |
| Missing value   | field absent or `null`        | no `aiAssessment` yet  | —              |

AL-Web never turns a missing value into `0` (team-integration-guide.md: "missing or invalid
required inputs" are an error, "not zero-valued data").

## 2. `users/{uid}`

Required: `uid`, `email`, `role`, `createdAt`. No other fields allowed
(`additionalProperties: false`).

| Field           | Type   | Values / notes                                   |
| --------------- | ------ | ------------------------------------------------ |
| `uid`           | string | Firebase Authentication UID                      |
| `email`         | string | email format                                     |
| `role`          | string | `borrower` \| `broker` \| `underwriter`          |
| `displayName`   | string | optional                                         |
| `walletAddress` | string | optional, `0x` + 40 hex; the loan note recipient |
| `createdAt`     | string | date-time                                        |

- A broker is identified by their **uid**. There is no `brokerId` field on the profile
  (v0.1 had one; removed).
- The role used for access control is the Firebase custom claim `role`; the profile field
  mirrors it.
- **Read access (firestore.rules):** a user reads their own profile; an underwriter reads
  any profile. A broker cannot read borrowers' profiles (see Q3).

## 3. `applications/{applicationId}`

Required: `applicationId`, `borrowerId`, `status`, `createdAt`. No other top-level fields
allowed.

| Field                 | Type           | Values / notes                                              |
| --------------------- | -------------- | ----------------------------------------------------------- |
| `applicationId`       | string         | same as the document ID                                     |
| `borrowerId`          | string         | borrower's uid                                              |
| `borrowerName`        | string \| null | optional display name on the application (for broker views) |
| `brokerId`            | string \| null | assigned broker's uid; `null` if the borrower applied alone |
| `status`              | string         | see section 4                                               |
| `financialSpecs`      | object         | see below                                                   |
| `propertySpecs`       | object         | see below                                                   |
| `aiAssessment`        | object \| null | written by the AI service (section 5)                       |
| `underwriterApproval` | object \| null | written by the Core API on approval                         |
| `underwriterDecision` | object \| null | written by the Core API on rejection                        |
| `blockchainTx`        | object \| null | written by the Core API after settlement                    |
| `createdAt`           | string         | date-time                                                   |
| `updatedAt`           | string         | date-time, optional                                         |

**`financialSpecs`** (integer minor units; all listed fields required for new `APPLIED` applications)

| Field                              | Notes                                                                  |
| ---------------------------------- | ---------------------------------------------------------------------- |
| `grossIncomeMinorUnits`            | **annual** gross borrower income; retained for Core reporting, not AI DTI |
| `existingDebtMinorUnits`           | **monthly** existing debt repayments; equals `existingMonthlyDebtMinorUnits` |
| `depositMinorUnits`                | non-negative                                                          |
| `loanAmountMinorUnits`             | explicit positive requested principal; required by AI                 |
| `requestedTermMonths`              | 12 to 480 for AI assessment                                            |
| `netMonthlyIncomeMinorUnits`       | positive **after-tax monthly** income; supplied directly, not derived from annual gross |
| `monthlyExpensesMinorUnits`        | non-negative monthly expenses, excluding existing debt repayments     |
| `existingMonthlyDebtMinorUnits`    | non-negative monthly debt repayments; equals `existingDebtMinorUnits` |

**`propertySpecs`**

| Field                   | Required | Notes                         |
| ----------------------- | -------- | ----------------------------- |
| `askingPriceMinorUnits` | yes      |                               |
| `berRating`             | yes      | `A1`–`G` or `UNKNOWN`         |
| `county`                | yes      | county only, no town ("Cork") |
| `floorAreaSquareMetres` | no       | number                        |
| `bedrooms`              | no       | integer ≥ 0                   |
| `propertyType`          | no       | free text                     |

**`underwriterApproval`**: `approvedBy` (uid), `approvedAt`, `auditHash` (`0x` + 64 hex).
**`underwriterDecision`**: `decision` (`REJECTED`), `rejectedBy`, `rejectedAt`,
`rejectionHash`.
**`blockchainTx`**: `status` (`PENDING` \| `CONFIRMED` \| `FAILED`), `auditHash`, plus
optional `chainId`, `applicationIdHash`, `tokenId`, `auditTxHash`, `loanTxHash`,
`blockNumber`.

## 4. Lifecycle and who writes what

```text
APPLIED -> AI_DELIBERATED -> UNDERWRITER_APPROVED -> FUNDED -> CLOSED
                         \-> REJECTED
```

| Status                 | Set by                                           |
| ---------------------- | ------------------------------------------------ |
| `APPLIED`              | borrower or broker (client SDK)                  |
| `AI_DELIBERATED`       | AI service, after `aiAssessment` is complete     |
| `UNDERWRITER_APPROVED` | Core API (`POST …/settlement`), underwriter only |
| `REJECTED`             | Core API (`POST …/rejection`), underwriter only  |
| `FUNDED`               | Core API (`POST …/funding`), underwriter only    |
| `CLOSED`               | Core API (`POST …/closure`), underwriter only    |

**AL-Web never writes** `AI_DELIBERATED`, `UNDERWRITER_APPROVED`, `REJECTED`,
`underwriterApproval`, `underwriterDecision`, `blockchainTx` or `audit_logs` from the
browser. Approval and rejection go through the Core API (section 7).

## 5. `aiAssessment`

AL-Core requires only `recommendation` and `createdAt`; `valuation` and `affordability`
are open objects. The fields AL-Web reads come from the AI engine's output (version
`mock-0.2`, PR #11) and are **provisional** (`TEMP(AI-FIELDS)`).

| Field                                                 | Source  | Used by AL-Web for                                                            |
| ----------------------------------------------------- | ------- | ----------------------------------------------------------------------------- |
| `recommendation`                                      | AL-Core | `APPROVE` \| `CONDITIONALLY_APPROVE` \| `DECLINE`; provisional risk tier (D3) |
| `createdAt`, `modelVersion`, `creditMemo`             | AL-Core | audit console, credit memo (WEB-36)                                           |
| `valuation.estimatedValueMinorUnits`                  | AI      | asking price vs valuation (WEB-27)                                            |
| `valuation.ltvBps`, `currency`, `modelVersion`        | AI      | pipeline LTV; settlement request                                              |
| `affordability.dtiBps`                                | AI      | pipeline DTI (WEB-28)                                                         |
| `affordability.loanToIncomeMultiple`                  | AI      | pipeline LTI                                                                  |
| `affordability.baseAprBps`                            | AI      | base APR **before** any BER discount (for settlement)                         |
| `affordability.aprBps`                                | AI      | APR **after** any BER discount (see Q5)                                       |
| `affordability.monthlyRepaymentMinorUnits`            | AI      | DTI breakdown (WEB-28)                                                        |
| `affordability.disposableSurplusMinorUnits`           | AI      | DTI breakdown (WEB-28)                                                        |
| `affordability.stressTests[]`                         | AI      | +100/+200/+300 bps results (E5 stress test)                                   |
| `affordability.assumptions[]`, `isMock`, `warnings[]` | AI      | shown as notes on the AI screens                                              |

Engine definitions: LTV uses the lower of asking price and valuation;
DTI = (new monthly repayment + existing monthly debt repayments) ÷ net monthly
income. Under a rate shock, WEB-38 defines “unaffordable” as a negative
`disposableSurplusMinorUnits` in that shock's AI `stressTests` entry; zero
surplus is break-even. AL-Web uses the AI result rather than recalculating it
from annual gross income.

## 6. AL-Web pipeline row (`services/applicationMapper.js`)

Mock and live data both pass through `toPipelineRow(doc, usersById)`. Units are kept as
stored; formatting happens only in `utils/format.js`.

| Row field              | Source                                              | Missing →   |
| ---------------------- | --------------------------------------------------- | ----------- |
| `id`                   | `applicationId` (mock) or document ID (live)        | —           |
| `status`               | `status`                                            | —           |
| `borrowerName`         | `users/{borrowerId}.displayName` (`TEMP(Q3-NAMES)`) | `null`      |
| `brokerId`             | `brokerId`                                          | `null`      |
| `brokerName`           | `users/{brokerId}.displayName` (`TEMP(Q3-NAMES)`)   | `null`      |
| `location`             | `"Co. " + propertySpecs.county`                     | `null`      |
| `loanAmountMinorUnits` | explicit requested principal; legacy fallback is asking price − deposit | `null`      |
| `ltvBps`               | `aiAssessment.valuation.ltvBps`                     | `null` (D2) |
| `dtiBps`, `lti`        | `aiAssessment.affordability.*` (`TEMP(AI-FIELDS)`)  | `null` (D2) |
| `recommendation`       | `aiAssessment.recommendation`                       | `null`      |
| `riskTier`             | from recommendation (`TEMP(Q4-RISK)`, D3)           | `null`      |
| `submittedAt`          | `createdAt` (ISO string or Firestore Timestamp)     | `null`      |

Broker filter: `where('brokerId', '==', profile.uid)`, the same rule firestore.rules
enforces. Only an underwriter loads `users` for names.

### Loan file (`toLoanFile`, WEB-26, WEB-30)

`getApplication(profile, applicationId)` returns the pipeline row above plus `property`,
or `null` when the application cannot be shown. An unknown ID and another broker's
application both return `null` (D5); live mode treats Firestore `permission-denied` the
same way.

| `property` field        | Source                                | Missing → |
| ----------------------- | ------------------------------------- | --------- |
| `location`              | `"Co. " + propertySpecs.county`       | `null`    |
| `propertyType`          | `propertySpecs.propertyType`          | `null`    |
| `bedrooms`              | `propertySpecs.bedrooms`              | `null`    |
| `floorAreaSquareMetres` | `propertySpecs.floorAreaSquareMetres` | `null`    |
| `berRating`             | `propertySpecs.berRating`             | `null`    |

### Collateral and loan structure (`toLoanFile`, WEB-27, WEB-29)

| Field                                        | Source                                                                      | Missing →    |
| -------------------------------------------- | --------------------------------------------------------------------------- | ------------ |
| `collateral.askingPriceMinorUnits`           | `propertySpecs.askingPriceMinorUnits`                                       | `null`       |
| `collateral.valuationMinorUnits`             | `aiAssessment.valuation.estimatedValueMinorUnits`                           | `null` (D10) |
| `collateral.valuationModelVersion`           | `aiAssessment.valuation.modelVersion`                                       | `null`       |
| `collateral.isMockValuation`                 | `aiAssessment.isMock === true`                                              | `false`      |
| `collateral.ltvBps`                          | `aiAssessment.valuation.ltvBps` (same as the pipeline row)                  | `null`       |
| `loanStructure.purchasePriceMinorUnits`      | `propertySpecs.askingPriceMinorUnits`                                       | `null`       |
| `loanStructure.depositMinorUnits`            | `financialSpecs.depositMinorUnits`                                          | `null`       |
| `loanStructure.loanAmountMinorUnits`         | explicit requested principal; legacy fallback is asking price − deposit     | `null`       |
| `loanStructure.termMonths`                   | `financialSpecs.requestedTermMonths`                                        | `null`       |
| `loanStructure.aprBps`                       | `aiAssessment.affordability.aprBps` (`TEMP(AI-FIELDS)`)                     | `null`       |
| `loanStructure.monthlyRepaymentMinorUnits`   | `aiAssessment.affordability.monthlyRepaymentMinorUnits` (`TEMP(AI-FIELDS)`) | `null`       |
| `dtiBreakdown.netMonthlyIncomeMinorUnits`    | `financialSpecs.netMonthlyIncomeMinorUnits`                                 | `null`       |
| `dtiBreakdown.monthlyRepaymentMinorUnits`    | `aiAssessment.affordability.monthlyRepaymentMinorUnits`                     | `null` (D2)  |
| `dtiBreakdown.existingMonthlyDebtMinorUnits` | `existingMonthlyDebtMinorUnits`, else `existingDebtMinorUnits`              | `null`       |
| `dtiBreakdown.monthlyExpensesMinorUnits`     | `financialSpecs.monthlyExpensesMinorUnits`                                  | `null`       |
| `dtiBreakdown.dtiBps`                        | `aiAssessment.affordability.dtiBps` (same as the pipeline row)              | `null` (D2)  |
| `dtiBreakdown.disposableSurplusMinorUnits`   | `aiAssessment.affordability.disposableSurplusMinorUnits`                    | `null` (D2)  |

AL-Web calculates only the difference between asking price and valuation (in cents and as
a share of the valuation) and the deposit as a share of the purchase price. It does not
calculate LTV (D8).

**DTI breakdown (WEB-28):** the card lists net monthly income, the AI's proposed
repayment, existing debt repayments and their total, the AI's DTI, living expenses and
the AI's disposable surplus, with a bar of income by use (values also as text). AL-Web
only adds the repayment and existing debt for the total; it does not calculate the DTI
(D2). Applications without `netMonthlyIncomeMinorUnits` (older than #22) say the income
is not recorded.

### Credit memorandum (`toLoanFile`, WEB-36)

| Field                     | Source                                           | Missing → |
| ------------------------- | ------------------------------------------------ | --------- |
| `creditMemo`              | `null` when `aiAssessment.creditMemo` is missing | `null`    |
| `creditMemo.text`         | `aiAssessment.creditMemo` (shown in full)        | `null`    |
| `creditMemo.modelVersion` | `aiAssessment.modelVersion`                      | `null`    |
| `creditMemo.generatedAt`  | `aiAssessment.createdAt`                         | `null`    |
| `creditMemo.isMock`       | `aiAssessment.isMock === true`                   | `false`   |

The audit console (`/applications/{id}/audit`) shows the memo with the model version, the
date and a "Mock AI output" label while `isMock` is true. Per-agent output for WEB-32 to
WEB-35 does not exist yet, so that part is a labelled placeholder (D7).

### Agent committee (`toCommittee`, WEB-32 to WEB-35)

The audit console shows the AI committee: the decision (WEB-33), then each agent in the
order it ran with its output (WEB-32), its decision trail in a collapsed list (WEB-34)
and the model that produced it (WEB-35). Built by `services/committeeMapper.js`.

| Field                                     | Source                                                            | Missing →     |
| ----------------------------------------- | ----------------------------------------------------------------- | ------------- |
| `committee`                               | `null` until the AI has run                                       | `null`        |
| `decision.label`                          | `aiAssessment.recommendation` in words (`REFER` included)         | `null`        |
| `decision.rationale`                      | `aiAssessment.rationale`                                          | `[]`          |
| `decision.verdicts`                       | counts of the agents' `committee[].verdict`                       | `null`        |
| `agents[]` order                          | `aiAssessment.committeeTrace`; agents not in it come last         | default order |
| `agents[].outputs`                        | the agent's own fields (valuation, affordability, market context) | `null` values |
| `agents[].verdict`, `summary`, `findings` | `aiAssessment.committee[]` (`TEMP(AI-COMMITTEE)`)                 | `null` / `[]` |
| `agents[].model`                          | `aiAssessment.llmTelemetry[task]` (`TEMP(AI-TELEMETRY)`)          | `null`        |

- **Agents and LLM tasks** (`committee_graph.py`): Valuation agent `valuation_reviewer`,
  Affordability agent `credit_committee`, Market search agent none (web search and rules),
  Strategist agent `memo_writer`.
- **Model location** from the provider name (`llm_routing.json`): `ollama_*` local,
  `cloud_*` cloud, `deterministic` rule-based (no LLM). A fallback is shown with its
  error count.
- **Proposed to the AI engine (`TEMP(AI-COMMITTEE)`):** one `committee` entry per agent
  with `agent`, `verdict` (`PASS`, `FLAG` or `FAIL`), `summary` and ordered `findings`.
  Until it exists, the page says verdicts and trails are not provided yet.
- The decision is labelled as the AI's recommendation; the underwriter decides.

### Timeline (`toTimeline`, WEB-31)

AL-Web reads `audit_logs` with `where('applicationId', '==', id)`, only after the loan file
itself has loaded (so never for an application the user cannot open, D5). Each event has
`type`, `label`, `at` (ISO date-time or `null`), `actor` and `reason`, oldest first.

| Event                        | Source                                                                              | Missing →           |
| ---------------------------- | ----------------------------------------------------------------------------------- | ------------------- |
| Application submitted        | application `createdAt` (no audit log; actor unknown, shown "—")                    | not listed          |
| AI assessment completed      | `AI_ASSESSMENT_CREATED` log; until then `aiAssessment.createdAt` (`TEMP(AI-AUDIT)`) | not listed          |
| Approved by underwriter      | `UNDERWRITER_APPROVED` log (`approval-{applicationId}`)                             | not listed          |
| Rejected by underwriter      | `UNDERWRITER_REJECTED` log (`rejection-{applicationId}`)                            | not listed          |
| Settlement recorded on-chain | `LEDGER_SETTLEMENT_CONFIRMED` log (`settlement-{applicationId}`)                    | not listed          |
| Loan funded                  | `LOAN_FUNDED` log (`funding-{applicationId}`)                                       | "Date not recorded" |
| Loan closed                  | `LOAN_CLOSED` log (`closure-{applicationId}`)                                       | "Date not recorded" |

- **Date and time:** shown in Irish time (Europe/Dublin), e.g. "11 Oct 2026, 11:15".
- **Actor:** AL-Core audit logs are written by underwriters. An underwriter sees the name
  from `users/{actorUid}`; a broker sees "Underwriter" (Q3). The AI event shows "AI engine".
- **Rejection reason:** `details.reason` of the rejection log, shown to underwriters only
  (D14).
- "Loan funded" and "Loan closed" are added without a date only when the status is
  `FUNDED` / `CLOSED` and the event is missing; AL-Web never guesses a date.

### Stress test (`utils/stressTest.js`, WEB-37, WEB-39, WEB-40)

Underwriter only. Uses the pipeline rows (live, as WEB-24) and simulates in AL-Web (D13).

- **Active portfolio:** `AI_DELIBERATED`, `UNDERWRITER_APPROVED` and `FUNDED` applications
  that have an AI LTV. Applications not yet assessed and closed or rejected ones are left
  out and counted.
- **Market downturn (WEB-39):** simulated LTV = AI `ltvBps` / (1 - value fall), for a whole
  fall from 0% to 50%. No loan amount is needed (Q1). An application moves into a higher
  band when its simulated LTV crosses a pipeline LTV band limit; negative equity means a
  simulated LTV above 100% (10000 bps).
- **Interest-rate shock (WEB-37):** a slider from +100 to +300 bps in 25 bps steps. Each
  repayment is recalculated with the standard amortisation formula at the AI `aprBps` plus
  the increase, on the explicit requested principal (legacy fallback: asking price - deposit)
  and `requestedTermMonths`. A test checks that the formula gives the AI engine's own
  `stressTests` repayments to the cent. The pipeline row now also carries `termMonths`,
  `aprBps` and `monthlyRepaymentMinorUnits` (`TEMP(AI-FIELDS)` for the AI names).
- **Before/after bars (WEB-40):** each simulation shows the value now (AI) and the simulated
  value as a pair of bars per application, with the values as text. Plain bars, no chart
  library (`components/BeforeAfterBars.jsx`); they update when the inputs change.
- **Unaffordable under the shock (WEB-38):** the AI's own result, not simulated. At
  +100, +200 and +300 bps (the AI `stressTests` levels) an application is unaffordable
  when that test's `disposableSurplusMinorUnits` is negative; zero is break-even, as
  defined in section 5. The page counts them and marks each row "Unaffordable" or
  "Affordable" (in words).
  Between the levels (e.g. +125 bps) it says the AI result exists only at those three.
  The pipeline row carries `disposableSurplusMinorUnits` and `aiStressTests`
  (`rateIncreaseBps`, `disposableSurplusMinorUnits`) (`TEMP(AI-FIELDS)` for the names).
- **CSV export (WEB-41):** one "Download CSV" per simulation, with the rows of its table
  at the current input: `stress-test-rate-shock-200bps-YYYY-MM-DD.csv` and
  `stress-test-downturn-10pct-YYYY-MM-DD.csv`. RFC 4180, UTF-8 with a byte order mark;
  euros and percentages as plain numbers with 2 decimals; missing values empty, never 0.
  Column names say "AI" or "Simulated" (D13). Borrower names that start with `=`, `+`,
  `-` or `@` get a leading apostrophe so a spreadsheet never runs them as formulas.

## 7. Core API calls AL-Web will make (WEB-42, WEB-43)

Base URL from `VITE_CORE_API_URL` (local: `http://localhost:8000`). Every call sends
`Authorization: Bearer <Firebase ID token>`. The approve/reject actions are shown only to
an underwriter; the API re-checks the role.

### `POST /v1/applications/{applicationId}/settlement`

Allowed only when the application is `AI_DELIBERATED`. Example request
(from integration-api.md):

```json
{
  "approvedAt": "2026-11-05T16:00:00Z",
  "creditMemo": "Approved after income and collateral review.",
  "valuation": {
    "estimatedValueMinorUnits": 42000000,
    "currency": "EUR",
    "modelVersion": "avm-1.0",
    "ltvBps": 7500
  },
  "loan": {
    "principalMinorUnits": 35000000,
    "baseAprBps": 350,
    "termMonths": 360,
    "berRating": "A2",
    "recipientAddress": "0x1111111111111111111111111111111111111111"
  }
}
```

Where AL-Web takes each value:

| Request field              | AL-Web source                                             | Status |
| -------------------------- | --------------------------------------------------------- | ------ |
| `approvedAt`               | time of the underwriter's confirmation, with zone         | agreed |
| `creditMemo`               | `aiAssessment.creditMemo`, as reviewed by the underwriter | agreed |
| `valuation`                | `aiAssessment.valuation` (same four fields)               | agreed |
| `loan.principalMinorUnits` | `financialSpecs.loanAmountMinorUnits` (legacy fallback: `askingPriceMinorUnits - depositMinorUnits`) | agreed (Q1) |
| `loan.baseAprBps`          | `aiAssessment.affordability.baseAprBps` (pre-BER discount; `aprBps + 25` on legacy A1–A3 docs) | agreed (Q5) |
| `loan.termMonths`          | `financialSpecs.requestedTermMonths`                      | agreed |
| `loan.berRating`           | `propertySpecs.berRating`                                 | agreed |
| `loan.recipientAddress`    | `users/{borrowerId}.walletAddress` (underwriter read)     | agreed |

Example response:

```json
{
  "applicationId": "APP-10042",
  "status": "CONFIRMED",
  "chainId": 31337,
  "auditHash": "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "applicationIdHash": "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "tokenId": "42",
  "auditTxHash": "0xcccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "loanTxHash": "0xdddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
  "blockNumber": 12
}
```

A retry must send the **same body**, including `approvedAt`. `auditTxHash` or
`loanTxHash` may be `null` on a successful retry.

### `POST /v1/applications/{applicationId}/rejection`

Allowed only when the application is `AI_DELIBERATED`. The reason stays in a restricted
audit log, not on-chain.

```json
{
  "rejectedAt": "2026-11-05T16:00:00Z",
  "reason": "The verified affordability assessment does not meet the lending criteria."
}
```

```json
{
  "applicationId": "APP-10042",
  "status": "REJECTED",
  "rejectionHash": "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "idempotentRetry": false
}
```

### `POST /v1/applications/{applicationId}/funding`

Allowed only when the application is `UNDERWRITER_APPROVED` with `blockchainTx.status == "CONFIRMED"`.

```json
{
  "fundedAt": "2026-11-06T10:00:00Z",
  "disbursementReference": "SEPA-2026-00042",
  "notes": "Funds released to solicitor escrow."
}
```

### `POST /v1/applications/{applicationId}/closure`

Allowed only when the application is `FUNDED`.

```json
{
  "closedAt": "2026-12-01T15:00:00Z",
  "reason": "Loan repaid in full."
}
```

### Errors AL-Web must show explicitly

| HTTP | `detail.code`                                                                                                                                                 | AL-Web action                                                |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| 401  | `AUTH_REQUIRED`, `INVALID_TOKEN`                                                                                                                              | ask the user to sign in again                                |
| 403  | `UNDERWRITER_REQUIRED`, `APPLICATION_FORBIDDEN`, `ROLE_REQUIRED`                                                                                              | "Not authorised" message                                     |
| 404  | `APPLICATION_NOT_FOUND`                                                                                                                                       | "Application not found"                                      |
| 409  | `APPLICATION_NOT_READY`, `APPLICATION_INVALID`, `APPROVAL_ALREADY_RECORDED`, `DECISION_ALREADY_RECORDED`, `FUNDING_ALREADY_RECORDED`, `CLOSURE_ALREADY_RECORDED`, `ON_CHAIN_AUDIT_MISMATCH`, `ON_CHAIN_LOAN_MISMATCH` | refresh the application; never retry with a changed decision |
| 422  | validation error, `INVALID_AUDIT_PAYLOAD`                                                                                                                     | show the field problem                                       |
| 502  | `LEDGER_SETTLEMENT_FAILED`                                                                                                                                    | offer "Retry" with the same payload                          |

## 8. Decisions (AL-Web)

| #   | Decision                                                                                                                                              |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | AL-Web uses AL-Core's uppercase status codes everywhere; no translation layer                                                                         |
| D2  | LTV, LTI, DTI and risk show "—" until the AI has run; AL-Web does not calculate them                                                                  |
| D3  | Until the AI returns a risk tier, AL-Web derives one from the recommendation: APPROVE → Low, CONDITIONALLY_APPROVE → Medium, DECLINE → High           |
| D4  | Mocks include one sample per status, including a `REJECTED` application                                                                               |
| D5  | A broker opening another broker's application sees the same "Application not found" as for an unknown ID (11 Nov)                                     |
| D6  | WEB-26 and WEB-30 are delivered together (11 Nov)                                                                                                     |
| D7  | The loan file shows labelled placeholders for sections built in later stories (WEB-27, 28, 29, 31) (11 Nov)                                           |
| D8  | The collateral card shows only the AI's LTV (on the lower of asking price and valuation); AL-Web does not calculate LTV on the asking price (11 Nov)  |
| D9  | The asking-price badge is neutral until the AI sends a structured overvaluation flag (`TEMP(AI-OVERVALUED)`) (11 Nov)                                 |
| D10 | Before the AI has run, the collateral card shows the asking price and "Valuation pending AI assessment" (11 Nov)                                      |
| D11 | Loan structure shows the AI's `aprBps` as "Indicative rate (AI)"; it already includes any BER discount. The settlement base rate is still Q5 (11 Nov) |
| D12 | The deposit is shown with its share of the purchase price (deposit ÷ price) (11 Nov)                                                                  |
| D13 | Stress-test figures are what-if simulations calculated in AL-Web, always labelled "simulated"; official ratios stay the AI's (29 Nov)                 |
| D14 | The rejection reason on the timeline is shown to underwriters only, until the group confirms the assigned broker may see it (WEB-31) (05 Dec)         |

## 9. Open questions

| #   | Question                                               | Owner      |
| --- | ------------------------------------------------------ | ---------- |
| Q4  | Will the AI return a risk tier, and with which values? | AI + group |

Resolved:

- **Q1:** `principalMinorUnits` uses `financialSpecs.loanAmountMinorUnits` when stored, otherwise `askingPriceMinorUnits - depositMinorUnits`.
- **Q2:** `grossIncomeMinorUnits` is **annual** gross income; `existingDebtMinorUnits` is **monthly** existing debt repayment.
- **Q3:** `applications/{applicationId}.borrowerName` (optional string) lets assigned brokers read the borrower's display name while keeping `users/{uid}` restricted.
- **Q5:** `aiAssessment.affordability.baseAprBps` carries the pre-BER-discount APR for `loan.baseAprBps` in settlement requests.
- **AI/Core input alignment:** new `APPLIED` applications require the AI's explicit principal, net monthly income, monthly expenses and monthly debt fields. Gross annual income is not converted into net monthly income.
- Statuses (`REJECTED` added, uppercase), who calculates LTV/LTI/DTI (the AI engine).

## 10. Temporary items register

| Tag                   | What is temporary                                                  | Files                                                                                                                   | Permanent when                             |
| --------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| `TEMP(Q3-NAMES)`      | names from `users/{uid}`; mock mode shows them to brokers          | `services/applicationMapper.js`, `services/applicationService.js`                                                       | Q3 answered                                |
| `TEMP(Q4-RISK)`       | risk tier derived from the recommendation (D3)                     | `services/applicationMapper.js`, `utils/statuses.js`                                                                    | Q4 answered                                |
| `TEMP(AI-FIELDS)`     | `affordability.dtiBps`, `loanToIncomeMultiple` names               | `services/applicationMapper.js`                                                                                         | AI's Core-aligned version merged           |
| `TEMP(AI-MOCK)`       | mock `aiAssessment` generated by `mock-0.2` from translated inputs | `services/applicationService.js`, `mocks/README.md`                                                                     | mocks regenerated with that version        |
| `TEMP(AI-OVERVALUED)` | neutral asking-price badge; no warning colour (D9)                 | `components/CollateralCard.jsx`                                                                                         | AI returns a structured overvaluation flag |
| `TEMP(AI-AUDIT)`      | AI event from `aiAssessment.createdAt` (no AI audit log yet)       | `services/applicationMapper.js`, `mocks/README.md`                                                                      | AI writes `AI_ASSESSMENT_CREATED`          |
| `TEMP(AI-COMMITTEE)`  | per-agent verdict, summary and findings (proposed shape)           | `services/committeeMapper.js`, `mocks/README.md`                                                                        | AI writes `committee`                      |
| `TEMP(AI-TELEMETRY)`  | agent to `llmTelemetry` task mapping, read from the AI code        | `services/committeeMapper.js`                                                                                           | AI confirms the mapping                    |

Resolved: `TEMP(OLD-MOCKS)` (`formatEuro` removed in WEB-08).

## 11. Mock data

`web/src/mocks/` holds 8 applications (one per status, plus a second `APPLIED` and
`AI_DELIBERATED`) and 12 users. Both files were checked against AL-Core's JSON schemas on
11 Nov 2026: **0 errors** (users checked with the mock-only `password` field removed).
Details and temporary notes: `web/src/mocks/README.md`.

## Change log

| Version | Date        | Change                                                                                          |
| ------- | ----------- | ----------------------------------------------------------------------------------------------- |
| v0.1    | Oct 2026    | AL-Web draft: lowercase statuses, euros and percentages                                         |
| v0.2    | 11 Nov 2026 | Aligned with AL-Core schemas and API; AI fields; mapping; decisions D1–D4; Q1–Q5; TEMP register |
| v0.3    | 11 Nov 2026 | Loan file mapping (WEB-26, WEB-30); decisions D5–D7                                             |
| v0.4    | 11 Nov 2026 | Collateral and loan structure mapping (WEB-27, WEB-29); decisions D8–D12; `TEMP(AI-OVERVALUED)` |
| v0.5    | 27 Nov 2026 | Credit memorandum mapping for the audit console (WEB-36)                                        |
| v0.6    | 29 Nov 2026 | Stress test: market downturn (WEB-39); decision D13                                             |
| v0.7    | 29 Nov 2026 | Stress test: interest-rate shock (WEB-37); rate inputs on the pipeline row                      |
| v0.8    | 30 Nov 2026 | Stress test: before/after bars (WEB-40)                                                         |
| v0.9    | 03 Dec 2026 | Resolve Q1, Q2, Q3, Q5 (`borrowerName`, periods, `baseAprBps`); document `/funding` and `/closure` |
| v0.10   | 05 Dec 2026 | Loan file timeline from `audit_logs` (WEB-31); decision D14; `TEMP(AI-AUDIT)`                   |
| v0.11   | 17 Dec 2026 | Stress test: unaffordable under the shock (WEB-38), CSV export (WEB-41)                         |
| v0.12   | 17 Dec 2026 | Loan file DTI breakdown (WEB-28); `TEMP(Q2-PERIOD)` removed (Q2 answered)                       |
| v0.13   | 20 Dec 2026 | AI agent committee on the audit console (WEB-32 to WEB-35)                                      |
