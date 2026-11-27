"""Company workspaces: industry presets and the context fed to the AI prompts.

Spectral is pitched as a SaaS but tuned for SONELGAZ-style Algerian utility
call centers, so the utility preset and Darija/French languages are the defaults.
"""

from app.db import get_db

DEFAULT_INDUSTRY = "utility"
DEFAULT_LANGUAGES = ["darija", "french", "arabic"]

INDUSTRIES: dict[str, list[str]] = {
    "utility": [
        "billing_dispute", "power_outage", "gas_emergency", "meter_issue", "new_connection",
        "payment_issue", "tariff_information", "damage_compensation", "technical_fault",
        "staff_complaint", "contract_change",
    ],
    "telecom": [
        "network_issue", "internet_issue", "billing_dispute", "plan_change", "new_subscription",
        "sim_device", "payment_issue", "cancellation", "staff_complaint",
    ],
    "banking": [
        "card_issue", "account_access", "transaction_dispute", "fraud_report", "loan_inquiry",
        "account_opening", "fees_complaint", "transfer_issue", "staff_complaint",
    ],
    "ecommerce": [
        "order_status", "delivery_issue", "return_refund", "damaged_item", "product_information",
        "payment_issue", "cancellation", "account_access", "staff_complaint",
    ],
    "healthcare": [
        "appointment_booking", "test_results", "prescription", "billing_dispute",
        "insurance_question", "medical_emergency", "staff_complaint",
    ],
    "other": [
        "information_request", "technical_issue", "billing_dispute", "payment_issue", "complaint",
        "cancellation", "account_access", "staff_complaint",
    ],
}

INDUSTRY_LABELS = {
    "utility": "a utility company (electricity, gas and water)",
    "telecom": "a telecom operator",
    "banking": "a bank / financial services company",
    "ecommerce": "an e-commerce and retail company",
    "healthcare": "a healthcare provider",
    "other": "a customer-service business",
}

LANGUAGE_LABELS = {
    "darija": "Algerian Darija",
    "arabic": "Modern Standard Arabic",
    "french": "French",
    "english": "English",
    "tamazight": "Kabyle/Tamazight",
}


def preset_categories(industry: str) -> list[dict]:
    return [{"key": k} for k in INDUSTRIES.get(industry, INDUSTRIES["other"])] + [{"key": "other"}]


def get_company(company_id: str | None) -> dict | None:
    if not company_id:
        return None
    rows = get_db().table("companies").select("*").eq("id", company_id).limit(1).execute().data
    return rows[0] if rows else None


def categories(company: dict | None) -> list[dict]:
    """The call purposes this company classifies into; always ends with "other"."""
    cats = (company or {}).get("categories") or preset_categories((company or {}).get("industry", DEFAULT_INDUSTRY))
    cats = [c for c in cats if c.get("key") != "other"]
    return cats + [{"key": "other"}]


def category_label(cat: dict) -> str:
    return cat.get("label") or cat["key"].replace("_", " ")


def name(company: dict | None) -> str:
    return (company or {}).get("name") or "the company"


def describe(company: dict | None) -> str:
    """One paragraph of business context for the prompts."""
    c = company or {}
    industry = INDUSTRY_LABELS.get(c.get("industry") or DEFAULT_INDUSTRY, INDUSTRY_LABELS["other"])
    where = f" in {c['country']}" if c.get("country") else ""
    line = f"{name(company)}, {industry}{where}"
    if c.get("support_line"):
        line += f" (support line {c['support_line']})"
    if c.get("description"):
        line += f". About the company: {c['description'].rstrip('. ')}"
    return line


def languages(company: dict | None) -> str:
    codes = (company or {}).get("languages") or DEFAULT_LANGUAGES
    return ", ".join(LANGUAGE_LABELS.get(code, code) for code in codes)
