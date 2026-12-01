"""Firestore adapter: APPLIED -> aiAssessment -> AI_DELIBERATED.

Admin SDK writes bypass security rules, so state checks run inside a
transaction. Never read or write blockchainTx, underwriter* fields, or
final approval/rejection statuses.
"""
import logging
import os
from functools import lru_cache
from typing import Protocol

from pydantic import ValidationError

from .avm import AvmError, AvmModel, features_from_property_specs
from .committee_graph import run_committee_assessment
from .schemas import AssessmentInput, Valuation

log = logging.getLogger("al_ai_engine.adapter")

ASKING_KEY = "askingPriceMinorUnits"
LOAN_KEY = "loanAmountMinorUnits"


class ApplicationStore(Protocol):
    def list_applied_ids(self) -> list[str]: ...
    def get(self, application_id: str) -> dict | None: ...
    def save_assessment_and_advance(self, application_id: str, assessment: dict) -> bool: ...


class InMemoryStore:
    """Local mode: no Firebase keys needed."""

    def __init__(self, docs: dict[str, dict]):
        self.docs = docs

    def list_applied_ids(self):
        return [i for i, d in self.docs.items() if d.get("status") == "APPLIED"]

    def get(self, application_id):
        return self.docs.get(application_id)

    def save_assessment_and_advance(self, application_id, assessment):
        doc = self.docs[application_id]
        if doc.get("status") != "APPLIED" or doc.get("aiAssessment"):
            return False
        doc["aiAssessment"] = assessment
        doc["status"] = "AI_DELIBERATED"
        return True


class FirestoreStore:
    """Requires `pip install firebase-admin` and FIREBASE_SERVICE_ACCOUNT_PATH."""

    def __init__(self):
        import firebase_admin
        from firebase_admin import credentials, firestore

        self._fs = firestore
        if not firebase_admin._apps:
            cred = credentials.Certificate(os.environ["FIREBASE_SERVICE_ACCOUNT_PATH"])
            firebase_admin.initialize_app(cred)
        self._db = firestore.client()
        self._col = self._db.collection("applications")

    def list_applied_ids(self):
        return [d.id for d in self._col.where("status", "==", "APPLIED").stream()]

    def get(self, application_id):
        snap = self._col.document(application_id).get()
        return snap.to_dict() if snap.exists else None

    def save_assessment_and_advance(self, application_id, assessment):
        ref = self._col.document(application_id)
        transaction = self._db.transaction()

        @self._fs.transactional
        def _txn(txn):
            snap = ref.get(transaction=txn)
            if not snap.exists:
                return False
            current = snap.to_dict() or {}
            if current.get("status") != "APPLIED" or current.get("aiAssessment"):
                return False
            txn.update(
                ref,
                {
                    "aiAssessment": assessment,
                    "status": "AI_DELIBERATED",
                    "updatedAt": self._fs.SERVER_TIMESTAMP,
                },
            )
            return True

        return _txn(transaction)


@lru_cache(maxsize=1)
def _flag_name() -> str:
    names = [n for n in Valuation.model_fields if "overvalu" in n.lower()]
    if len(names) != 1:
        raise RuntimeError(f"expected one overvaluation flag on Valuation, found {names}")
    return names[0]


def _round_div(numerator: int, denominator: int) -> int:
    if denominator == 0:
        raise ZeroDivisionError("denominator is zero")
    if numerator >= 0:
        return (numerator + denominator // 2) // denominator
    return -((-numerator + denominator // 2) // denominator)


def build_valuation(avm: AvmModel, application: dict) -> dict:
    prop = application["propertySpecs"]
    fin = application["financialSpecs"]
    v = avm.predict(**features_from_property_specs(prop))
    asking = int(prop[ASKING_KEY])
    loan = int(fin[LOAN_KEY])
    basis = min(asking, v.estimate_minor)

    raw = {
        "modelVersion": v.model_version,
        "estimatedValueMinorUnits": v.estimate_minor,
        "valueLowMinorUnits": v.low_minor,
        "valueHighMinorUnits": v.high_minor,
        "errorBandBps": v.error_band_bps,
        "errorBandMeaning": "median absolute % error on held-out test set",
        "targetMeaning": "Daft.ie asking-price model, not a professional valuation",
        "askingVsEstimateBps": _round_div((asking - v.estimate_minor) * 10_000, v.estimate_minor),
        "ltvBps": _round_div(loan * 10_000, basis),
        "valuationSource": "AVM",
        "currency": "EUR",
        _flag_name(): asking > v.high_minor,
    }

    required = {n for n, f in Valuation.model_fields.items() if f.is_required()}
    missing = sorted(required - set(raw))
    if missing:
        raise RuntimeError(f"build_valuation does not supply {missing}")
    return Valuation(**{k: val for k, val in raw.items() if k in Valuation.model_fields}).model_dump()


def _assessment(doc: dict, application_id: str, valuation: dict | None) -> dict:
    inp = AssessmentInput.model_validate(
        {
            "applicationId": application_id,
            "financialSpecs": doc["financialSpecs"],
            "propertySpecs": doc["propertySpecs"],
        }
    )
    return run_committee_assessment(inp, valuation=valuation, is_mock=True).model_dump(
        mode="json"
    )


def process_application(
    store: ApplicationStore,
    application_id: str,
    avm: AvmModel | None = None,
) -> str:
    doc = store.get(application_id)
    if doc is None:
        return "skipped"
    if doc.get("status") != "APPLIED" or doc.get("aiAssessment"):
        return "skipped"

    valuation = None
    if avm is not None:
        try:
            valuation = build_valuation(avm, doc)
        except (AvmError, KeyError, TypeError, ZeroDivisionError, ValueError) as exc:
            log.error("%s: valuation failed, left in APPLIED: %s", application_id, exc)
            return "valuation_failed"

    try:
        assessment = _assessment(doc, application_id, valuation)
    except (ValidationError, KeyError, TypeError, ValueError) as exc:
        log.warning("%s: invalid input, left in APPLIED: %s", application_id, exc)
        return "invalid"

    return "assessed" if store.save_assessment_and_advance(application_id, assessment) else "skipped"


def run_once(store: ApplicationStore, avm: AvmModel | None = None) -> dict[str, str]:
    return {i: process_application(store, i, avm) for i in store.list_applied_ids()}