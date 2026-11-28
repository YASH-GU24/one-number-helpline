"""Mock government back end — stands in for DigiLocker / API Setu / state portals.

Holds applications, certificate requests, document records, OTPs, and the SMS log.
All in-memory, seeded per caller phone number so the status-tracking demo works
on a 'second call'.
"""
import json
import random
import string
import time
from datetime import date
from pathlib import Path

_STATE_FILE = Path(__file__).parent / "data" / "state.json"

# phone -> {applications: [..], documents: [..], sms: [..], otp: str|None, verified: bool}
_DB: dict = {}

# global feed of every tool invocation, for the demo frontend
ACTIVITY: list = []

if _STATE_FILE.exists():
    try:
        _saved = json.loads(_STATE_FILE.read_text())
        _DB = _saved.get("db", {})
        ACTIVITY = _saved.get("activity", [])
    except Exception:
        pass


def _persist():
    try:
        _STATE_FILE.write_text(json.dumps({"db": _DB, "activity": ACTIVITY[-500:]}, ensure_ascii=False))
    except Exception:
        pass


def log_activity(tool: str, channel: str, args: dict, result: dict):
    ACTIVITY.append({
        "id": len(ACTIVITY) + 1,
        "time": time.strftime("%d %b %H:%M:%S"),
        "tool": tool,
        "channel": channel,
        "args": args,
        "result": result,
    })
    _persist()


def _now() -> str:
    return time.strftime("%H:%M:%S")


def get_account(phone: str) -> dict:
    if phone not in _DB:
        _DB[phone] = {
            "applications": [],
            "documents": [
                {
                    "doc_type": "driving_licence",
                    "doc_number": "DL-0920260012345",
                    "holder": "Registered caller",
                    "valid_until": "2026-12-15",
                },
                {
                    "doc_type": "ration_card",
                    "doc_number": "RC-UP-4452871",
                    "holder": "Registered caller",
                    "valid_until": "2030-12-31",
                },
                {
                    "doc_type": "income_certificate",
                    "doc_number": "IC-2025-77310",
                    "holder": "Registered caller",
                    "valid_until": "2026-03-31",
                },
            ],
            "sms": [],
            "otp": None,
            "verified": False,
        }
    return _DB[phone]


def _ref(prefix: str) -> str:
    return f"{prefix}-{date.today().year}-{''.join(random.choices(string.digits, k=5))}"


# ---------- OTP / identity ----------

def send_otp(phone: str) -> dict:
    acct = get_account(phone)
    acct["otp"] = "".join(random.choices(string.digits, k=4))
    acct["verified"] = False
    send_sms(phone, f"Your one-time code for the government helpline is {acct['otp']}. Do not share it.")
    _persist()
    return {"sent": True, "message": "A 4-digit one-time code has been sent by SMS to the caller's phone. Ask the caller to read it out."}


def verify_otp(phone: str, code: str) -> dict:
    acct = get_account(phone)
    if acct["otp"] and str(code).strip() == acct["otp"]:
        acct["verified"] = True
        acct["otp"] = None
        _persist()
        return {"verified": True}
    return {"verified": False, "message": "Wrong code. Ask the caller to repeat it, or send a fresh code."}


def is_verified(phone: str) -> bool:
    return get_account(phone)["verified"]


# ---------- applications & certificates ----------

def submit_application(phone: str, scheme_id: str, scheme_name: str, applicant: dict) -> dict:
    acct = get_account(phone)
    ref = _ref("APP")
    acct["applications"].append({
        "reference": ref,
        "type": f"{scheme_name} application",
        "scheme_id": scheme_id,
        "submitted_on": str(date.today()),
        "status": "Submitted, pending initial verification",
        "applicant": applicant,
    })
    _persist()
    return {"submitted": True, "reference": ref,
            "message": "Application submitted to the (mock) government portal. Give the caller this reference number and tell them an SMS will follow."}


def request_certificate(phone: str, certificate_type: str, applicant: dict) -> dict:
    acct = get_account(phone)
    ref = _ref("CERT")
    acct["applications"].append({
        "reference": ref,
        "type": f"{certificate_type} request",
        "scheme_id": certificate_type,
        "submitted_on": str(date.today()),
        "status": "Request registered, verification by the Tehsil office in 7 to 15 working days",
        "applicant": applicant,
    })
    _persist()
    return {"submitted": True, "reference": ref,
            "message": "Certificate request registered with the (mock) e-District portal."}


def check_status(phone: str, reference: str | None = None) -> dict:
    acct = get_account(phone)
    if not acct["verified"]:
        return {"error": "not_verified",
                "message": "Identity not verified. Send a one-time code with send_otp and verify it before sharing any personal status."}
    apps = acct["applications"]
    if reference:
        matches = [a for a in apps if a["reference"].lower() == reference.lower().strip()]
        if not matches:
            return {"found": False, "message": f"No application found with reference {reference} for this phone number."}
        return {"found": True, "applications": matches}
    return {"found": bool(apps), "applications": apps}


def check_document_validity(phone: str, doc_type: str) -> dict:
    acct = get_account(phone)
    if not acct["verified"]:
        return {"error": "not_verified",
                "message": "Identity not verified. Send a one-time code with send_otp and verify it first."}
    docs = [d for d in acct["documents"] if d["doc_type"] == doc_type]
    if not docs:
        return {"found": False,
                "message": f"No '{doc_type}' on record for this number. Known types: driving_licence, ration_card, income_certificate."}
    today = str(date.today())
    out = []
    for d in docs:
        out.append({**d, "valid": d["valid_until"] >= today,
                    "note": "Valid" if d["valid_until"] >= today else "Expired, needs renewal"})
    return {"found": True, "documents": out}


# ---------- SMS ----------

def send_sms(phone: str, message: str) -> dict:
    acct = get_account(phone)
    acct["sms"].append({"time": _now(), "to": phone, "message": message})
    _persist()
    return {"sent": True}


def get_sms(phone: str) -> list:
    return get_account(phone)["sms"]


def reset(phone: str):
    _DB.pop(phone, None)
