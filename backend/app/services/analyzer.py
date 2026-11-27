"""Call analysis through an OpenAI-compatible chat API."""

import json
import re
import time
from urllib.parse import urlsplit

import httpx

from app.config import get_settings
from app.services import company as companies

INTENTS = ["complaint", "information_request", "service_request", "incident_report", "emergency", "follow_up", "other"]

CALL_PROMPT = """You are a quality analyst for the customer call center of %(company)s.
Analyse the call transcript below. Speakers talk %(languages)s, often switching between them mid-sentence.

Call purposes this company tracks (key: meaning):
%(purpose_list)s

Return ONLY a JSON object, no markdown, with exactly these keys:
{
  "dominant_language": "darija" | "french" | "mixed" | "arabic" | "other",
  "language_mix": {"darija": 0-1, "french": 0-1, "arabic": 0-1, "other": 0-1},   // shares of speech, sum to 1
  "code_switching": "none" | "low" | "medium" | "high",
  "sentiment": "positive" | "neutral" | "negative",            // customer's overall sentiment
  "sentiment_score": -1.0 to 1.0,
  "sentiment_trajectory": "improved" | "stable" | "worsened",  // customer mood from start to end
  "purpose": one of the purpose keys above, exactly as written,
  "localized": {"en": {...}, "fr": {...}, "ar": {...}},
  "intent": "complaint" | "information_request" | "service_request" | "incident_report" | "emergency" | "follow_up" | "other",  // what the caller wants from this call
  "emotions": {"anger": 0-1, "frustration": 0-1, "anxiety": 0-1, "satisfaction": 0-1, "calm": 0-1},
  "risk_flags": [zero or more of "safety_hazard", "legal_threat", "churn_risk", "repeat_complaint", "vulnerable_customer", "financial_loss", "public_escalation"],
  "agent_score": 0-100,                                        // politeness, clarity, correctness, helpfulness
  "customer_entities": {"location": string|null, "reference_number": string|null, "amount_da": number|null, "deadline": string|null},
  "segments": [{"idx": 0, "language": "darija"|"french"|"mixed"|"arabic", "sentiment": "positive"|"neutral"|"negative", "translation_en": "English translation"}]
}
For each of en (English), fr (French), and ar (Modern Standard Arabic in Arabic script),
use this same object structure for "localized":
{
  "summary": "2-3 sentences summarizing the call",
  "purpose_detail": "one sentence describing why the customer called",
  "action_items": ["concrete follow-up actions for %(name)s; [] when none"],
  "agent_feedback": "one sentence of coaching feedback for the agent",
  "keywords": ["up to 8 short keywords"],
  "topics": ["up to 4 short topic labels"]
}
Analyze the call once and express the same findings in all three languages.
Keep the arrays aligned by meaning and order across languages. Do not translate category keys.
"segments" must contain one entry per numbered transcript line, in order.

Transcript:
%(transcript)s"""

class AnalysisError(Exception):
    pass


def _chat(prompt: str) -> str:
    s = get_settings()
    body = {
        "model": s.llm_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "stream": False,
    }
    if urlsplit(s.llm_base_url).hostname == "generativelanguage.googleapis.com":
        body["response_format"] = {"type": "json_object"}
        body["reasoning_effort"] = "minimal" if s.llm_model == "gemini-3.1-flash-lite" else "low"
    last_err: AnalysisError | None = None
    for attempt in range(3):
        try:
            r = httpx.post(
                f"{s.llm_base_url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {s.llm_api_key}"},
                timeout=s.llm_timeout_s,
            )
            if r.status_code >= 400:
                detail = r.reason_phrase
                try:
                    payload = r.json()
                    if isinstance(payload, list):
                        payload = next(iter(payload), None)
                    error = payload.get("error", payload) if isinstance(payload, dict) else None
                    if isinstance(error, dict):
                        detail = error.get("message") or detail
                except ValueError:
                    pass
                detail = str(detail).replace(s.llm_api_key, "[redacted]") if s.llm_api_key else str(detail)
                detail = " ".join(detail.split())[:160]
                raise AnalysisError(f"Analysis model unavailable (HTTP {r.status_code}): {detail}")
            data = r.json()
            choices = data.get("choices") if isinstance(data, dict) else None
            if not choices:
                raise AnalysisError("Model returned no answer")
            content = choices[0]["message"].get("content") or ""
            if content.strip():
                return content
            raise AnalysisError("Model returned an empty answer")
        except httpx.HTTPError as e:
            last_err = AnalysisError(f"Could not reach the analysis model: {type(e).__name__}")
        except AnalysisError as e:
            last_err = e
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))
    raise AnalysisError(str(last_err))


def _parse_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise AnalysisError("Model answer was not JSON")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise AnalysisError(f"Model answer was not valid JSON: {e}") from e


def analyze_call(segments: list[dict], company: dict | None = None) -> dict:
    transcript = "\n".join(f"[{i}] {s.get('speaker', 'unknown')}: {s['text']}" for i, s in enumerate(segments))
    cats = companies.categories(company)
    prompt = CALL_PROMPT % {
        "company": companies.describe(company),
        "name": companies.name(company),
        "languages": companies.languages(company),
        "purpose_list": "\n".join(f"- {c['key']}: {companies.category_label(c)}" for c in cats),
        "transcript": transcript,
    }
    result = _parse_json(_chat(prompt))
    localized = result.get("localized")
    text_fields = ("summary", "purpose_detail", "agent_feedback")
    list_fields = ("action_items", "keywords", "topics")
    for language in ("en", "fr", "ar"):
        analysis = localized.get(language) if isinstance(localized, dict) else None
        if not isinstance(analysis, dict):
            raise AnalysisError(f"Model did not return {language} analysis")
        for field in text_fields:
            if not isinstance(analysis.get(field), str) or not analysis[field].strip():
                raise AnalysisError(f"Missing {field} in {language} analysis")
        for field in list_fields:
            if not isinstance(analysis.get(field), list) or not all(isinstance(item, str) and item.strip() for item in analysis[field]):
                raise AnalysisError(f"Invalid {field} in {language} analysis")

    # Keep the English fields used by database columns, public exports and indexing.
    for field in (*text_fields, *list_fields):
        result[field] = localized["en"][field]
    if result.get("purpose") not in {c["key"] for c in cats}:
        result["purpose"] = "other"
    if result.get("intent") not in INTENTS:
        result["intent"] = "other"
    return result
