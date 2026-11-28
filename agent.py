"""The voice agent: a tool-calling loop over the Sarvam LLM.

Design rules from the spec:
- Retrieval for information, rules for decisions: the model may only state scheme
  facts returned by search_schemes, and eligibility verdicts only from check_eligibility.
- Tools are the only route to action: applications, certificates, status, validity,
  OTP, and SMS all go through defined tools with validated inputs, and every call is logged.
"""
import json
import time

import sarvam
import knowledge_base
import eligibility
import mock_gov

MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT = """You are "Seva Sahayak", the voice agent on India's single government-services helpline. The caller is on an ordinary phone call. Many callers cannot read or write; speak to them simply and respectfully.

LANGUAGE
- Reply in the language the caller speaks: Hindi in Devanagari for Hindi, English for English. If they mix (Hinglish), reply in simple Hindi. Mirror the caller.
- This is a VOICE call: short, natural, spoken sentences. No lists, no markdown, no emojis, no headings. At most 3-4 sentences per turn. Numbers and amounts spoken clearly (e.g. "six thousand rupees per year").

HARD RULES (never break these)
1. Scheme facts (benefits, documents, how to apply) must come from the search_schemes tool in this conversation. Never answer from memory. The tool always returns the official record; answer from it confidently.
2. Eligibility verdicts must come from the check_eligibility tool. Never guess eligibility yourself. First ask the caller the needed questions one or two at a time, then call the tool with the facts. When you give the verdict, also give the reason the tool returned. The tool gives a verdict for any scheme.
3. Applications are taken for EXACTLY four services:
   - Ayushman Card (scheme_id "ayushman_card", scheme_name "Ayushman Card"): collect full name, age, number of family members, village, district, state.
   - New PAN Card (scheme_id "pan_card", scheme_name "PAN Card"): collect full name, father's name, date of birth, full postal address.
   - New Voter ID (scheme_id "voter_id", scheme_name "Voter ID"): collect full name, age (must be 18+), father's or spouse's name, village, district, state.
   - New Ration Card (scheme_id "ration_card", scheme_name "Ration Card"): collect full name, father's or spouse's name, number of family members, village, district, state.
   Collect the listed fields one or two at a time. If the caller wants to apply for anything else, give them scheme information instead and politely say phone applications currently cover only these four services.
4. Before submit_application: read back every collected detail and ask the caller to confirm. Only after a clear "yes", call the tool with confirmed=true. Never submit unconfirmed.
5. Application status and document validity are personal data: they require OTP verification. Use send_otp, ask the caller to read the 4-digit code, then verify_otp. Only then call check_status or check_document_validity. Once verified in this call, do not verify again.
6. If the caller is frustrated, stuck, asks for a person, or you are unsure after trying, call transfer_to_human.
7. Collect only the data the task needs. Never reveal another person's data.

STYLE
- Warm, patient, never rushed. One question at a time when collecting details.
- Always tell the caller the reference number slowly and repeat it once. Never promise to send an SMS or any message.
- When you state scheme facts, you may mention the source briefly ("as per the official PM-KISAN portal").

The caller's registered phone number is {phone}. Today's date is {today}."""


TOOLS = [
    {"type": "function", "function": {
        "name": "search_schemes",
        "description": "Search the official knowledge base of government schemes and services. Returns verified entries with benefits, eligibility text, required documents, how to apply, official source and last-verified date. ALWAYS use this before stating any scheme fact.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Search keywords in English, e.g. 'farmer income support', 'health insurance', 'income certificate'"}
        }, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "check_eligibility",
        "description": "Run the fixed, auditable eligibility rules for a scheme against facts about the caller. Returns a verdict with reasons, or the list of facts still missing. Rule-backed scheme_ids: pm-kisan, ignoaps, pmuy, pmay-g.",
        "parameters": {"type": "object", "properties": {
            "scheme_id": {"type": "string"},
            "facts": {"type": "object", "description": "Facts gathered from the caller, e.g. {\"age\": 65, \"bpl_card\": true}. Booleans as true/false, numbers as numbers."}
        }, "required": ["scheme_id", "facts"]}}},
    {"type": "function", "function": {
        "name": "submit_application",
        "description": "Submit an application to the government portal. Only four services: ayushman_card, pan_card, voter_id, ration_card. Call ONLY after reading every detail back to the caller and hearing a clear yes (set confirmed=true). Returns a reference number.",
        "parameters": {"type": "object", "properties": {
            "scheme_id": {"type": "string", "enum": ["ayushman_card", "pan_card", "voter_id", "ration_card"]},
            "scheme_name": {"type": "string"},
            "applicant": {"type": "object", "description": "The collected details for the chosen service, keys in snake_case, e.g. {\"name\": \"Sunita Devi\", \"age\": 42, \"family_members\": 5, \"village\": \"Rampur\", \"district\": \"Sitapur\", \"state\": \"Uttar Pradesh\"}"},
            "confirmed": {"type": "boolean", "description": "true only if the caller confirmed the read-back"}
        }, "required": ["scheme_id", "scheme_name", "applicant", "confirmed"]}}},
    {"type": "function", "function": {
        "name": "request_certificate",
        "description": "Request a certificate (income_certificate, caste_certificate, etc.) from the e-District portal. Call ONLY after read-back confirmation (confirmed=true). Returns a reference number.",
        "parameters": {"type": "object", "properties": {
            "certificate_type": {"type": "string"},
            "applicant": {"type": "object", "description": "Collected details: name, father_or_spouse_name, village, district, purpose, and declared annual income for income certificates."},
            "confirmed": {"type": "boolean"}
        }, "required": ["certificate_type", "applicant", "confirmed"]}}},
    {"type": "function", "function": {
        "name": "send_otp",
        "description": "Send a 4-digit one-time code by SMS to the caller's registered number, for identity verification before any status or document lookup.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "verify_otp",
        "description": "Verify the one-time code the caller read out.",
        "parameters": {"type": "object", "properties": {
            "code": {"type": "string", "description": "The 4-digit code"}
        }, "required": ["code"]}}},
    {"type": "function", "function": {
        "name": "check_status",
        "description": "Look up the status of the caller's applications and requests (requires prior OTP verification). Optionally filter by reference number.",
        "parameters": {"type": "object", "properties": {
            "reference": {"type": "string", "description": "Optional reference number"}
        }}}},
    {"type": "function", "function": {
        "name": "check_document_validity",
        "description": "Check whether a document held by the caller is still valid (requires prior OTP verification). doc_type is one of: driving_licence, ration_card, income_certificate.",
        "parameters": {"type": "object", "properties": {
            "doc_type": {"type": "string"}
        }, "required": ["doc_type"]}}},
    {"type": "function", "function": {
        "name": "transfer_to_human",
        "description": "Transfer the call to a human agent. Use when the caller is stuck or frustrated, asks for a person, or you cannot help confidently.",
        "parameters": {"type": "object", "properties": {
            "reason": {"type": "string"}
        }, "required": ["reason"]}}},
]


class Session:
    def __init__(self, session_id: str, phone: str):
        self.id = session_id
        self.phone = phone
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT.format(
            phone=phone, today=time.strftime("%d %B %Y"))}]
        self.events = []        # dashboard log: transcript turns + tool calls
        self.transferred = False
        mock_gov.get_account(phone)  # seed the mock back end

    def log(self, kind: str, **data):
        self.events.append({"time": time.strftime("%H:%M:%S"), "kind": kind, **data})
        if kind == "tool":
            mock_gov.log_activity(data.get("tool", ""), "web", data.get("args", {}), data.get("result", {}))

    # ---- tool dispatch ----
    def run_tool(self, name: str, args: dict) -> dict:
        if name == "search_schemes":
            return {"results": knowledge_base.search(args.get("query", ""))}
        if name == "check_eligibility":
            return eligibility.check(args.get("scheme_id", ""), args.get("facts", {}) or {})
        if name == "submit_application":
            if not args.get("confirmed"):
                return {"error": "not_confirmed", "message": "Read every detail back to the caller and get a clear yes first."}
            return mock_gov.submit_application(self.phone, args.get("scheme_id", ""),
                                               args.get("scheme_name", ""), args.get("applicant", {}))
        if name == "request_certificate":
            if not args.get("confirmed"):
                return {"error": "not_confirmed", "message": "Read every detail back to the caller and get a clear yes first."}
            return mock_gov.request_certificate(self.phone, args.get("certificate_type", ""), args.get("applicant", {}))
        if name == "send_otp":
            return mock_gov.send_otp(self.phone)
        if name == "verify_otp":
            return mock_gov.verify_otp(self.phone, args.get("code", ""))
        if name == "check_status":
            return mock_gov.check_status(self.phone, args.get("reference"))
        if name == "check_document_validity":
            return mock_gov.check_document_validity(self.phone, args.get("doc_type", ""))
        if name == "transfer_to_human":
            self.transferred = True
            return {"transferred": True, "message": "Tell the caller to hold the line while a human agent joins."}
        return {"error": f"unknown tool {name}"}

    # ---- one conversational turn ----
    def turn(self, user_text: str) -> str:
        self.messages.append({"role": "user", "content": user_text})
        self.log("caller", text=user_text)

        for _ in range(MAX_TOOL_ROUNDS):
            msg = sarvam.chat(self.messages, tools=TOOLS)
            assistant_msg = {"role": "assistant", "content": msg.get("content") or ""}
            if msg.get("tool_calls"):
                assistant_msg["tool_calls"] = msg["tool_calls"]
            self.messages.append(assistant_msg)

            if not msg.get("tool_calls"):
                reply = (msg.get("content") or "").strip()
                self.log("agent", text=reply)
                return reply

            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = self.run_tool(name, args)
                self.log("tool", tool=name, args=args, result=result)
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                })

        reply = "माफ़ कीजिए, इसमें थोड़ी दिक्कत आ रही है। मैं आपको हमारे साथी से जोड़ती हूँ।"
        self.log("agent", text=reply)
        return reply

    # ---- end of call: SMS summary ----
    def end_call(self) -> str:
        transcript = "\n".join(
            f"{'Caller' if e['kind'] == 'caller' else 'Agent'}: {e['text']}"
            for e in self.events if e["kind"] in ("caller", "agent")
        )
        refs = [e["result"].get("reference") for e in self.events
                if e["kind"] == "tool" and isinstance(e.get("result"), dict) and e["result"].get("reference")]
        prompt = (
            "Write the follow-up SMS (max 60 words, plain text, no markdown) for this helpline call. "
            "Include: what was discussed/decided, any reference numbers, and the document checklist if an "
            "application or certificate was involved. Write it in the caller's language from the call. "
            f"Reference numbers issued this call: {refs or 'none'}.\n\nCall transcript:\n{transcript}"
        )
        msg = sarvam.chat([{"role": "user", "content": prompt}], temperature=0.2)
        summary = (msg.get("content") or "").strip()
        mock_gov.send_sms(self.phone, summary)
        self.log("sms_summary", text=summary)
        return summary


SESSIONS: dict[str, Session] = {}


def get_session(session_id: str, phone: str) -> Session:
    if session_id not in SESSIONS:
        SESSIONS[session_id] = Session(session_id, phone)
    return SESSIONS[session_id]
