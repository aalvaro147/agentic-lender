"""Write one demo APPLIED application to Firestore and wait for the AI poller.

Uses the same settings as the AI engine (emulator or live project):
  emulator: FIRESTORE_EMULATOR_HOST + FIREBASE_PROJECT_ID
  live:     FIREBASE_SERVICE_ACCOUNT_PATH (+ optional FIREBASE_PROJECT_ID)

  py scripts\\firestore_demo_seed.py                 # seed APP-DEMO-001 and wait 60 s
  py scripts\\firestore_demo_seed.py --id APP-DEMO-002 --wait 0
  py scripts\\firestore_demo_seed.py --delete        # remove the demo doc

Only touches the given demo document ID. Never use on real applications.
"""
import argparse
import sys
import time

from al_ai_engine.firestore_adapter import COLLECTION, DONE_STATUS, PENDING_STATUS, FirestoreStore

DEMO_DOC = {
    "status": PENDING_STATUS,
    "financialSpecs": {
        "loanAmountMinorUnits": 25_000_000,
        "requestedTermMonths": 360,
        "netMonthlyIncomeMinorUnits": 550_000,
        "monthlyExpensesMinorUnits": 180_000,
        "existingMonthlyDebtMinorUnits": 0,
    },
    "propertySpecs": {
        "askingPriceMinorUnits": 30_000_000,
        "berRating": "B2",
        "county": "Dublin",
        "propertyType": "Semi-D",
        "floorAreaSqM": 95.0,
        "bedrooms": 3,
    },
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default="APP-DEMO-001")
    ap.add_argument("--wait", type=int, default=60, help="seconds to wait for the poller (0 = no wait)")
    ap.add_argument("--delete", action="store_true")
    args = ap.parse_args(argv)

    store = FirestoreStore()
    ref = store._db.collection(COLLECTION).document(args.id)

    if args.delete:
        ref.delete()
        print(f"deleted {COLLECTION}/{args.id}")
        return 0

    ref.set(DEMO_DOC)  # overwrite: resets a previously assessed demo doc to APPLIED
    print(f"wrote {COLLECTION}/{args.id} with status={PENDING_STATUS}")
    deadline = time.time() + args.wait
    while time.time() < deadline:
        doc = ref.get().to_dict() or {}
        if doc.get("status") == DONE_STATUS and doc.get("aiAssessment"):
            a = doc["aiAssessment"]
            v = a["valuation"]
            print(f"status={DONE_STATUS} recommendation={a['recommendation']} "
                  f"source={v.get('valuationSource')} estimate={v['estimatedValueMinorUnits']} "
                  f"ltvBps={v['ltvBps']}")
            return 0
        time.sleep(2)
    if args.wait:
        print(f"no aiAssessment after {args.wait}s: is the AI engine running with AI_SYNC_ENABLED=true?")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
