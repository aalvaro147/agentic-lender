"""Firestore adapter: APPLIED -> aiAssessment -> AI_DELIBERATED.

Admin SDK writes bypass security rules, so state checks run inside a
transaction. Never read or write blockchainTx, underwriter* fields, or
final approval/rejection statuses.
"""
import logging
import os
from typing import Any, Protocol

from pydantic import ValidationError

from .avm import AvmError, AvmModel
from .mock_service import assess
from .schemas import AssessmentInput
from .valuation import ASKING_KEY, LOAN_KEY, build_valuation  # noqa: F401

log = logging.getLogger("al_ai_engine.adapter")

COLLECTION = "applications"
PENDING_STATUS = "APPLIED"
DONE_STATUS = "AI_DELIBERATED"


class ApplicationStore(Protocol):
    def list_applied_ids(self) -> list[str]: ...
    def get(self, application_id: str) -> dict[str, Any] | None: ...
    def save_assessment_and_advance(self, application_id: str, assessment: dict[str, Any]) -> bool: ...


class InMemoryStore:
    def __init__(self, docs: dict[str, dict[str, Any]]) -> None:
        self.docs = docs

    def list_applied_ids(self) -> list[str]:
        return [
            k for k, v in self.docs.items()
            if v.get("status") == PENDING_STATUS and not v.get("aiAssessment")
        ]

    def get(self, application_id: str) -> dict[str, Any] | None:
        return self.docs.get(application_id)

    def save_assessment_and_advance(self, application_id: str, assessment: dict[str, Any]) -> bool:
        doc = self.docs[application_id]
        if doc.get("status") != PENDING_STATUS or doc.get("aiAssessment"):
            return False
        doc["aiAssessment"] = assessment
        doc["status"] = DONE_STATUS
        return True


class FirestoreStore:
    def __init__(self) -> None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        self._fs = firestore
        if not firebase_admin._apps:
            cred = credentials.Certificate(os.environ["FIREBASE_SERVICE_ACCOUNT_PATH"])
            firebase_admin.initialize_app(cred)
        self._db = firestore.client()
        self._col = self._db.collection(COLLECTION)

    def list_applied_ids(self) -> list[str]:
        from google.cloud.firestore import FieldFilter

        query = self._col.where(filter=FieldFilter("status", "==", PENDING_STATUS))
        return [d.id for d in query.stream()]

    def get(self, application_id: str) -> dict[str, Any] | None:
        snap = self._col.document(application_id).get()
        return snap.to_dict() if snap.exists else None

    def save_assessment_and_advance(self, application_id: str, assessment: dict[str, Any]) -> bool:
        transaction = self._db.transaction()
        ref = self._col.document(application_id)
        fs = self._fs

        @fs.transactional
        def _txn(txn) -> bool:
            snap = ref.get(transaction=txn)
            if not snap.exists:
                return False
            current = snap.to_dict() or {}
            if current.get("status") != PENDING_STATUS or current.get("aiAssessment"):
                return False
            txn.update(
                ref,
                {
                    "aiAssessment": assessment,
                    "status": DONE_STATUS,
                    "updatedAt": fs.SERVER_TIMESTAMP,
                },
            )
            return True

        return _txn(transaction)


def _validate(doc: dict[str, Any], application_id: str) -> AssessmentInput:
    return AssessmentInput.model_validate({
        "applicationId": application_id,
        "financialSpecs": doc.get("financialSpecs") or {},
        "propertySpecs": doc.get("propertySpecs") or {},
    })


def process_application(
    store: ApplicationStore,
    application_id: str,
    avm: AvmModel | None = None,
) -> str:
    doc = store.get(application_id)
    if doc is None:
        return "skipped"
    if doc.get("status") != PENDING_STATUS or doc.get("aiAssessment"):
        return "skipped"

    try:
        inp = _validate(doc, application_id)
    except ValidationError as exc:
        log.warning("%s: invalid input, left in %s: %s", application_id, PENDING_STATUS, exc.errors())
        return "invalid"

    valuation = None
    if avm is not None:
        try:
            valuation = build_valuation(avm, inp.model_dump(mode="json"))
        except (AvmError, KeyError, TypeError, ZeroDivisionError, ValueError) as exc:
            log.error("%s: valuation failed, left in %s: %s", application_id, PENDING_STATUS, exc)
            return "valuation_failed"

    assessment = assess(inp, valuation=valuation).model_dump(mode="json")
    return "assessed" if store.save_assessment_and_advance(application_id, assessment) else "skipped"


def run_once(store: ApplicationStore, avm: AvmModel | None = None) -> dict[str, str]:
    results: dict[str, str] = {}
    for app_id in store.list_applied_ids():
        try:
            results[app_id] = process_application(store, app_id, avm)
        except Exception:  # noqa: BLE001
            log.exception("%s: unexpected error, left in %s", app_id, PENDING_STATUS)
            results[app_id] = "error"
    return results


async def poll_loop(store: ApplicationStore, get_avm, interval: float = 10.0) -> None:
    import asyncio

    log.info("polling %s where status == %s every %ss", COLLECTION, PENDING_STATUS, interval)
    while True:
        try:
            await asyncio.to_thread(run_once, store, get_avm())
        except Exception:  # noqa: BLE001
            log.exception("poll cycle failed; retrying in %ss", interval)
        await asyncio.sleep(interval)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sample = {
        "APP-0001": {
            "status": "APPLIED",
            "borrowerId": "ignored-by-engine",
            "financialSpecs": {
                "loanAmountMinorUnits": 280000,
                "requestedTermMonths": 300,
                "netMonthlyIncomeMinorUnits": 650000,
                "monthlyExpensesMinorUnits": 180000,
                "existingMonthlyDebtMinorUnits": 20000,
            },
            "propertySpecs": {
                "askingPriceMinorUnits": 350000,
                "berRating": "B2",
                "county": "Dublin",
            },
        },
        "APP-0002": {"status": "APPLIED", "financialSpecs": {}, "propertySpecs": {}},
    }
    store = InMemoryStore(sample)
    print(run_once(store))
    print(sample["APP-0001"]["status"], sample["APP-0001"]["aiAssessment"]["recommendation"])
