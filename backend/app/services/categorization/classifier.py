import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from app.core.config import settings
from app.services.parsers.base import normalize_merchant_name

# Seed training corpus of Indian transactions, VPAs, and banking narrations
SEED_TRAINING_CORPUS: List[Tuple[str, str]] = [
    # Food & Dining
    ("swiggy order bundl technologies swiggy@icici", "Food & Dining"),
    ("zomato online ordering zomato@paytm dinner meal", "Food & Dining"),
    ("eatclub box8 mojopizza order food lunch", "Food & Dining"),
    ("mcdonalds burger king kfc restaurant cafe dining", "Food & Dining"),
    ("starbucks coffee blue tokai chai point cafe", "Food & Dining"),
    ("haldirams bikanervala sweet shop restaurant meal", "Food & Dining"),
    ("dominos pizza hut pizza delivery food dinner", "Food & Dining"),
    ("lunch meal cafe dining restaurant tasty bites", "Food & Dining"),
    ("breakfast lunch dinner restaurant bakery coffee", "Food & Dining"),

    # Groceries & Essentials
    ("zepto grocery delivery 10 mins instant delivery", "Groceries & Essentials"),
    ("blinkit quick commerce grofers vegetables milk", "Groceries & Essentials"),
    ("bigbasket bb daily superstore groceries fruits", "Groceries & Essentials"),
    ("dunzo daily grocery items vegetables milk bread", "Groceries & Essentials"),
    ("dmart retail essentials groceries home needs", "Groceries & Essentials"),
    ("nature basket gourmet grocery fresh produce", "Groceries & Essentials"),

    # Shopping & E-Commerce
    ("amazon pay marketplace online shopping amzn", "Shopping & E-Commerce"),
    ("flipkart internet private limited e-commerce order", "Shopping & E-Commerce"),
    ("myntra designs fashion clothing apparel", "Shopping & E-Commerce"),
    ("ajio reliance retail fashion apparel shopping", "Shopping & E-Commerce"),
    ("nykaa beauty cosmetics personal care", "Shopping & E-Commerce"),
    ("meesho online shopping clothes electronics", "Shopping & E-Commerce"),
    ("croma electronics tata digital appliance store", "Shopping & E-Commerce"),

    # Transport & Travel
    ("uber rides trip cab booking uber@okhdfcbank", "Transport & Travel"),
    ("ola cabs ani technologies auto taxi ride", "Transport & Travel"),
    ("rapido bike taxi commute auto ride", "Transport & Travel"),
    ("irctc train ticket booking railway reservation", "Transport & Travel"),
    ("makemytrip flight hotel holiday booking travel", "Transport & Travel"),
    ("indigo airlines flight ticket air travel boarding", "Transport & Travel"),
    ("hpcl petrol pump fuel diesel bpcl iocl gas station", "Transport & Travel"),
    ("metro rail smart card transit commute ticket", "Transport & Travel"),

    # Bills & Utilities
    ("reliance jio prepaid recharge mobile plan", "Bills & Utilities"),
    ("bharti airtel postpaid bill broadband dth", "Bills & Utilities"),
    ("vodafone idea vi mobile bill recharge", "Bills & Utilities"),
    ("bescom bangalore electricity bill utility power", "Bills & Utilities"),
    ("tata power electricity utility power supply bill", "Bills & Utilities"),
    ("act fibernet internet broadband wifi bill", "Bills & Utilities"),
    ("mahanagar gas piped natural gas png utility bill", "Bills & Utilities"),

    # Housing & Rent
    ("house rent landlord flat apartment monthly rent", "Housing & Rent"),
    ("nobroker pay rent maintenance charges landlord", "Housing & Rent"),
    ("society maintenance apartment association welfare fund", "Housing & Rent"),

    # Entertainment & OTT
    ("netflix entertainment subscription streaming monthly", "Entertainment & OTT"),
    ("spotify music audio streaming premium plan", "Entertainment & OTT"),
    ("disney plus hotstar vip premium streaming", "Entertainment & OTT"),
    ("bookmyshow movie cinema ticket pvr inox", "Entertainment & OTT"),
    ("youtube premium google streaming subscription", "Entertainment & OTT"),

    # Health & Medical
    ("apollo pharmacy healthcare medicines tablets", "Health & Medical"),
    ("pharmeasy online medicine order diagnostic", "Health & Medical"),
    ("tata 1mg healthcare lab test prescription", "Health & Medical"),
    ("practo doctor consultation clinic visit hospital", "Health & Medical"),
    ("dr lal pathlabs blood test pathology health checkup", "Health & Medical"),

    # Loans & EMIs
    ("hdfc bank auto debit loan emi personal loan", "Loans & EMIs"),
    ("sbi home loan installment emi credit", "Loans & EMIs"),
    ("bajaj finserv consumer durable loan emi", "Loans & EMIs"),
    ("cred credit card bill payment cred@axis", "Loans & EMIs"),

    # Salary & Income
    ("salary credit payroll monthly salary tech corp", "Salary & Income"),
    ("neft salary deposit infotech solutions payroll", "Salary & Income"),
    ("freelance consulting payout client invoice credit", "Salary & Income"),

    # Business & Investments
    ("wholesale stock supplier inventory procurement gst", "Business Inventory & Supplies"),
    ("office supplies saas cloud hosting workspace domain", "Business Operations"),
    ("client invoice settlement retail sales payout", "Business Sales"),
    ("mutual fund sip dividend interest zerodha groww", "Investment Returns"),
]

# Priority 3: Trusted merchant VPAs and exact canonical handles
TRUSTED_MERCHANT_METADATA: Dict[str, Tuple[str, str]] = {
    "swiggy@icici": ("Food & Dining", "Verified merchant VPA (swiggy@icici)"),
    "zomato@paytm": ("Food & Dining", "Verified merchant VPA (zomato@paytm)"),
    "uber@okhdfcbank": ("Transport & Travel", "Verified merchant VPA (uber@okhdfcbank)"),
    "cred@axis": ("Loans & EMIs", "Verified merchant VPA (cred@axis)"),
    "zepto@ybl": ("Groceries & Essentials", "Verified merchant VPA (zepto@ybl)"),
    "blinkit@okicici": ("Groceries & Essentials", "Verified merchant VPA (blinkit@okicici)"),
    "bigbasket@icici": ("Groceries & Essentials", "Verified merchant VPA (bigbasket@icici)"),
    "netflix": ("Entertainment & OTT", "Trusted merchant billing entity (Netflix)"),
    "spotify": ("Entertainment & OTT", "Trusted merchant billing entity (Spotify)"),
    "irctc": ("Transport & Travel", "Trusted rail ticketing merchant (IRCTC)"),
    "tatapower": ("Bills & Utilities", "Trusted utility billing entity (Tata Power)"),
    "bescom": ("Bills & Utilities", "Trusted utility billing entity (BESCOM)"),
    "actfibernet": ("Bills & Utilities", "Trusted broadband billing entity (ACT Fibernet)"),
}

# Priority 4: Deterministic Indian merchant & narration keyword dictionary
BUILTIN_INDIAN_RULES: Dict[str, str] = {
    "swiggy": "Food & Dining",
    "bundl": "Food & Dining",
    "zomato": "Food & Dining",
    "eatclub": "Food & Dining",
    "mcdonald": "Food & Dining",
    "kfc": "Food & Dining",
    "burger king": "Food & Dining",
    "starbucks": "Food & Dining",
    "domino": "Food & Dining",
    "pizza hut": "Food & Dining",
    "zepto": "Groceries & Essentials",
    "blinkit": "Groceries & Essentials",
    "bigbasket": "Groceries & Essentials",
    "grofers": "Groceries & Essentials",
    "dmart": "Groceries & Essentials",
    "amazon": "Shopping & E-Commerce",
    "amzn": "Shopping & E-Commerce",
    "flipkart": "Shopping & E-Commerce",
    "myntra": "Shopping & E-Commerce",
    "ajio": "Shopping & E-Commerce",
    "nykaa": "Shopping & E-Commerce",
    "meesho": "Shopping & E-Commerce",
    "uber": "Transport & Travel",
    "ola": "Transport & Travel",
    "rapido": "Transport & Travel",
    "irctc": "Transport & Travel",
    "makemytrip": "Transport & Travel",
    "indigo": "Transport & Travel",
    "petrol": "Transport & Travel",
    "hpcl": "Transport & Travel",
    "bpcl": "Transport & Travel",
    "iocl": "Transport & Travel",
    "jio": "Bills & Utilities",
    "airtel": "Bills & Utilities",
    "bescom": "Bills & Utilities",
    "tata power": "Bills & Utilities",
    "electricity": "Bills & Utilities",
    "fibernet": "Bills & Utilities",
    "rent": "Housing & Rent",
    "landlord": "Housing & Rent",
    "nobroker": "Housing & Rent",
    "maintenance": "Housing & Rent",
    "netflix": "Entertainment & OTT",
    "spotify": "Entertainment & OTT",
    "hotstar": "Entertainment & OTT",
    "bookmyshow": "Entertainment & OTT",
    "apollo": "Health & Medical",
    "pharmeasy": "Health & Medical",
    "1mg": "Health & Medical",
    "pharmacy": "Health & Medical",
    "emi": "Loans & EMIs",
    "loan": "Loans & EMIs",
    "cred": "Loans & EMIs",
    "salary": "Salary & Income",
    "payroll": "Salary & Income",
    "dividend": "Investment Returns",
    "mutual fund": "Investment Returns",
}

# Ambiguous multi-item / generic merchants that must NOT have SKU-level category invented automatically
AMBIGUOUS_MERCHANT_REGEX = re.compile(
    r"\b(?:general\s+stores?|kirana|departmental\s+stores?|department\s+stores?|"
    r"variety\s+stores?|provision\s+stores?|super\s*market|hyper\s*market|"
    r"trading\s+co|enterprises|retail\s+mart|mini\s+mart|atm\s+w/d|"
    r"cash\s+withdrawal|self\s+transfer|misc(?:ellaneous)?|sundry|pos\s+purchase)\b",
    re.IGNORECASE,
)


def normalize_merchant_text(payee: str, vpa: Optional[str] = None, description: str = "") -> str:
    base = normalize_merchant_name(payee or "")
    vpa_tokens = re.sub(r"[^a-z0-9\s]", " ", (vpa or "").lower())
    desc_clean = re.sub(r"\b(?:upi|imps|neft|rtgs|payto|pos|atm|ref|txn)\b", " ", (description or "").lower())
    desc_clean = re.sub(r"[^a-z0-9\s]", " ", desc_clean)
    combined = " ".join(f"{base.lower()} {vpa_tokens} {desc_clean}".split())
    return combined or (payee or "unknown").strip().lower()


def _keyword_matches(kw: str, haystack: str) -> bool:
    if len(kw) <= 4 or " " not in kw:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", haystack))
    return kw in haystack


class CategorizationPipeline:
    """
    6-Tier Transaction Categorization Engine:
    1. Explicit user category (`user`)
    2. Remembered workspace merchant rules & workspace learned preferences (`rule`)
    3. Trusted merchant metadata (`keyword` / `merchant_metadata`)
    4. Deterministic Indian keyword rules (`keyword` / `deterministic_rule`)
    5. Scikit-learn TF-IDF + Logistic Regression classifier (`ml`)
    6. Ambiguous / low-confidence `needs_review` fallback (`ml` / `needs_review`)
    """

    def __init__(self) -> None:
        self.vectorizer, self.classifier = self._fit_model(SEED_TRAINING_CORPUS)

    @staticmethod
    def _fit_model(corpus: List[Tuple[str, str]]) -> Tuple[TfidfVectorizer, LogisticRegression]:
        texts = [item[0] for item in corpus]
        labels = [item[1] for item in corpus]
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, lowercase=True)
        clf = LogisticRegression(max_iter=1000, C=2.0)
        X = vec.fit_transform(texts)
        clf.fit(X, labels)
        return vec, clf

    def retrain_with_user_corrections(self, user_corrections: List[Tuple[str, str]]) -> None:
        """Retrains the ML model combining seed dataset + user corrections."""
        combined_corpus = list(SEED_TRAINING_CORPUS) + list(user_corrections)
        self.vectorizer, self.classifier = self._fit_model(combined_corpus)

    def _ml_ranked_predictions(
        self,
        feature_text: str,
        workspace_corrections: Optional[List[Tuple[str, str]]] = None,
    ) -> List[Dict[str, Any]]:
        vec = self.vectorizer
        clf = self.classifier
        if workspace_corrections:
            vec, clf = self._fit_model(list(SEED_TRAINING_CORPUS) + list(workspace_corrections))

        X_test = vec.transform([feature_text])
        probs = clf.predict_proba(X_test)[0]
        ranked_idx = np.argsort(probs)[::-1]
        return [
            {
                "category": str(clf.classes_[idx]),
                "confidence": round(float(probs[idx]), 2),
            }
            for idx in ranked_idx[:4]
        ]

    @staticmethod
    def _build_response(
        *,
        category: str,
        suggested_category: Optional[str],
        confidence: float,
        source: str,
        priority_tier: str,
        priority_rank: int,
        matched_pattern: Optional[str],
        normalized_merchant: str,
        alternatives: List[Dict[str, Any]],
        explanation: str,
        auto_threshold: float,
        suggest_threshold: float,
        force_needs_review: bool = False,
        force_auto: bool = False,
    ) -> Dict[str, Any]:
        if force_auto:
            review_status = "auto"
            needs_review = False
            apply_category = True
        elif force_needs_review or confidence < suggest_threshold:
            review_status = "needs_review"
            needs_review = True
            apply_category = False
        elif confidence >= auto_threshold:
            review_status = "auto"
            needs_review = False
            apply_category = True
        else:
            review_status = "suggested"
            needs_review = True
            apply_category = False

        return {
            "category": category,
            "suggested_category": suggested_category,
            "confidence": round(float(confidence), 2),
            "source": source,
            "priority_tier": priority_tier,
            "priority_rank": priority_rank,
            "review_status": review_status,
            "apply_category": apply_category,
            "needs_review": needs_review,
            "matched_pattern": matched_pattern,
            "normalized_merchant": normalized_merchant,
            "alternatives": alternatives,
            "explanation": explanation,
            "thresholds": {
                "auto": auto_threshold,
                "suggest": suggest_threshold,
                "provisional": True,
            },
        }

    def categorize(
        self,
        payee: str,
        vpa: Optional[str] = None,
        description: str = "",
        user_rules: Optional[List[Dict[str, Any]]] = None,
        *,
        direction: Optional[str] = None,
        explicit_category_name: Optional[str] = None,
        workspace_preferences: Optional[Dict[str, Dict[str, Any]]] = None,
        workspace_corrections: Optional[List[Tuple[str, str]]] = None,
        auto_threshold: Optional[float] = None,
        suggest_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        auto_th = auto_threshold if auto_threshold is not None else settings.CATEGORY_AUTO_CONFIDENCE_THRESHOLD
        sugg_th = suggest_threshold if suggest_threshold is not None else settings.CATEGORY_SUGGEST_CONFIDENCE_THRESHOLD

        norm_merchant = normalize_merchant_name(payee or "")
        feature_text = normalize_merchant_text(payee, vpa, description)
        raw_target = f"{payee or ''} {vpa or ''} {description or ''}".lower()
        vpa_lower = (vpa or "").strip().lower()
        payee_lower = norm_merchant.lower()

        ml_ranked: List[Dict[str, Any]] = []
        try:
            ml_ranked = self._ml_ranked_predictions(feature_text, workspace_corrections=workspace_corrections)
        except Exception:
            ml_ranked = []

        # TIER 1: Explicit User Category
        if explicit_category_name:
            alts = [a for a in ml_ranked if a["category"] != explicit_category_name][:3]
            return self._build_response(
                category=explicit_category_name,
                suggested_category=None,
                confidence=1.0,
                source="user",
                priority_tier="explicit_user",
                priority_rank=1,
                matched_pattern="explicit_user_selection",
                normalized_merchant=norm_merchant,
                alternatives=alts,
                explanation=f"Explicit user-selected category '{explicit_category_name}'.",
                auto_threshold=auto_th,
                suggest_threshold=sugg_th,
                force_auto=True,
            )

        # TIER 2A: Remembered Workspace Merchant Rules
        if user_rules:
            for rule in sorted(user_rules, key=lambda r: r.get("priority", 10)):
                pattern = str(rule.get("match_pattern", "")).strip().lower()
                match_type = str(rule.get("match_type", "contains")).lower()
                category_name = rule.get("category_name")
                if not pattern or not category_name:
                    continue

                matched = (
                    (match_type == "vpa" and vpa_lower and pattern in vpa_lower)
                    or (
                        match_type == "exact"
                        and (
                            pattern == payee_lower
                            or pattern == (payee or "").strip().lower()
                            or (vpa_lower and pattern == vpa_lower)
                        )
                    )
                    or (match_type == "contains" and pattern in raw_target)
                )
                if matched:
                    alts = [a for a in ml_ranked if a["category"] != category_name][:3]
                    return self._build_response(
                        category=category_name,
                        suggested_category=None,
                        confidence=1.0,
                        source="rule",
                        priority_tier="workspace_rule",
                        priority_rank=2,
                        matched_pattern=pattern,
                        normalized_merchant=norm_merchant,
                        alternatives=alts,
                        explanation=f"Matched remembered workspace rule '{pattern}' ({match_type}).",
                        auto_threshold=auto_th,
                        suggest_threshold=sugg_th,
                        force_auto=True,
                    )

        # TIER 2B: Workspace Learned Merchant Preferences (from prior manual corrections)
        if workspace_preferences:
            pref = workspace_preferences.get(vpa_lower) or workspace_preferences.get(payee_lower)
            if pref and pref.get("category_name"):
                pref_cat = str(pref["category_name"])
                corr_count = int(pref.get("count", 1))
                conf = 0.92 if corr_count >= 2 else 0.78
                alts = [a for a in ml_ranked if a["category"] != pref_cat][:3]
                return self._build_response(
                    category=pref_cat,
                    suggested_category=pref_cat if conf < auto_th else None,
                    confidence=conf,
                    source="rule",
                    priority_tier="workspace_learned_preference",
                    priority_rank=2,
                    matched_pattern=payee_lower or vpa_lower,
                    normalized_merchant=norm_merchant,
                    alternatives=alts,
                    explanation=(
                        f"Matched workspace-specific learned merchant preference from {corr_count} prior manual "
                        f"correction(s) for '{norm_merchant}'."
                    ),
                    auto_threshold=auto_th,
                    suggest_threshold=sugg_th,
                )

        # TIER 3: Trusted Merchant Metadata
        meta_haystack = f"{vpa_lower} {feature_text}"
        for token, (cat_name, meta_reason) in TRUSTED_MERCHANT_METADATA.items():
            if ("@" in token and token in vpa_lower) or ("@" not in token and _keyword_matches(token, meta_haystack)):
                alts = [a for a in ml_ranked if a["category"] != cat_name][:3]
                return self._build_response(
                    category=cat_name,
                    suggested_category=None,
                    confidence=0.96,
                    source="keyword",
                    priority_tier="merchant_metadata",
                    priority_rank=3,
                    matched_pattern=token,
                    normalized_merchant=norm_merchant,
                    alternatives=alts,
                    explanation=f"{meta_reason}.",
                    auto_threshold=auto_th,
                    suggest_threshold=sugg_th,
                    force_auto=True,
                )

        is_ambiguous_store = bool(AMBIGUOUS_MERCHANT_REGEX.search(f"{norm_merchant} {description or ''}"))

        # TIER 4: Deterministic Indian Merchant & Narration Rules
        if not is_ambiguous_store:
            for kw, cat_name in BUILTIN_INDIAN_RULES.items():
                if _keyword_matches(kw, raw_target) or _keyword_matches(kw, feature_text):
                    if direction == "credit" and cat_name not in {"Salary & Income", "Business Sales", "Investment Returns"}:
                        continue
                    alts = [a for a in ml_ranked if a["category"] != cat_name][:3]
                    return self._build_response(
                        category=cat_name,
                        suggested_category=None,
                        confidence=0.95,
                        source="keyword",
                        priority_tier="deterministic_rule",
                        priority_rank=4,
                        matched_pattern=kw,
                        normalized_merchant=norm_merchant,
                        alternatives=alts,
                        explanation=f"Matched deterministic rule keyword '{kw}' in normalized merchant narration.",
                        auto_threshold=auto_th,
                        suggest_threshold=sugg_th,
                    )

        # TIER 5 & 6: ML Prediction + Ambiguous/Low-Confidence Needs-Review Fallback
        if ml_ranked:
            top = ml_ranked[0]
            top_cat = top["category"]
            top_conf = float(top["confidence"])
            alts = ml_ranked[1:4]

            if is_ambiguous_store:
                capped_conf = min(top_conf, 0.52)
                return self._build_response(
                    category="Uncategorized",
                    suggested_category=top_cat if top_conf >= 0.25 else None,
                    confidence=capped_conf,
                    source="ml",
                    priority_tier="needs_review",
                    priority_rank=6,
                    matched_pattern="ambiguous_multi_item_merchant",
                    normalized_merchant=norm_merchant,
                    alternatives=ml_ranked[:3],
                    explanation=(
                        f"Flagged for review: '{norm_merchant}' appears to be a generic/multi-category merchant "
                        "and purchased items cannot be inferred from the merchant name alone."
                    ),
                    auto_threshold=auto_th,
                    suggest_threshold=sugg_th,
                    force_needs_review=True,
                )

            if top_conf >= auto_th:
                return self._build_response(
                    category=top_cat,
                    suggested_category=None,
                    confidence=top_conf,
                    source="ml",
                    priority_tier="ml_prediction",
                    priority_rank=5,
                    matched_pattern="tfidf_logistic_regression",
                    normalized_merchant=norm_merchant,
                    alternatives=alts,
                    explanation=(
                        f"TF-IDF + Logistic Regression predicted '{top_cat}' at {int(round(top_conf * 100))}% "
                        f"confidence (>= {int(auto_th * 100)}% auto threshold)."
                    ),
                    auto_threshold=auto_th,
                    suggest_threshold=sugg_th,
                )

            if top_conf >= sugg_th:
                return self._build_response(
                    category=top_cat,
                    suggested_category=top_cat,
                    confidence=top_conf,
                    source="ml",
                    priority_tier="ml_prediction",
                    priority_rank=5,
                    matched_pattern="tfidf_logistic_regression",
                    normalized_merchant=norm_merchant,
                    alternatives=alts,
                    explanation=(
                        f"Suggested '{top_cat}' ({int(round(top_conf * 100))}% confidence, between "
                        f"{int(sugg_th * 100)}%-{int(auto_th * 100)}%); pending user confirmation."
                    ),
                    auto_threshold=auto_th,
                    suggest_threshold=sugg_th,
                )

            return self._build_response(
                category=top_cat if top_conf >= 0.30 else "Uncategorized",
                suggested_category=top_cat if top_conf >= 0.25 else None,
                confidence=top_conf,
                source="ml",
                priority_tier="needs_review",
                priority_rank=6,
                matched_pattern="tfidf_low_confidence",
                normalized_merchant=norm_merchant,
                alternatives=ml_ranked[:3],
                explanation=(
                    f"Low confidence ({int(round(top_conf * 100))}% < {int(sugg_th * 100)}% threshold) "
                    f"for '{norm_merchant}'; flagged for manual review."
                ),
                auto_threshold=auto_th,
                suggest_threshold=sugg_th,
                force_needs_review=True,
            )

        return self._build_response(
            category="Uncategorized",
            suggested_category=None,
            confidence=0.40,
            source="ml",
            priority_tier="needs_review",
            priority_rank=6,
            matched_pattern=None,
            normalized_merchant=norm_merchant,
            alternatives=[],
            explanation="Insufficient merchant or narration context; flagged as uncategorized for review.",
            auto_threshold=auto_th,
            suggest_threshold=sugg_th,
            force_needs_review=True,
        )


categorizer = CategorizationPipeline()
