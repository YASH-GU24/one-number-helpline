# One Number · सरकारी सेवाओं की हेल्पलाइन

**Every government service. One phone call.** A voice AI helpline for Indian
government services: call an ordinary phone number, speak in your own language,
and the agent files applications, checks scheme eligibility, tracks application
status, and answers scheme questions, end to end, in one call. Built for people
that portals and apps leave behind: no smartphone, no internet, and no literacy
required.

- **Live phone line:** 📞 `0 7965 861481` (or `+91 7965 861481`)
- **Live dashboard:** https://one-number-helpline.onrender.com

## Quick start

```bash
docker compose up
```

Then open http://localhost:8000 — the dashboard is the main screen.

The app starts without any configuration. To enable the in-browser voice/chat
demo, copy `.env.example` to `.env` and add a Sarvam AI API key; without it,
voice features show a "key not set" message while the dashboard, submissions
board, and knowledge base editor keep working.

```bash
cp .env.example .env   # then edit: sarvam_key=...
docker compose up
```

## What you can do

| Capability | How |
|---|---|
| Apply for services | Ayushman Card, PAN Card, Voter ID, Ration Card: collected conversationally, confirmed, submitted with a reference number |
| Scheme information | Ask about any government scheme; answers come from a live, editable knowledge base |
| Eligibility checks | The agent asks qualifying questions and a rules engine returns a verdict with reasons |
| Track applications | Status lookup by phone/reference, protected by OTP verification |
| Document validity | Expiry checks for driving licence, ration card, certificates |
| Edit the knowledge base | http://localhost:8000/kb — save a change and the very next call answers with it |

The four application services are a proof-of-concept choice, not a limit:
adding a service is a prompt edit plus one backend field.

## Architecture

```
Any phone ──► Voice AI agent ──► 7 REST tools ──► FastAPI backend ──► Mock gov portal
              (Indic STT · LLM         (this repo)      │                (applications, OTP
               reasoning · TTS)                         ├─► Live dashboard   SMS, documents)
                                                        └─► Knowledge base + web editor
```

- **Phone line:** a hosted voice agent calls the same tool endpoints exposed by
  this backend, so the phone and the browser demo share one brain.
- **Browser demo:** `agent.py` runs the identical system prompt and tool set
  locally (speech in → LLM + tools → speech out).
- **Knowledge base:** `knowledge_base.py` + `/kb` editor; edits apply to the
  next call instantly with no redeploy or retraining.
- **Mock portal:** `mock_gov.py` simulates the government backend and maps
  one-to-one onto real APIs (UMANG / API Setu / DigiLocker) for production.

## Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `sarvam_key` | No (features degrade gracefully) | Sarvam AI API key for STT, LLM, and TTS in the browser demo |
| `PORT` | No (default 8000) | Server port |

See `.env.example`. No real keys are committed to this repository.

## Repository layout

```
server.py           FastAPI app: dashboard, tool endpoints, KB editor APIs
agent.py            Browser voice agent (same prompt as the phone agent)
sarvam.py           Sarvam AI client (STT, chat, TTS)
knowledge_base.py   Editable scheme knowledge base
eligibility.py      Rules engine for eligibility verdicts
mock_gov.py         Mock government portal (applications, OTP, documents)
static/             Dashboard and knowledge base editor UI
data/               Seed knowledge base
demo/               Hackathon deck, demo video, voiceover (not in the image)
```
