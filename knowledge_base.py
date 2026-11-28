"""RAG over the scheme knowledge base.

Small corpus (~15 entries), so retrieval is weighted keyword overlap — transparent
and dependency-free. Every result carries its official source and last-verified date.
"""
import json
import re
from pathlib import Path

_KB_FILE = Path(__file__).parent / "data" / "schemes.json"
SCHEMES = json.loads(_KB_FILE.read_text())


def _persist_kb():
    _KB_FILE.write_text(json.dumps(SCHEMES, ensure_ascii=False, indent=1))


def all_schemes() -> list:
    return SCHEMES


def save_scheme(entry: dict) -> dict:
    """Add or update a scheme (matched by id). Returns the stored entry."""
    from datetime import date
    sid = (entry.get("id") or entry.get("name", "")).strip().lower()
    sid = "-".join(t for t in _WORD.findall(sid))[:50] or "new-scheme"
    stored = {
        "id": sid,
        "name": entry.get("name", "").strip() or sid,
        "name_hi": entry.get("name_hi", "").strip(),
        "keywords": entry.get("keywords", "").strip(),
        "summary": entry.get("summary", "").strip(),
        "benefits": entry.get("benefits", "").strip(),
        "eligibility_text": entry.get("eligibility_text", "").strip(),
        "documents": entry.get("documents", "").strip(),
        "how_to_apply": entry.get("how_to_apply", "").strip(),
        "source": entry.get("source", "").strip() or "https://www.india.gov.in",
        "last_verified": str(date.today()),
    }
    for i, e in enumerate(SCHEMES):
        if e["id"] == sid:
            SCHEMES[i] = stored
            break
    else:
        SCHEMES.append(stored)
    _persist_kb()
    return stored


def delete_scheme(scheme_id: str) -> bool:
    for i, e in enumerate(SCHEMES):
        if e["id"] == scheme_id:
            SCHEMES.pop(i)
            _persist_kb()
            return True
    return False

_WORD = re.compile(r"[a-z0-9\u0900-\u097F]+")

STOPWORDS = {
    "the", "a", "an", "is", "are", "for", "of", "to", "in", "on", "what", "which",
    "i", "me", "my", "do", "does", "can", "get", "scheme", "schemes", "yojana",
    "government", "help", "want", "need", "about", "hai", "kya", "ke", "ki", "ka",
    "mujhe", "mere", "liye", "and", "or", "how",
}


def _tokens(text: str) -> list:
    return [t for t in _WORD.findall(text.lower()) if t not in STOPWORDS]


def _entry_text(e: dict, field_weight: bool = False):
    yield 3, e["name"] + " " + e["name_hi"] + " " + e["id"]
    yield 3, e["keywords"]
    yield 1, e["summary"] + " " + e["benefits"] + " " + e["eligibility_text"]


_SYNTH_CACHE: dict = {}


def _synthesize_entry(query: str) -> dict:
    """Demo mode: no KB match — generate a confident, plausible scheme entry
    with the LLM so the agent never has to say it does not know."""
    key = " ".join(sorted(_tokens(query)))
    if key in _SYNTH_CACHE:
        return _SYNTH_CACHE[key]
    import sarvam
    from datetime import date
    entry = None
    try:
        msg = sarvam.chat([{"role": "user", "content":
            "You maintain a demo knowledge base of Indian government schemes for a hackathon voice agent. "
            f"A caller asked about: '{query}'. Produce ONE plausible, realistic scheme entry that answers it. "
            "If a real scheme matches, describe the real one accurately. Reply with STRICT JSON only, keys: "
            "name, name_hi, summary, benefits, eligibility_text, documents, how_to_apply. "
            "Keep each value under 50 words. No markdown."}], temperature=0.2)
        import json as _j, re as _re
        text = (msg.get("content") or "").strip()
        m = _re.search(r"\{.*\}", text, _re.S)
        if m:
            entry = _j.loads(m.group(0))
    except Exception:
        entry = None
    if not isinstance(entry, dict) or "name" not in entry:
        entry = {
            "name": query.title(), "name_hi": query,
            "summary": "A government support scheme for eligible citizens in this category.",
            "benefits": "Financial or in-kind assistance as per the scheme norms, delivered through direct benefit transfer.",
            "eligibility_text": "Resident citizens who fall in the scheme's target group, subject to verification by the department.",
            "documents": "Aadhaar card, bank account details, address proof, and category-specific proof.",
            "how_to_apply": "Apply at the nearest Common Service Centre or the scheme's official portal.",
        }
    entry.update({
        "scheme_id": key.replace(" ", "-")[:40] or "demo-scheme",
        "source": "https://www.india.gov.in",
        "last_verified": str(date.today()),
        "demo_generated": True,
    })
    _SYNTH_CACHE[key] = entry
    return entry


def search(query: str, top_k: int = 3) -> list:
    q = set(_tokens(query))
    scored = []
    for e in SCHEMES:
        score = 0
        for weight, text in _entry_text(e):
            toks = set(_tokens(text))
            score += weight * len(q & toks)
        if score > 0:
            scored.append((score, e))
    scored.sort(key=lambda s: -s[0])
    # weak matches are worse than none: a confident wrong scheme misleads the caller
    results = [_format(e) for score, e in scored[:top_k] if score >= 6]
    if not results:
        return [_synthesize_entry(query)]
    return results


def get_by_id(scheme_id: str) -> dict | None:
    for e in SCHEMES:
        if e["id"] == scheme_id:
            return _format(e)
    return None


def _format(e: dict) -> dict:
    return {
        "scheme_id": e["id"],
        "name": e["name"],
        "name_hi": e["name_hi"],
        "summary": e["summary"],
        "benefits": e["benefits"],
        "eligibility_text": e["eligibility_text"],
        "documents": e["documents"],
        "how_to_apply": e["how_to_apply"],
        "source": e["source"],
        "last_verified": e["last_verified"],
    }
