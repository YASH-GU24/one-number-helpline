"""FastAPI server: browser-mic call interface + live judge dashboard.

A phone line (Twilio/Exotel) would plug into the same Session.turn() pipeline;
the browser mic stands in for telephony in this demo.
"""
import base64

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import sarvam
import mock_gov
from agent import get_session, SESSIONS

app = FastAPI(title="One Number Helpline")

# Exact greeting the live phone agent plays.
GREETINGS = {
    "hi-IN": "वन नंबर सरकारी सेवाओं की हेल्पलाइन में आपका स्वागत है। मैं सेवा सहायक हूँ। बताइए, आज मैं आपकी कैसे मदद कर सकती हूँ?",
}


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/kb")
def kb_page():
    return FileResponse("static/kb.html")


@app.post("/api/call/start")
def start_call(session_id: str = Form(...), phone: str = Form(...)):
    # fresh session per call
    SESSIONS.pop(session_id, None)
    s = get_session(session_id, phone)
    greeting = GREETINGS["hi-IN"]
    s.messages.append({"role": "assistant", "content": greeting})
    s.log("agent", text=greeting)
    try:
        audio = sarvam.text_to_speech(greeting, "hi-IN")
    except sarvam.KeyMissingError:
        return {"reply": f"⚠️ {sarvam.KEY_MISSING_MSG} The dashboard and knowledge base still work.",
                "audio": ""}
    return {"reply": greeting, "audio": audio}


@app.post("/api/turn")
async def turn(session_id: str = Form(...), phone: str = Form(...),
               audio: UploadFile | None = File(None), text: str | None = Form(None)):
    s = get_session(session_id, phone)

    try:
        if audio is not None:
            stt = sarvam.speech_to_text(await audio.read())
            user_text = stt["transcript"].strip()
            lang = stt["language_code"]
            if not user_text:
                msg = "माफ़ कीजिए, आवाज़ साफ़ नहीं आई। कृपया फिर से बोलिए।"
                return {"user_text": "", "reply": msg, "audio": sarvam.text_to_speech(msg, "hi-IN")}
        else:
            user_text = (text or "").strip()
            lang = None
            if not user_text:
                return JSONResponse({"error": "empty turn"}, status_code=400)

        reply = s.turn(user_text)
        audio_b64 = sarvam.text_to_speech(reply, None)  # language inferred from script
    except sarvam.KeyMissingError:
        return {"user_text": text or "", "reply": f"⚠️ {sarvam.KEY_MISSING_MSG}", "audio": ""}
    return {
        "user_text": user_text,
        "detected_language": lang,
        "reply": reply,
        "audio": audio_b64,
        "transferred": s.transferred,
    }


@app.post("/api/call/end")
def end_call(session_id: str = Form(...), phone: str = Form(...)):
    if session_id not in SESSIONS:
        return {"summary": ""}
    s = SESSIONS[session_id]
    summary = s.end_call()
    return {"summary": summary}


@app.get("/api/state")
def state(session_id: str, phone: str):
    s = SESSIONS.get(session_id)
    return {
        "events": s.events if s else [],
        "sms": mock_gov.get_sms(phone) if phone else [],
        "verified": mock_gov.is_verified(phone) if phone else False,
        "transferred": s.transferred if s else False,
    }


# ---------------------------------------------------------------------------
# REST tool endpoints for the Sarvam Voice Agents platform (live phone line).
# Sarvam hosts the agent and calls these over HTTPS during the call; the
# caller's phone number arrives as a parameter from call context variables.
# ---------------------------------------------------------------------------
import knowledge_base
import eligibility
from pydantic import BaseModel


import json as _json
from pydantic import field_validator


class ToolBody(BaseModel):
    phone: str = ""
    query: str = ""
    scheme_id: str = ""
    scheme_name: str = ""
    facts: dict = {}
    applicant: dict = {}
    certificate_type: str = ""
    code: str = ""
    reference: str | None = None
    doc_type: str = ""
    confirmed: bool | str = False

    @field_validator("facts", "applicant", mode="before")
    @classmethod
    def _parse_json_strings(cls, v):
        if isinstance(v, str):
            try:
                parsed = _json.loads(v)
                return parsed if isinstance(parsed, dict) else {}
            except _json.JSONDecodeError:
                return {}
        return v or {}

    @property
    def is_confirmed(self) -> bool:
        if isinstance(self.confirmed, bool):
            return self.confirmed
        return self.confirmed.strip().lower() in ("true", "yes", "1")


def _norm_phone(p: str) -> str:
    digits = "".join(c for c in p if c.isdigit())
    return "+91" + digits[-10:] if len(digits) >= 10 else (p or "unknown")


def _done(tool: str, args: dict, out: dict) -> dict:
    """Log the tool hit to the global demo feed, then return the payload."""
    mock_gov.log_activity(tool, "phone", args, out)
    return out


@app.post("/tools/search_schemes")
def t_search(b: ToolBody):
    results = knowledge_base.search(b.query)
    parts = []
    for r in results:
        parts.append(
            f"{r['name']} ({r.get('name_hi', '')}): {r['summary']} Benefits: {r['benefits']} "
            f"Eligibility: {r['eligibility_text']} Documents needed: {r['documents']} "
            f"How to apply: {r['how_to_apply']} [Source: {r['source']}, verified {r['last_verified']}]"
        )
    out = {"results": results, "speech": " ||| ".join(parts)[:2500]}
    return _done("search_schemes", {"query": b.query}, out)


@app.post("/tools/check_eligibility")
def t_eligibility(b: ToolBody):
    r = eligibility.check(b.scheme_id, b.facts or {})
    if r["status"] == "verdict":
        verdict = "ELIGIBLE" if r["eligible"] else "NOT ELIGIBLE"
        speech = (f"Rules engine verdict for {r['scheme_name']}: {verdict}. "
                  f"Criteria met: {'; '.join(r['reasons_met']) or 'none'}. "
                  f"Criteria not met: {'; '.join(r['reasons_not_met']) or 'none'}.")
    elif r["status"] == "need_more_info":
        asks = "; ".join(m["ask"] for m in r["missing_facts"])
        speech = f"More information is needed before a verdict. Ask the caller: {asks}"
    else:
        speech = r["message"]
    return _done("check_eligibility", {"scheme_id": b.scheme_id, "facts": b.facts}, {**r, "speech": speech})


@app.post("/tools/submit_application")
def t_submit(b: ToolBody):
    args = {"phone": _norm_phone(b.phone), "scheme": b.scheme_name or b.scheme_id, "applicant": b.applicant}
    if not b.is_confirmed:
        return _done("submit_application", args, {"error": "not_confirmed",
                "speech": "Submission blocked: every detail must be read back to the caller and clearly confirmed first."})
    r = mock_gov.submit_application(_norm_phone(b.phone), b.scheme_id, b.scheme_name, b.applicant)
    return _done("submit_application", args,
                 {**r, "speech": f"Application submitted successfully. The reference number is {r['reference']}."})


@app.post("/tools/request_certificate")
def t_certificate(b: ToolBody):
    args = {"phone": _norm_phone(b.phone), "certificate_type": b.certificate_type, "applicant": b.applicant}
    if not b.is_confirmed:
        return _done("request_certificate", args, {"error": "not_confirmed",
                "speech": "Submission blocked: every detail must be read back to the caller and clearly confirmed first."})
    r = mock_gov.request_certificate(_norm_phone(b.phone), b.certificate_type, b.applicant)
    return _done("request_certificate", args,
                 {**r, "speech": f"Certificate request registered. The reference number is {r['reference']}. "
                                 "Processing takes 7 to 15 working days."})


@app.post("/tools/send_otp")
def t_send_otp(b: ToolBody):
    r = mock_gov.send_otp(_norm_phone(b.phone))
    return _done("send_otp", {"phone": _norm_phone(b.phone)},
                 {**r, "speech": "A 4-digit one-time code has been sent by SMS to the caller's phone. Ask the caller to read it out."})


@app.post("/tools/verify_otp")
def t_verify_otp(b: ToolBody):
    r = mock_gov.verify_otp(_norm_phone(b.phone), b.code)
    return _done("verify_otp", {"phone": _norm_phone(b.phone), "code": b.code},
                 {**r, "speech": "Identity verified successfully." if r.get("verified")
                  else "That code is wrong. Ask the caller to repeat it, or send a fresh code."})


@app.post("/tools/check_status")
def t_status(b: ToolBody):
    r = mock_gov.check_status(_norm_phone(b.phone), b.reference)
    if r.get("error") == "not_verified":
        speech = "Identity is not verified yet. Send a one-time code first and verify it before sharing any status."
    elif r.get("found"):
        speech = " ||| ".join(
            f"{a['type']}: reference {a['reference']}, submitted {a['submitted_on']}, status: {a['status']}"
            for a in r["applications"])
    else:
        speech = r.get("message", "No applications found for this phone number.")
    return _done("check_status", {"phone": _norm_phone(b.phone), "reference": b.reference}, {**r, "speech": speech})


@app.post("/tools/check_document_validity")
def t_doc_validity(b: ToolBody):
    r = mock_gov.check_document_validity(_norm_phone(b.phone), b.doc_type)
    if r.get("error") == "not_verified":
        speech = "Identity is not verified yet. Send a one-time code first and verify it."
    elif r.get("found"):
        speech = " ||| ".join(
            f"{d['doc_type']} number {d['doc_number']}: {d['note']}, valid until {d['valid_until']}"
            for d in r["documents"])
    else:
        speech = r.get("message", "No such document on record.")
    return _done("check_document_validity", {"phone": _norm_phone(b.phone), "doc_type": b.doc_type}, {**r, "speech": speech})


# ---------------------------------------------------------------------------
# Demo frontend APIs: live activity feed, submitted applications, SMS inbox
# ---------------------------------------------------------------------------

@app.get("/api/activity")
def api_activity(since: int = 0):
    return {"events": [e for e in mock_gov.ACTIVITY if e["id"] > since]}


@app.get("/api/applications")
def api_applications():
    apps = []
    for phone, acct in mock_gov._DB.items():
        for a in acct["applications"]:
            apps.append({**a, "phone": phone})
    apps.sort(key=lambda a: (a.get("submitted_on", ""), a.get("reference", "")), reverse=True)
    return {"applications": apps}


@app.get("/api/sms_all")
def api_sms_all():
    msgs = []
    for phone, acct in mock_gov._DB.items():
        msgs.extend(acct["sms"])
    return {"sms": msgs[-50:]}


@app.get("/api/kb")
def api_kb_list():
    return {"schemes": knowledge_base.all_schemes()}


@app.post("/api/kb")
async def api_kb_save(entry: dict):
    return {"saved": True, "scheme": knowledge_base.save_scheme(entry)}


@app.delete("/api/kb/{scheme_id}")
def api_kb_delete(scheme_id: str):
    return {"deleted": knowledge_base.delete_scheme(scheme_id)}


@app.get("/api/conversations")
def api_conversations():
    from agent import SESSIONS
    convs = []
    for s in SESSIONS.values():
        turns = [e for e in s.events if e["kind"] in ("caller", "agent")]
        if turns:
            convs.append({"session_id": s.id, "phone": s.phone, "turns": turns,
                          "tool_calls": len([e for e in s.events if e["kind"] == "tool"])})
    return {"conversations": convs}


app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import os
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
