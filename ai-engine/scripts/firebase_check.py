"""READ-ONLY Firebase diagnostic for the AI engine. Writes nothing.

Run it in the SAME terminal (same $env: values) you start uvicorn from:
  py scripts\\firebase_check.py

It walks the exact path the poller uses and stops at the first broken step:
  1. env vars  2. credentials file  3. connect + read  4. what is in `applications`
  5. would the poller pick up / accept each APPLIED doc
"""
import json
import os
import sys
from collections import Counter

OK, BAD, WARN = "[ OK ]", "[FAIL]", "[WARN]"


def show(tag, msg):
    print(f"{tag} {msg}")


def main() -> int:
    print("== 1. Environment (this terminal only; $env: values do not carry to other terminals)")
    for k in ("AI_SYNC_ENABLED", "FIRESTORE_EMULATOR_HOST", "FIREBASE_SERVICE_ACCOUNT_PATH",
              "FIREBASE_PROJECT_ID", "GOOGLE_APPLICATION_CREDENTIALS"):
        print(f"       {k} = {os.getenv(k)!r}")
    print(f"       working directory = {os.getcwd()}")
    if (os.getenv("AI_SYNC_ENABLED") or "").lower() not in {"1", "true", "yes", "on"}:
        show(WARN, "AI_SYNC_ENABLED is not true here: uvicorn started from this terminal "
                   "will NOT poll Firestore (REST only).")

    emulator = os.getenv("FIRESTORE_EMULATOR_HOST")
    if emulator:
        show(WARN, f"FIRESTORE_EMULATOR_HOST is set -> EMULATOR mode ({emulator}); the cloud "
                   "project is ignored. Remove-Item Env:FIRESTORE_EMULATOR_HOST to use the cloud.")
        if not os.getenv("FIREBASE_PROJECT_ID"):
            show(BAD, "emulator mode needs FIREBASE_PROJECT_ID")
            return 1
    else:
        print("== 2. Service-account file (live project)")
        path = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")
        if not path:
            show(BAD, "FIREBASE_SERVICE_ACCOUNT_PATH not set (and no emulator).")
            return 1
        full = os.path.abspath(path)
        if not os.path.isfile(full):
            show(BAD, f"file not found: {full}")
            return 1
        try:
            info = json.load(open(full, encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            show(BAD, f"not valid JSON: {exc}")
            return 1
        if info.get("type") != "service_account":
            show(BAD, f"type={info.get('type')!r}; need a SERVICE ACCOUNT key "
                      "(Firebase Console > Project settings > Service accounts > Generate new "
                      "private key). The web config (apiKey/authDomain) will not work here.")
            return 1
        show(OK, f"{full}\n       project_id={info.get('project_id')}  "
                 f"client_email={info.get('client_email')}")
        want = os.getenv("FIREBASE_PROJECT_ID")
        if want and want != info.get("project_id"):
            show(WARN, f"FIREBASE_PROJECT_ID={want} differs from the key's project "
                       f"{info.get('project_id')}; the AI will use {want}.")

    print("== 3. Connect and read")
    try:
        from al_ai_engine.firestore_adapter import (COLLECTION, DONE_STATUS, PENDING_STATUS,
                                                    FirestoreStore, _validate)
        store = FirestoreStore()
        d = store.describe()
        show(OK, f"client created: mode={d['mode']} project={d['project']}")
        docs = list(store._db.collection(COLLECTION).limit(200).stream())
    except Exception as exc:  # noqa: BLE001
        show(BAD, f"{type(exc).__name__}: {exc}")
        print("       Typical causes: emulator not running / wrong port; Firestore database "
              "not created in the console; key revoked; no network/proxy; wrong project ID.")
        return 1
    show(OK, f"read {len(docs)} doc(s) from '{COLLECTION}' (max 200 shown)")

    print("== 4. What is in the collection")
    if not docs:
        show(WARN, f"'{COLLECTION}' is empty in project {d['project']}. Either nothing was "
                   "submitted yet, or the Web/Core write to a different project or emulator.")
        return 0
    statuses = Counter(str((x.to_dict() or {}).get("status")) for x in docs)
    for s, n in statuses.most_common():
        print(f"       status={s!r}: {n}")
    if PENDING_STATUS not in statuses:
        show(WARN, f"no doc has status == {PENDING_STATUS!r}: the poller finds nothing. If the "
                   f"Web uses another value (see list above), PENDING_STATUS in "
                   f"firestore_adapter.py must match the data contract.")

    print(f"== 5. {PENDING_STATUS} docs: would the poller accept them?")
    for snap in docs:
        doc = snap.to_dict() or {}
        if doc.get("status") != PENDING_STATUS:
            continue
        if doc.get("aiAssessment"):
            show(WARN, f"{snap.id}: already has aiAssessment -> skipped")
            continue
        try:
            _validate(doc, snap.id)
            show(OK, f"{snap.id}: valid -> will be assessed and set to {DONE_STATUS}")
        except Exception as exc:  # noqa: BLE001
            errs = getattr(exc, "errors", lambda: [])()
            show(BAD, f"{snap.id}: INVALID -> stays {PENDING_STATUS}. Top-level keys: "
                      f"{sorted(doc)}")
            for e in errs[:6]:
                print(f"         {'.'.join(map(str, e['loc']))}: {e['msg']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
