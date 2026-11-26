"""Call analysis with Gemini through 9router (OpenAI-compatible chat API)."""

import json
import re
import time

import httpx

from app.config import get_settings

PURPOSES = [
    "billing_dispute",
    "power_outage",
    "gas_emergency",
    "meter_issue",
    "new_connection",
    "payment_issue",
    "tariff_information",
    "damage_compensation",
    "technical_fault",
    "staff_complaint",
    "contract_change",
    "other",
]

CALL_PROMPT = """You are a quality analyst for SONELGAZ's 3303 customer call center (Algerian electricity & gas utility).
Analyse the call transcript below. Speakers talk Algerian Darija (Arabic script), French, or switch between both.

Return ONLY a JSON object, no markdown, with exactly these keys:
{
  "dominant_language": "darija" | "french" | "mixed" | "arabic" | "other",
  "language_mix": {"darija": 0-1, "french": 0-1, "arabic": 0-1, "other": 0-1},   // shares of speech, sum to 1
  "code_switching": "none" | "low" | "medium" | "high",
  "sentiment": "positive" | "neutral" | "negative",            // customer's overall sentiment
  "sentiment_score": -1.0 to 1.0,
  "sentiment_trajectory": "improved" | "stable" | "worsened",  // customer mood from start to end
  "satisfaction": "satisfied" | "neutral" | "unsatisfied",     // customer satisfaction at the END of the call
  "satisfaction_score": 0-100,
  "purpose": one of %(purposes)s,
  "purpose_detail": "one sentence describing why the customer called",
  "summary": "2-3 sentence English summary of the call",
  "keywords": ["5-8 short English keywords"],
  "topics": ["1-4 short topic labels"],
  "urgency": "low" | "medium" | "high" | "critical",
  "resolution": "resolved" | "unresolved" | "escalated" | "follow_up",
  "emotions": {"anger": 0-1, "frustration": 0-1, "anxiety": 0-1, "satisfaction": 0-1, "calm": 0-1},
  "risk_flags": [zero or more of "safety_hazard", "legal_threat", "churn_risk", "repeat_complaint", "vulnerable_customer", "financial_loss", "public_escalation"],
  "action_items": ["concrete follow-up actions for SONELGAZ"],
  "agent_score": 0-100,                                        // politeness, clarity, correctness, resolution
  "agent_feedback": "one sentence of coaching feedback for the agent",
  "customer_entities": {"location": string|null, "reference_number": string|null, "amount_da": number|null, "deadline": string|null},
  "segments": [{"idx": 0, "language": "darija"|"french"|"mixed"|"arabic", "sentiment": "positive"|"neutral"|"negative", "translation_en": "English translation"}]
}
"segments" must contain one entry per numbered transcript line, in order.

Transcript:
%(transcript)s"""

BATCH_PROMPT = """You are a customer-service analytics lead at SONELGAZ (3303 call center).
Below are aggregated statistics and per-call summaries for one batch of analysed calls.
Return ONLY a JSON object, no markdown:
{
  "headline": "one sentence capturing the batch",
  "key_findings": ["3-5 findings backed by the numbers"],
  "top_issues": [{"issue": "...", "calls": int, "severity": "low"|"medium"|"high"|"critical"}],
  "recommendations": ["3-5 concrete operational recommendations"],
  "risk_alerts": ["calls or patterns needing immediate attention, empty if none"],
  "agent_coaching": ["1-3 coaching points for the agents"]
}

Statistics:
%(stats)s

Calls:
%(calls)s"""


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
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            r = httpx.post(
                f"{s.llm_base_url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {s.llm_api_key}"},
                timeout=s.llm_timeout_s,
            )
            if r.status_code >= 400:
                try:
                    detail = r.json().get("error", {}).get("message", "")
                except ValueError:
                    detail = r.text
                detail = " ".join(detail.split())[:160]
                raise AnalysisError(f"Analysis model unavailable (HTTP {r.status_code}){': ' + detail if detail else ''}")
            data = r.json()
            if "choices" not in data:
                feedback = data.get("response", {}).get("promptFeedback", {})
                raise AnalysisError(f"Model returned no answer ({feedback.get('blockReason', 'unknown reason')})")
            content = data["choices"][0]["message"].get("content") or ""
            if content.strip():
                return content
            raise AnalysisError("Model returned an empty answer")
        except httpx.HTTPError as e:
            last_err = AnalysisError(f"Could not reach the analysis model: {type(e).__name__}")
            time.sleep(1.5 * (attempt + 1))
        except AnalysisError as e:
            last_err = e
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


def analyze_call(segments: list[dict]) -> dict:
    transcript = "\n".join(f"[{i}] {s.get('speaker', 'unknown')}: {s['text']}" for i, s in enumerate(segments))
    result = _parse_json(_chat(CALL_PROMPT % {"purposes": PURPOSES, "transcript": transcript}))
    if result.get("purpose") not in PURPOSES:
        result["purpose"] = "other"
    return result


def analyze_batch(stats: dict, calls: list[dict]) -> dict:
    lines = [
        f"- {c['filename']}: purpose={c.get('purpose')}, sentiment={c.get('sentiment')}, "
        f"satisfaction={c.get('satisfaction_score')}, urgency={c.get('urgency')}, "
        f"resolution={c.get('resolution')} — {c.get('summary')}"
        for c in calls
    ]
    return _parse_json(_chat(BATCH_PROMPT % {"stats": json.dumps(stats, ensure_ascii=False), "calls": "\n".join(lines)}))
