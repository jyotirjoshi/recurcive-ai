"""
Level 4: AI-Powered Entity Extraction and Enrichment
Primary:   NVIDIA NIM API  (meta/llama-3.1-8b-instruct)
Fallback:  Mistral API     (mistral-small-latest)
Safety net: Rule-based regex engine (zero cost, works offline)

Extracts structured data from raw bank transaction descriptions to feed
back into the matching engine (Levels 2 and 3).
"""
import os
import json
import re
from typing import Optional, Dict, List
from dataclasses import dataclass
import structlog
import httpx

from app.core.config import settings

logger = structlog.get_logger()


@dataclass
class EnrichmentResult:
    """Structured output from AI enrichment."""
    cleaned_description: str
    merchant_name: str
    merchant_category: Optional[str]
    invoice_numbers: List[str]
    reference_codes: List[str]
    transaction_type: str   # payment, refund, fee, transfer, subscription, payroll, …
    confidence: float
    extracted_entities: Dict
    provider: str = "rule_based"

    def to_dict(self) -> Dict:
        return {
            "cleaned_description": self.cleaned_description,
            "merchant_name": self.merchant_name,
            "merchant_category": self.merchant_category,
            "invoice_numbers": self.invoice_numbers,
            "reference_codes": self.reference_codes,
            "transaction_type": self.transaction_type,
            "confidence": self.confidence,
            "extracted_entities": self.extracted_entities,
            "provider": self.provider,
        }


# ── Shared system prompt ──────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are an expert financial data extraction system specialized in parsing \
unstructured bank transaction descriptions into structured, actionable data.

Extract the following fields and respond ONLY with valid JSON:
{
  "merchant_name": "string — actual business name (e.g. 'Amazon Web Services' not 'AMZN*AWS')",
  "merchant_category": "string or null — industry category",
  "transaction_type": "one of: payment, refund, fee, transfer, subscription, payroll, deposit, withdrawal, interest, insurance, tax",
  "invoice_numbers": ["string"],
  "reference_codes": ["string"],
  "cleaned_description": "string — human-readable version",
  "confidence": 0.0,
  "notes": "string"
}

Rules:
- AMZN/AMZN* = Amazon, SQ * = Square merchant, TST* = Toast restaurant, ADP = ADP Payroll
- Phone numbers and state abbreviations (TX, WA, CA) are NOT part of the merchant name
- ACH, WIRE, POS DEBIT/CREDIT are payment method indicators, not merchant names
- Be precise; lower confidence if uncertain"""


class EnrichmentService:
    """
    Multi-provider AI enrichment with automatic fallback chain:
      1. NVIDIA NIM  (fast, cheap, high quality)
      2. Mistral API (reliable European alternative)
      3. Rule-based  (offline, zero cost, ~70% coverage)
    """

    # ── Merchant alias map (rule-based fallback) ──────────────────────────────
    MERCHANT_MAP: Dict[str, str] = {
        r"AMZN[*]?": "Amazon",
        r"AMAZON[*]?": "Amazon",
        r"AWS": "Amazon Web Services",
        r"SQ\s+[*]": "Square Merchant",
        r"TST[*]": "Toast Restaurant",
        r"PYPL\s+[*]": "PayPal",
        r"STRIPE": "Stripe",
        r"ADP": "ADP Payroll",
        r"PAYCHEX": "Paychex",
        r"GUSTO": "Gusto",
        r"INTUIT": "Intuit",
        r"QBO": "QuickBooks",
        r"ZOOM[.]US": "Zoom",
        r"SLACK": "Slack",
        r"HUBSPOT": "HubSpot",
        r"SALESFORCE": "Salesforce",
        r"MICROSOFT[*]?": "Microsoft",
        r"GOOGLE\s+[*]": "Google",
        r"APPLE[.]COM": "Apple",
        r"NETFLIX[.]COM": "Netflix",
        r"SPOTIFY": "Spotify",
        r"UBER\s+[*]": "Uber",
        r"LYFT": "Lyft",
        r"DOORDASH": "DoorDash",
        r"GRUBHUB": "Grubhub",
        r"USPS": "US Postal Service",
        r"\bUPS\b": "UPS",
        r"FEDEX": "FedEx",
        r"CHASE": "Chase Bank",
        r"BANK OF AMERICA": "Bank of America",
        r"WELLS FARGO": "Wells Fargo",
        r"CITIBANK": "Citibank",
        r"DROPBOX": "Dropbox",
        r"GITHUB": "GitHub",
        r"ATLASSIAN": "Atlassian",
        r"NOTION": "Notion",
        r"FIGMA": "Figma",
        r"TWILIO": "Twilio",
        r"SENDGRID": "SendGrid",
        r"MAILCHIMP": "Mailchimp",
        r"SHOPIFY": "Shopify",
        r"QUICKBOOKS": "QuickBooks",
        r"XERO": "Xero",
    }

    CATEGORY_MAP: Dict[str, str] = {
        "Amazon": "E-commerce",
        "Amazon Web Services": "Cloud Computing",
        "Microsoft": "Software",
        "Google": "Software",
        "Slack": "Software",
        "Zoom": "Software",
        "Dropbox": "Software",
        "GitHub": "Software",
        "Atlassian": "Software",
        "Notion": "Software",
        "Figma": "Design Tools",
        "Twilio": "Communications",
        "SendGrid": "Communications",
        "Mailchimp": "Marketing",
        "Shopify": "E-commerce",
        "ADP Payroll": "Payroll Services",
        "Paychex": "Payroll Services",
        "Gusto": "Payroll Services",
        "Square Merchant": "Payment Processing",
        "Stripe": "Payment Processing",
        "PayPal": "Payment Processing",
        "Uber": "Transportation",
        "Lyft": "Transportation",
        "DoorDash": "Food Delivery",
        "Grubhub": "Food Delivery",
        "Netflix": "Entertainment",
        "Spotify": "Entertainment",
        "Toast Restaurant": "Restaurant",
        "US Postal Service": "Shipping",
        "UPS": "Shipping",
        "FedEx": "Shipping",
        "QuickBooks": "Accounting Software",
        "Xero": "Accounting Software",
        "Salesforce": "CRM",
        "HubSpot": "CRM",
        "Intuit": "Accounting Software",
    }

    def __init__(self):
        self.fallback_enabled = True
        # Mutable copies so record_feedback() can extend them at runtime
        self.merchant_map = dict(self.MERCHANT_MAP)
        self.category_map = dict(self.CATEGORY_MAP)

    # ── Public API ────────────────────────────────────────────────────────────

    def enrich_description(self, raw_description: str) -> Optional[Dict]:
        """
        Enrich a single bank transaction description.
        Tries providers in order: NVIDIA → Mistral → rule-based.
        """
        if not raw_description or not raw_description.strip():
            return None

        provider = settings.AI_PROVIDER.lower()

        # Primary provider
        if provider == "nvidia":
            result = self._enrich_nvidia(raw_description)
            if result and result.confidence >= 0.65:
                return result.to_dict()
            # Auto-fallback to Mistral
            result = self._enrich_mistral(raw_description)
            if result and result.confidence >= 0.60:
                return result.to_dict()

        elif provider == "mistral":
            result = self._enrich_mistral(raw_description)
            if result and result.confidence >= 0.60:
                return result.to_dict()

        elif provider in ("openai", "ollama"):
            result = self._enrich_openai_compat(raw_description, provider)
            if result and result.confidence >= 0.60:
                return result.to_dict()

        # Final safety net: rule-based
        if self.fallback_enabled:
            result = self._enrich_rule_based(raw_description)
            if result:
                return result.to_dict()

        return None

    def batch_enrich(self, descriptions: List[str]) -> List[Optional[Dict]]:
        """Batch enrichment — sequential for now, can be parallelised."""
        return [self.enrich_description(d) for d in descriptions]

    def record_feedback(self, raw_description: str, corrected_merchant: str,
                        corrected_category: str = None):
        """
        Feedback loop: accountant correction updates the rule engine so future
        extractions for this description use the corrected values immediately.
        """
        desc_upper = raw_description.upper()
        cleaned = re.sub(r"[^A-Z0-9\s]", "", desc_upper).strip()
        if cleaned:
            self.merchant_map[cleaned] = corrected_merchant
        if corrected_category:
            self.category_map[corrected_merchant] = corrected_category
        logger.info("feedback_recorded", pattern=cleaned,
                    corrected_merchant=corrected_merchant)

    def generate_merchant_embeddings(self, merchant_names: List[str]) -> Dict[str, List[float]]:
        """
        Generate vector embeddings for semantic similarity matching (Level 2).
        Uses NVIDIA NIM embeddings endpoint if available, else returns empty dict.
        """
        if not merchant_names:
            return {}
        try:
            response = httpx.post(
                f"{settings.NVIDIA_BASE_URL}/embeddings",
                headers={
                    "Authorization": f"Bearer {settings.NVIDIA_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"input": merchant_names, "model": "nvidia/nv-embedqa-e5-v5"},
                timeout=20.0,
            )
            if response.status_code == 200:
                data = response.json()
                return {
                    merchant_names[item["index"]]: item["embedding"]
                    for item in data.get("data", [])
                }
        except Exception as e:
            logger.warning("embedding_generation_failed", error=str(e))
        return {}

    # ── NVIDIA NIM ────────────────────────────────────────────────────────────

    def _enrich_nvidia(self, raw_description: str) -> Optional[EnrichmentResult]:
        """Call NVIDIA NIM API (OpenAI-compatible endpoint)."""
        try:
            response = httpx.post(
                f"{settings.NVIDIA_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.NVIDIA_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.NVIDIA_MODEL,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user",
                         "content": f'Parse this bank transaction: "{raw_description}"'},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 400,
                    "response_format": {"type": "json_object"},
                },
                timeout=15.0,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return self._parse_ai_response(content, provider="nvidia")
        except httpx.HTTPStatusError as e:
            logger.warning("nvidia_api_error", status=e.response.status_code,
                           error=str(e)[:120])
        except Exception as e:
            logger.warning("nvidia_enrichment_failed", error=str(e)[:120])
        return None

    # ── Mistral ───────────────────────────────────────────────────────────────

    def _enrich_mistral(self, raw_description: str) -> Optional[EnrichmentResult]:
        """Call Mistral API."""
        try:
            response = httpx.post(
                f"{settings.MISTRAL_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.MISTRAL_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.MISTRAL_MODEL,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user",
                         "content": f'Parse this bank transaction: "{raw_description}"'},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 400,
                    "response_format": {"type": "json_object"},
                },
                timeout=15.0,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return self._parse_ai_response(content, provider="mistral")
        except httpx.HTTPStatusError as e:
            logger.warning("mistral_api_error", status=e.response.status_code,
                           error=str(e)[:120])
        except Exception as e:
            logger.warning("mistral_enrichment_failed", error=str(e)[:120])
        return None

    # ── OpenAI / Ollama compat ────────────────────────────────────────────────

    def _enrich_openai_compat(self, raw_description: str,
                               provider: str) -> Optional[EnrichmentResult]:
        """Call OpenAI or Ollama (both use the same SDK interface)."""
        try:
            from openai import OpenAI
            if provider == "openai":
                client = OpenAI(api_key=settings.OPENAI_API_KEY)
                model = "gpt-4o-mini"
            else:
                client = OpenAI(base_url=settings.OLLAMA_BASE_URL, api_key="ollama")
                model = settings.AI_MODEL_NAME

            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user",
                     "content": f'Parse this bank transaction: "{raw_description}"'},
                ],
                temperature=0.1,
                max_tokens=400,
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content
            return self._parse_ai_response(content, provider=provider)
        except Exception as e:
            logger.warning("openai_compat_failed", provider=provider, error=str(e)[:120])
        return None

    # ── Response parser ───────────────────────────────────────────────────────

    def _parse_ai_response(self, content: str,
                            provider: str = "ai") -> Optional[EnrichmentResult]:
        """Parse JSON response from any AI provider into EnrichmentResult."""
        try:
            # Strip markdown code fences if present
            content = re.sub(r"```(?:json)?", "", content).strip()
            data = json.loads(content)
            return EnrichmentResult(
                cleaned_description=data.get("cleaned_description", ""),
                merchant_name=data.get("merchant_name", "Unknown"),
                merchant_category=data.get("merchant_category"),
                invoice_numbers=data.get("invoice_numbers", []),
                reference_codes=data.get("reference_codes", []),
                transaction_type=data.get("transaction_type", "payment"),
                confidence=float(data.get("confidence", 0.75)),
                extracted_entities={"notes": data.get("notes", ""), "provider": provider},
                provider=provider,
            )
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning("ai_response_parse_failed", provider=provider, error=str(e))
            return None

    # ── Rule-based fallback ───────────────────────────────────────────────────

    def _enrich_rule_based(self, raw_description: str) -> Optional[EnrichmentResult]:
        """
        Regex + keyword extraction — zero API cost, works offline.
        Covers ~70% of common transactions.
        """
        desc_upper = raw_description.upper()

        # Merchant name
        merchant_name: Optional[str] = None
        for pattern, name in self.merchant_map.items():
            if re.search(pattern, desc_upper):
                merchant_name = name
                break

        if not merchant_name:
            # Extract first meaningful word after stripping noise
            cleaned_tmp = re.sub(
                r"(POS|DEBIT|CREDIT|ACH|WIRE|CHECK|PURCHASE|RECURRING|TRANSFER)", "",
                desc_upper,
            )
            cleaned_tmp = re.sub(r"[^A-Z0-9\s]", " ", cleaned_tmp)
            words = [w for w in cleaned_tmp.split() if len(w) > 2 and not w.isdigit()]
            merchant_name = words[0].title() if words else "Unknown"

        txn_type = self._detect_transaction_type(desc_upper)
        # Extract invoice numbers — handles INV-2026-0042, INV2026, PO-1234 etc.
        invoice_numbers = re.findall(r'INV[-_]?[\w\-]+', raw_description, re.IGNORECASE)
        invoice_numbers += re.findall(r'PO[-_]?[\w\-]+', raw_description, re.IGNORECASE)
        # Deduplicate and clean
        invoice_numbers = list(dict.fromkeys(
            n.rstrip('-_') for n in invoice_numbers if len(n) > 4
        ))
        reference_codes = re.findall(r"\b\d{6,}\b", raw_description)
        cleaned = self._clean_description(raw_description)
        category = self.category_map.get(merchant_name)

        confidence = 0.50
        if merchant_name and merchant_name != "Unknown":
            confidence = 0.72
        if category:
            confidence += 0.08
        if invoice_numbers:
            confidence += 0.05
        if txn_type != "payment":
            confidence += 0.05
        confidence = min(0.90, confidence)

        return EnrichmentResult(
            cleaned_description=cleaned,
            merchant_name=merchant_name,
            merchant_category=category,
            invoice_numbers=invoice_numbers,
            reference_codes=reference_codes,
            transaction_type=txn_type,
            confidence=confidence,
            extracted_entities={"method": "rule_based"},
            provider="rule_based",
        )

    def _detect_transaction_type(self, desc_upper: str) -> str:
        type_patterns = {
            "payroll":      ["PAYROLL", "ADP", "PAYCHEX", "GUSTO", "SALARY", "WAGE"],
            "subscription": ["SUBSCRIPTION", "RECURRING", "MONTHLY", "ANNUAL"],
            "refund":       ["REFUND", "RETURN", "CREDIT BACK", "REVERSAL"],
            "fee":          ["FEE", "CHARGE", "SERVICE CHARGE", "LATE FEE", "OVERDRAFT"],
            "transfer":     ["TRANSFER", "WIRE", "ACH TRANSFER", "ZELLE", "VENMO"],
            "deposit":      ["DEPOSIT", "INCOMING", "DIRECT DEP"],
            "withdrawal":   ["WITHDRAWAL", "ATM", "CASH WITHDRAWAL"],
            "interest":     ["INTEREST", "DIVIDEND", "APY", "YIELD"],
            "insurance":    ["INSURANCE", "PREMIUM", "POLICY"],
            "tax":          ["TAX", "IRS", "ESTIMATED TAX", "WITHHOLDING"],
        }
        for txn_type, keywords in type_patterns.items():
            for kw in keywords:
                if kw in desc_upper:
                    return txn_type
        return "payment"

    def _clean_description(self, raw: str) -> str:
        cleaned = re.sub(
            r"\b(POS|DEBIT|CREDIT|ACH|WIRE|CHECK|TRANSFER)\b", "", raw.upper()
        )
        cleaned = re.sub(r"\d{3}[-.\s]\d{3}[-.\s]\d{4}", "", cleaned)  # phone numbers
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned.title()


# ── Vendor Master Data Service ────────────────────────────────────────────────

class VendorMasterDataService:
    """
    Maintains a master vendor database across all firm clients.
    Enables cross-client learning and improves match accuracy.
    """

    def __init__(self, db_session):
        self.db = db_session
        self.enrichment = EnrichmentService()

    def upsert_vendor(self, firm_id: str, merchant_name: str,
                      category: str = None, aliases: List[str] = None):
        if aliases:
            for alias in aliases:
                pattern = re.sub(r"[^A-Z0-9\s]", "", alias.upper()).strip()
                if pattern:
                    self.enrichment.merchant_map[pattern] = merchant_name
        if category and merchant_name:
            self.enrichment.category_map[merchant_name] = category
        logger.info("vendor_upserted", firm_id=firm_id, merchant=merchant_name,
                    aliases=aliases or [])

    def find_vendor_by_alias(self, firm_id: str, raw_name: str) -> Optional[str]:
        if not raw_name:
            return None
        desc_upper = raw_name.upper()
        for pattern, name in self.enrichment.merchant_map.items():
            if re.search(pattern, desc_upper):
                return name
        known_vendors = list(self.enrichment.category_map.keys())
        if not known_vendors:
            return None
        try:
            from thefuzz import process
            match, score = process.extractOne(raw_name, known_vendors)
            if score >= 80:
                return match
        except Exception:
            pass
        return None

    def suggest_chart_account(self, firm_id: str, merchant_name: str,
                              transaction_type: str) -> Optional[str]:
        category = self.enrichment.category_map.get(merchant_name, "")
        account_map = {
            "Cloud Computing":      "6200 - Software & Cloud Services",
            "Software":             "6200 - Software & Cloud Services",
            "Payroll Services":     "6100 - Payroll Expenses",
            "Payment Processing":   "6300 - Merchant Fees",
            "Transportation":       "6400 - Travel & Transportation",
            "Food Delivery":        "6500 - Meals & Entertainment",
            "Shipping":             "6600 - Shipping & Postage",
            "E-commerce":           "6700 - Office Supplies",
            "Entertainment":        "6500 - Meals & Entertainment",
            "Insurance":            "6800 - Insurance",
            "Communications":       "6200 - Software & Cloud Services",
            "CRM":                  "6200 - Software & Cloud Services",
            "Design Tools":         "6200 - Software & Cloud Services",
            "Accounting Software":  "6200 - Software & Cloud Services",
        }
        if transaction_type == "payroll":
            return "6100 - Payroll Expenses"
        if transaction_type == "fee":
            return "6900 - Bank Fees & Charges"
        if transaction_type == "interest":
            return "7000 - Interest Income"
        return account_map.get(category)

    def record_feedback(self, firm_id: str, raw_description: str,
                        corrected_merchant: str, corrected_category: str = None):
        logger.info("vendor_alias_updated", firm_id=firm_id,
                    raw_description=raw_description,
                    corrected_merchant=corrected_merchant)
        self.enrichment.record_feedback(raw_description, corrected_merchant,
                                        corrected_category)
        self.upsert_vendor(firm_id, corrected_merchant,
                           category=corrected_category,
                           aliases=[raw_description])
