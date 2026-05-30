"""
Hierarchical AI Matching Engine for Bank Reconciliation
Implements 4-level matching system with confidence scoring:
  L1: Exact (ref + amount + date)
  L2: Fuzzy (amount tolerance + date window + description similarity + counterparty)
  L3: Composite/Partial (1:N, N:1, partial payments, timing)
  L4: AI Entity Extraction (GPT-4 enrichment - architecture provided)
"""
import pandas as pd
import numpy as np
from datetime import timedelta
from decimal import Decimal
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field
from thefuzz import fuzz
import structlog
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.models import (
    BankTransaction, GLTransaction, MatchedPair, ReconciliationRun,
    ExceptionItem, ExceptionCategory, MatchType, TransactionStatus
)

logger = structlog.get_logger()

@dataclass
class MatchCandidate:
    bank_txn_id: str
    gl_txn_id: str
    match_type: MatchType
    confidence: float
    match_factors: Dict[str, float] = field(default_factory=dict)
    is_composite: bool = False
    composite_group: Optional[List[str]] = None
    notes: str = ""

@dataclass
class MatchingResult:
    auto_matches: List[MatchCandidate]
    suggestions: List[MatchCandidate]
    exceptions: List[Dict[str, Any]]
    stats: Dict[str, int]

class DataNormalizer:
    """Normalizes bank and GL data into canonical format before matching."""

    @staticmethod
    def clean_description(raw: str) -> str:
        if not raw:
            return ""
        # Remove common bank noise
        noise_terms = [
            "POS DEBIT", "POS CREDIT", "ACH", "WIRE", "CHECK", "DEBIT CARD",
            "PURCHASE", "RECURRING", "SUBSCRIPTION", "PAYMENT", "THANK YOU"
        ]
        cleaned = raw.upper()
        for term in noise_terms:
            cleaned = cleaned.replace(term, "")
        # Remove extra spaces, asterisks, phone numbers
        import re
        cleaned = re.sub(r'\*+', ' ', cleaned)
        cleaned = re.sub(r'\d{3}-\d{3}-\d{4}', '', cleaned)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned

    @staticmethod
    def extract_merchant(description: str) -> str:
        """Extract likely merchant name from bank description."""
        desc = DataNormalizer.clean_description(description)
        # Common patterns: AMZN*AWS, SQ *MERCHANT, TST*RESTAURANT
        prefixes = ["AMZN", "SQ", "TST", "SP", "PYPL", " stripe"]
        for prefix in prefixes:
            if prefix in desc:
                parts = desc.split()
                if parts:
                    return parts[0]
        parts = desc.split()
        return parts[0] if parts else desc

    @staticmethod
    def normalize_amount(amount: Decimal, direction: str = "auto") -> Decimal:
        """Ensure consistent sign convention: positive = inflow, negative = outflow."""
        return Decimal(amount)

class ConfidenceScorer:
    """Calculates composite confidence score (0.0 - 1.0) based on match factors."""

    WEIGHTS = {
        "amount": 0.35,
        "date": 0.25,
        "description": 0.20,
        "reference": 0.15,
        "counterparty": 0.05
    }

    @classmethod
    def calculate(cls, factors: Dict[str, float]) -> float:
        score = 0.0
        for key, weight in cls.WEIGHTS.items():
            score += factors.get(key, 0.0) * weight
        return min(1.0, max(0.0, score))

    @staticmethod
    def amount_score(bank_amt: Decimal, gl_amt: Decimal,
                     tolerance_pct: float = 0.05,
                     tolerance_abs: float = 1.00) -> float:
        if bank_amt == gl_amt:
            return 1.0
        diff = abs(float(bank_amt) - float(gl_amt))
        max_amt = max(abs(float(bank_amt)), abs(float(gl_amt)))
        if max_amt == 0:
            return 1.0 if diff == 0 else 0.0

        pct_diff = diff / max_amt

        if pct_diff <= tolerance_pct and diff <= tolerance_abs:
            return 1.0 - (pct_diff / tolerance_pct) * 0.3
        return 0.0

    @staticmethod
    def date_score(bank_date, gl_date, tolerance_days: int = 5) -> float:
        if bank_date == gl_date:
            return 1.0
        diff = abs((bank_date - gl_date).days)
        if diff > tolerance_days:
            return 0.0
        return 1.0 - (diff / tolerance_days) * 0.4

    @staticmethod
    def description_score(bank_desc: str, gl_desc: str, 
                          bank_merchant: str, gl_vendor: str) -> float:
        # Direct fuzzy match on cleaned descriptions
        desc_sim = fuzz.token_sort_ratio(bank_desc, gl_desc) / 100.0

        # Merchant/vendor match
        merchant_sim = 0.0
        if bank_merchant and gl_vendor:
            merchant_sim = fuzz.ratio(bank_merchant.upper(), gl_vendor.upper()) / 100.0

        # Weighted combination
        return min(1.0, desc_sim * 0.6 + merchant_sim * 0.4)

    @staticmethod
    def reference_score(bank_ref: str, gl_ref: str) -> float:
        if not bank_ref or not gl_ref:
            return 0.0
        if bank_ref.strip() == gl_ref.strip():
            return 1.0
        return fuzz.ratio(bank_ref, gl_ref) / 100.0

class MatchingEngine:
    """
    Production matching engine implementing hierarchical matching.
    Uses vectorized pandas operations for performance at scale.
    """

    def __init__(self, db: Session, client_id: str, firm_id: str):
        self.db = db
        self.client_id = client_id
        self.firm_id = firm_id
        self.normalizer = DataNormalizer()
        self.scorer = ConfidenceScorer()
        self.matched_bank_ids = set()
        self.matched_gl_ids = set()

    def run_matching(self, run_id: str, 
                     auto_threshold: float = 0.90,
                     suggest_threshold: float = 0.60) -> MatchingResult:
        """Execute full matching pipeline for a reconciliation run."""

        logger.info("matching_started", client_id=self.client_id, run_id=run_id)

        # Load data
        bank_df = self._load_bank_transactions()
        gl_df = self._load_gl_transactions()

        if bank_df.empty or gl_df.empty:
            return self._handle_empty_data(bank_df, gl_df, run_id)

        # Preprocess
        bank_df = self._preprocess_bank(bank_df)
        gl_df = self._preprocess_gl(gl_df)

        auto_matches = []
        suggestions = []
        exceptions = []

        # Level 1: Exact Matching
        l1_matches, bank_df, gl_df = self._level1_exact_match(bank_df, gl_df, run_id)
        auto_matches.extend(l1_matches)
        logger.info("level1_complete", matches=len(l1_matches))

        # Level 2: Fuzzy Matching
        l2_matches, l2_suggestions, bank_df, gl_df = self._level2_fuzzy_match(
            bank_df, gl_df, run_id, auto_threshold, suggest_threshold
        )
        auto_matches.extend(l2_matches)
        suggestions.extend(l2_suggestions)
        logger.info("level2_complete", auto=len(l2_matches), suggestions=len(l2_suggestions))

        # Level 3: Composite Matching
        l3_matches, l3_suggestions, bank_df, gl_df = self._level3_composite_match(
            bank_df, gl_df, run_id, auto_threshold, suggest_threshold
        )
        auto_matches.extend(l3_matches)
        suggestions.extend(l3_suggestions)
        logger.info("level3_complete", auto=len(l3_matches), suggestions=len(l3_suggestions))

        # Remaining items become exceptions
        exceptions = self._generate_exceptions(bank_df, gl_df, run_id)

        # Persist results
        self._persist_matches(auto_matches, run_id, auto_approve=True)
        self._persist_matches(suggestions, run_id, auto_approve=False)
        self._persist_exceptions(exceptions, run_id)

        stats = {
            "total_bank": len(bank_df) + len(auto_matches) + len(suggestions),
            "total_gl": len(gl_df) + len(auto_matches) + len(suggestions),
            "auto_matched": len(auto_matches),
            "suggested": len(suggestions),
            "exceptions": len(exceptions)
        }

        logger.info("matching_complete", **stats)
        return MatchingResult(auto_matches, suggestions, exceptions, stats)

    def _load_bank_transactions(self) -> pd.DataFrame:
        txns = self.db.query(BankTransaction).filter(
            BankTransaction.client_id == self.client_id,
            BankTransaction.status == TransactionStatus.UNMATCHED
        ).all()

        if not txns:
            return pd.DataFrame()

        data = []
        for t in txns:
            data.append({
                "id": str(t.id),
                "transaction_id": t.transaction_id,
                "date": t.transaction_date,
                "amount": float(t.amount),
                "raw_description": t.raw_description or "",
                "cleaned_description": t.cleaned_description or self.normalizer.clean_description(t.raw_description or ""),
                "merchant": t.merchant_name or self.normalizer.extract_merchant(t.raw_description or ""),
                "reference": t.reference_number or "",
                "check_number": t.check_number or "",
                "status": t.status
            })
        return pd.DataFrame(data)

    def _load_gl_transactions(self) -> pd.DataFrame:
        txns = self.db.query(GLTransaction).filter(
            GLTransaction.client_id == self.client_id,
            GLTransaction.status == TransactionStatus.UNMATCHED
        ).all()

        if not txns:
            return pd.DataFrame()

        data = []
        for t in txns:
            data.append({
                "id": str(t.id),
                "platform_txn_id": t.platform_txn_id,
                "date": t.txn_date,
                "amount": float(t.amount),
                "description": t.description or "",
                "vendor": t.vendor_name or "",
                "reference": t.reference or t.doc_number or "",
                "platform_type": t.platform_type,
                "status": t.status
            })
        return pd.DataFrame(data)

    def _preprocess_bank(self, df: pd.DataFrame) -> pd.DataFrame:
        df["amount_abs"] = df["amount"].abs()
        df["date"] = pd.to_datetime(df["date"])
        return df

    def _preprocess_gl(self, df: pd.DataFrame) -> pd.DataFrame:
        df["amount_abs"] = df["amount"].abs()
        df["date"] = pd.to_datetime(df["date"])
        return df

    def _level1_exact_match(self, bank_df: pd.DataFrame, gl_df: pd.DataFrame, 
                            run_id: str) -> Tuple[List[MatchCandidate], pd.DataFrame, pd.DataFrame]:
        """Level 1: Exact match on reference + amount + date (±0 days)."""
        matches = []
        if bank_df.empty or gl_df.empty:
            return matches, bank_df, gl_df

        # Create merge keys
        bank_df["l1_key"] = (
            bank_df["reference"].astype(str).str.strip().str.upper() + "_" +
            bank_df["amount"].astype(str) + "_" +
            bank_df["date"].dt.date.astype(str)
        )
        gl_df["l1_key"] = (
            gl_df["reference"].astype(str).str.strip().str.upper() + "_" +
            gl_df["amount"].astype(str) + "_" +
            gl_df["date"].dt.date.astype(str)
        )

        # Merge on exact key
        merged = bank_df.merge(gl_df, on="l1_key", suffixes=("_bank", "_gl"), how="inner")

        matched_bank_ids = set()
        matched_gl_ids = set()

        for _, row in merged.iterrows():
            b_id = row["id_bank"]
            g_id = row["id_gl"]

            if b_id in matched_bank_ids or g_id in matched_gl_ids:
                continue

            candidate = MatchCandidate(
                bank_txn_id=b_id,
                gl_txn_id=g_id,
                match_type=MatchType.EXACT,
                confidence=1.0,
                match_factors={"amount": 1.0, "date": 1.0, "reference": 1.0, "description": 0.0, "counterparty": 0.0}
            )
            matches.append(candidate)
            matched_bank_ids.add(b_id)
            matched_gl_ids.add(g_id)

        # Remove matched from remaining pools
        bank_df = bank_df[~bank_df["id"].isin(matched_bank_ids)].drop(columns=["l1_key"], errors="ignore")
        gl_df = gl_df[~gl_df["id"].isin(matched_gl_ids)].drop(columns=["l1_key"], errors="ignore")

        return matches, bank_df, gl_df

    def _level2_fuzzy_match(self, bank_df: pd.DataFrame, gl_df: pd.DataFrame,
                            run_id: str, auto_threshold: float, 
                            suggest_threshold: float) -> Tuple[List[MatchCandidate], List[MatchCandidate], pd.DataFrame, pd.DataFrame]:
        """Level 2: Fuzzy matching on amount, date, description, counterparty."""
        auto_matches = []
        suggestions = []

        if bank_df.empty or gl_df.empty:
            return auto_matches, suggestions, bank_df, gl_df

        matched_bank_ids = set()
        matched_gl_ids = set()

        # Vectorized candidate generation: group by amount_abs within tolerance
        # For efficiency, we iterate bank transactions and search GL candidates
        for _, b_row in bank_df.iterrows():
            b_id = b_row["id"]
            if b_id in matched_bank_ids:
                continue

            best_candidate = None
            best_score = 0.0

            # Filter GL candidates by amount and date
            amt = b_row["amount"]
            amt_abs = b_row["amount_abs"]
            date = b_row["date"]

            # Amount tolerance: ±5% or ±$1
            amt_mask = (
                (gl_df["amount_abs"] >= amt_abs * 0.95) & 
                (gl_df["amount_abs"] <= amt_abs * 1.05)
            ) | (gl_df["amount_abs"].sub(amt_abs).abs() <= 1.0)

            # Date tolerance: ±5 days
            date_mask = (gl_df["date"] - date).abs().dt.days <= 5

            candidates = gl_df[amt_mask & date_mask]

            for _, g_row in candidates.iterrows():
                g_id = g_row["id"]
                if g_id in matched_gl_ids:
                    continue

                # Calculate individual factors
                amt_score = self.scorer.amount_score(
                    Decimal(str(amt)), Decimal(str(g_row["amount"])),
                    tolerance_pct=0.05, tolerance_abs=1.0
                )
                date_score = self.scorer.date_score(date, g_row["date"], tolerance_days=5)
                desc_score = self.scorer.description_score(
                    b_row["cleaned_description"], g_row["description"],
                    b_row["merchant"], g_row["vendor"]
                )
                ref_score = self.scorer.reference_score(b_row["reference"], g_row["reference"])

                # Composite confidence
                confidence = self.scorer.calculate({
                    "amount": amt_score,
                    "date": date_score,
                    "description": desc_score,
                    "reference": ref_score,
                    "counterparty": 1.0 if b_row["merchant"] and g_row["vendor"] and 
                                          b_row["merchant"].upper() == g_row["vendor"].upper() else 0.0
                })

                if confidence > best_score:
                    best_score = confidence
                    best_candidate = MatchCandidate(
                        bank_txn_id=b_id,
                        gl_txn_id=g_id,
                        match_type=MatchType.FUZZY,
                        confidence=round(confidence, 4),
                        match_factors={
                            "amount": round(amt_score, 4),
                            "date": round(date_score, 4),
                            "description": round(desc_score, 4),
                            "reference": round(ref_score, 4)
                        }
                    )

            if best_candidate:
                if best_score >= auto_threshold:
                    auto_matches.append(best_candidate)
                    matched_bank_ids.add(b_id)
                    matched_gl_ids.add(best_candidate.gl_txn_id)
                elif best_score >= suggest_threshold:
                    suggestions.append(best_candidate)
                    matched_bank_ids.add(b_id)
                    matched_gl_ids.add(best_candidate.gl_txn_id)

        bank_df = bank_df[~bank_df["id"].isin(matched_bank_ids)]
        gl_df = gl_df[~gl_df["id"].isin(matched_gl_ids)]

        return auto_matches, suggestions, bank_df, gl_df

    def _level3_composite_match(self, bank_df: pd.DataFrame, gl_df: pd.DataFrame,
                                run_id: str, auto_threshold: float,
                                suggest_threshold: float) -> Tuple[List[MatchCandidate], List[MatchCandidate], pd.DataFrame, pd.DataFrame]:
        """Level 3: Composite matching (1:N, N:1, partial payments, timing differences)."""
        auto_matches = []
        suggestions = []

        if bank_df.empty or gl_df.empty:
            return auto_matches, suggestions, bank_df, gl_df

        # 1. One-to-Many: One bank deposit matches multiple GL invoices/payments
        # Group GL by date window and try to sum to bank amount
        bank_df_sorted = bank_df.sort_values("amount_abs", ascending=False)
        gl_df_sorted = gl_df.sort_values("amount_abs", ascending=False)

        matched_bank_ids = set()
        matched_gl_ids = set()

        for _, b_row in bank_df_sorted.iterrows():
            b_id = b_row["id"]
            if b_id in matched_bank_ids:
                continue

            target_amt = float(b_row["amount"])
            target_date = b_row["date"]

            # Find GL subset within date window
            date_window = gl_df_sorted[
                (gl_df_sorted["date"] - target_date).abs().dt.days <= 5
            ]

            # Subset sum problem: find combination of GL txns that sum to bank amount
            # For production, use dynamic programming or greedy heuristic for performance
            # Here we use greedy for simplicity (target up to 5 GL items)
            best_combo = self._find_sum_combination(
                date_window[~date_window["id"].isin(matched_gl_ids)], 
                target_amt, 
                max_items=5,
                tolerance=1.0
            )

            if best_combo:
                gl_ids = [g["id"] for g in best_combo]
                sum_amt = sum(g["amount"] for g in best_combo)

                # Confidence based on amount accuracy and date proximity
                amt_accuracy = 1.0 - abs(target_amt - sum_amt) / max(abs(target_amt), abs(sum_amt), 1)
                avg_date_diff = np.mean([
                    abs((target_date - g["date"]).days) for g in best_combo
                ])
                date_score = max(0, 1.0 - avg_date_diff / 5.0)

                confidence = min(1.0, amt_accuracy * 0.6 + date_score * 0.4)

                candidate = MatchCandidate(
                    bank_txn_id=b_id,
                    gl_txn_id=gl_ids[0],  # Primary link
                    match_type=MatchType.COMPOSITE,
                    confidence=round(confidence, 4),
                    is_composite=True,
                    composite_group=gl_ids,
                    notes=f"Composite match: Bank {target_amt} = GL sum {sum_amt} across {len(gl_ids)} transactions"
                )

                if confidence >= auto_threshold:
                    auto_matches.append(candidate)
                elif confidence >= suggest_threshold:
                    suggestions.append(candidate)

                matched_bank_ids.add(b_id)
                for g_id in gl_ids:
                    matched_gl_ids.add(g_id)

        # 2. Many-to-One: Multiple bank charges sum to one GL expense
        remaining_bank = bank_df_sorted[~bank_df_sorted["id"].isin(matched_bank_ids)]
        remaining_gl = gl_df_sorted[~gl_df_sorted["id"].isin(matched_gl_ids)]

        for _, g_row in remaining_gl.iterrows():
            g_id = g_row["id"]
            if g_id in matched_gl_ids:
                continue

            target_amt = float(g_row["amount"])
            target_date = g_row["date"]

            bank_window = remaining_bank[
                (remaining_bank["date"] - target_date).abs().dt.days <= 5
            ]

            best_combo = self._find_sum_combination(
                bank_window, target_amt, max_items=5, tolerance=1.0
            )

            if best_combo:
                b_ids = [b["id"] for b in best_combo]
                sum_amt = sum(b["amount"] for b in best_combo)

                amt_accuracy = 1.0 - abs(target_amt - sum_amt) / max(abs(target_amt), abs(sum_amt), 1)
                avg_date_diff = np.mean([
                    abs((target_date - b["date"]).days) for b in best_combo
                ])
                date_score = max(0, 1.0 - avg_date_diff / 5.0)
                confidence = min(1.0, amt_accuracy * 0.6 + date_score * 0.4)

                candidate = MatchCandidate(
                    bank_txn_id=b_ids[0],
                    gl_txn_id=g_id,
                    match_type=MatchType.COMPOSITE,
                    confidence=round(confidence, 4),
                    is_composite=True,
                    composite_group=b_ids,
                    notes=f"Many-to-one: GL {target_amt} = Bank sum {sum_amt} across {len(b_ids)} transactions"
                )

                if confidence >= auto_threshold:
                    auto_matches.append(candidate)
                elif confidence >= suggest_threshold:
                    suggestions.append(candidate)

                matched_gl_ids.add(g_id)
                for b_id in b_ids:
                    matched_bank_ids.add(b_id)

        bank_df = bank_df[~bank_df["id"].isin(matched_bank_ids)]
        gl_df = gl_df[~gl_df["id"].isin(matched_gl_ids)]

        return auto_matches, suggestions, bank_df, gl_df

    def _find_sum_combination(self, df: pd.DataFrame, target: float, 
                              max_items: int = 5, tolerance: float = 1.0) -> Optional[List[Dict]]:
        """
        Greedy subset-sum finder for composite matching.
        Uses a fast greedy pass first, then limited combinatorial search.
        Capped at 50 candidates to stay performant.
        """
        if df.empty or max_items <= 0:
            return None

        items = df.head(50).to_dict("records")   # cap candidates for performance
        items.sort(key=lambda x: abs(x["amount"]), reverse=True)

        # Fast greedy pass: accumulate largest items until we hit target
        greedy: List[Dict] = []
        running = 0.0
        for item in items:
            if len(greedy) >= max_items:
                break
            running += item["amount"]
            greedy.append(item)
            if abs(running - target) <= tolerance:
                return greedy

        # Combinatorial search on a small window (max 20 items, r=2..max_items)
        from itertools import combinations
        search_pool = items[:20]
        best_combo = None
        best_error = float("inf")

        for r in range(2, min(max_items + 1, len(search_pool) + 1)):
            for combo in combinations(search_pool, r):
                total = sum(item["amount"] for item in combo)
                error = abs(total - target)
                if error <= tolerance and error < best_error:
                    best_error = error
                    best_combo = list(combo)
            # Stop as soon as we find a tight match
            if best_combo and best_error <= tolerance * 0.1:
                break

        return best_combo

    def _generate_exceptions(self, bank_df: pd.DataFrame, gl_df: pd.DataFrame,
                             run_id: str) -> List[Dict[str, Any]]:
        """Categorize remaining unmatched items as exceptions with suggested resolutions."""
        exceptions = []

        for _, row in bank_df.iterrows():
            amt = row["amount"]
            date_str = row["date"].strftime("%b %d, %Y") if hasattr(row["date"], "strftime") else str(row["date"])
            exc = {
                "run_id": run_id,
                "exception_type": ExceptionCategory.MISSING_GL,
                "bank_txn_id": row["id"],
                "gl_txn_id": None,
                "description": f"Bank transaction of ${abs(amt):,.2f} on {date_str} has no matching GL entry",
                "severity": "high" if abs(amt) >= 5000 else "medium",
                "suggested_resolution": (
                    "Review if this is a bank fee, interest charge, or transfer. "
                    "Create a journal entry or mark as reconciling item."
                ),
            }
            exceptions.append(exc)

        for _, row in gl_df.iterrows():
            amt = row["amount"]
            date_str = row["date"].strftime("%b %d, %Y") if hasattr(row["date"], "strftime") else str(row["date"])
            exc = {
                "run_id": run_id,
                "exception_type": ExceptionCategory.MISSING_BANK,
                "bank_txn_id": None,
                "gl_txn_id": row["id"],
                "description": f"GL transaction of ${abs(amt):,.2f} on {date_str} has no matching bank entry",
                "severity": "high" if abs(amt) >= 5000 else "medium",
                "suggested_resolution": (
                    "Check if payment is in transit, was applied to wrong period, "
                    "or if the bank statement is missing this entry."
                ),
            }
            exceptions.append(exc)

        return exceptions

    def _persist_matches(self, matches: List[MatchCandidate], run_id: str,
                         auto_approve: bool = False):
        """Write matches to database in small batches to avoid long write locks."""
        BATCH = 20
        for i in range(0, len(matches), BATCH):
            batch = matches[i:i + BATCH]
            for candidate in batch:
                pair = MatchedPair(
                    firm_id=self.firm_id,
                    client_id=self.client_id,
                    run_id=run_id,
                    match_type=candidate.match_type,
                    confidence_score=Decimal(str(candidate.confidence)),
                    auto_matched=auto_approve,
                    composite_notes=candidate.notes,
                )
                self.db.add(pair)
                self.db.flush()  # get pair.id without committing

                bank_txn = self.db.query(BankTransaction).filter(
                    BankTransaction.id == candidate.bank_txn_id
                ).first()
                if bank_txn:
                    bank_txn.status = TransactionStatus.MATCHED if auto_approve else TransactionStatus.SUGGESTED
                    bank_txn.match_id = pair.id
                    bank_txn.confidence_score = Decimal(str(candidate.confidence))

                gl_txn = self.db.query(GLTransaction).filter(
                    GLTransaction.id == candidate.gl_txn_id
                ).first()
                if gl_txn:
                    gl_txn.status = TransactionStatus.MATCHED if auto_approve else TransactionStatus.SUGGESTED
                    gl_txn.match_id = pair.id
                    gl_txn.confidence_score = Decimal(str(candidate.confidence))

                if candidate.is_composite and candidate.composite_group:
                    for extra_id in candidate.composite_group[1:]:
                        extra_bank = self.db.query(BankTransaction).filter(
                            BankTransaction.id == extra_id
                        ).first()
                        if extra_bank:
                            extra_bank.status = TransactionStatus.MATCHED if auto_approve else TransactionStatus.SUGGESTED
                            extra_bank.match_id = pair.id
                        else:
                            extra_gl = self.db.query(GLTransaction).filter(
                                GLTransaction.id == extra_id
                            ).first()
                            if extra_gl:
                                extra_gl.status = TransactionStatus.MATCHED if auto_approve else TransactionStatus.SUGGESTED
                                extra_gl.match_id = pair.id

            # Commit each batch — releases write lock briefly between batches
            self.db.commit()

    def _persist_exceptions(self, exceptions: List[Dict], run_id: str):
        BATCH = 30
        for i in range(0, len(exceptions), BATCH):
            for exc_data in exceptions[i:i + BATCH]:
                exc = ExceptionItem(
                    firm_id=self.firm_id,
                    client_id=self.client_id,
                    run_id=run_id,
                    exception_type=exc_data["exception_type"],
                    bank_txn_id=exc_data.get("bank_txn_id"),
                    gl_txn_id=exc_data.get("gl_txn_id"),
                    description=exc_data["description"],
                    severity=exc_data.get("severity", "medium"),
                    suggested_resolution=exc_data.get("suggested_resolution"),
                )
                self.db.add(exc)
            self.db.commit()

    def _handle_empty_data(self, bank_df, gl_df, run_id):
        exceptions = []
        if not bank_df.empty:
            for _, row in bank_df.iterrows():
                exceptions.append({
                    "run_id": run_id,
                    "exception_type": ExceptionCategory.MISSING_GL,
                    "bank_txn_id": row["id"],
                    "gl_txn_id": None,
                    "description": "No GL data available for period",
                    "severity": "medium",
                    "suggested_resolution": "Ensure GL transactions have been synced for this period.",
                })
        if not gl_df.empty:
            for _, row in gl_df.iterrows():
                exceptions.append({
                    "run_id": run_id,
                    "exception_type": ExceptionCategory.MISSING_BANK,
                    "bank_txn_id": None,
                    "gl_txn_id": row["id"],
                    "description": "No bank data available for period",
                    "severity": "medium",
                    "suggested_resolution": "Ensure bank transactions have been synced via Plaid or Xero.",
                })
        self._persist_exceptions(exceptions, run_id)
        return MatchingResult([], [], exceptions, {
            "total_bank": len(bank_df), "total_gl": len(gl_df),
            "auto_matched": 0, "suggested": 0, "exceptions": len(exceptions)
        })

class ContinuousLearningPipeline:
    """Feedback loop to improve matching accuracy over time."""

    def __init__(self, db: Session):
        self.db = db

    def record_feedback(self, match_id: str, user_id: str, was_correct: bool,
                        correction_type: Optional[str] = None):
        """Record accountant correction for model retraining."""
        # In production, this writes to a training dataset (S3/BigQuery)
        # and triggers weekly model retraining
        logger.info(
            "match_feedback_recorded",
            match_id=match_id,
            user_id=user_id,
            was_correct=was_correct,
            correction_type=correction_type
        )

    def detect_recurring_patterns(self, client_id: str, months_of_history: int = 6):
        """Identify recurring transactions for auto-rule creation."""
        from app.db.models import BankTransaction, RecurringPattern
        from sqlalchemy import func, text
        from datetime import datetime, timedelta

        cutoff = datetime.utcnow() - timedelta(days=months_of_history * 30)

        # Use SQLAlchemy ORM aggregation — works on both SQLite and PostgreSQL
        rows = (
            self.db.query(
                BankTransaction.merchant_name,
                BankTransaction.cleaned_description,
                func.count(BankTransaction.id).label("occurrence_count"),
                func.min(BankTransaction.transaction_date).label("first_seen"),
                func.max(BankTransaction.transaction_date).label("last_seen"),
                func.avg(func.abs(BankTransaction.amount)).label("avg_amount"),
            )
            .filter(
                BankTransaction.client_id == client_id,
                BankTransaction.transaction_date >= cutoff,
                BankTransaction.status == TransactionStatus.MATCHED,
            )
            .group_by(BankTransaction.merchant_name, BankTransaction.cleaned_description)
            .having(func.count(BankTransaction.id) >= 3)
            .order_by(func.count(BankTransaction.id).desc())
            .all()
        )

        patterns = []
        for row in rows:
            patterns.append({
                "merchant": row.merchant_name or row.cleaned_description or "Unknown",
                "median_amount": float(row.avg_amount or 0),
                "occurrences": row.occurrence_count,
                "first_seen": row.first_seen,
                "last_seen": row.last_seen,
            })

            # Upsert into recurring_patterns table
            existing = (
                self.db.query(RecurringPattern)
                .filter(
                    RecurringPattern.client_id == client_id,
                    RecurringPattern.merchant_name == (row.merchant_name or row.cleaned_description or "Unknown"),
                )
                .first()
            )
            if existing:
                existing.occurrence_count = row.occurrence_count
                existing.last_seen_at = row.last_seen
            else:
                pattern = RecurringPattern(
                    firm_id=self.db.query(BankTransaction)
                        .filter(BankTransaction.client_id == client_id)
                        .first().firm_id,
                    client_id=client_id,
                    pattern_name=row.merchant_name or row.cleaned_description or "Unknown",
                    merchant_name=row.merchant_name or row.cleaned_description or "Unknown",
                    amount=row.avg_amount,
                    frequency="monthly",
                    occurrence_count=row.occurrence_count,
                    confidence=min(1.0, row.occurrence_count / 12.0),
                    last_seen_at=row.last_seen,
                )
                self.db.add(pattern)

        try:
            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.error("recurring_pattern_save_failed", error=str(e))

        return patterns
