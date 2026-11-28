import re
import numpy as np
from typing import Optional, Dict, Any, Tuple, List
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

# Seed training corpus of Indian transactions, VPAs, and banking narrations
SEED_TRAINING_CORPUS = [
    # Food & Dining
    ("swiggy order bundl technologies swiggy@icici", "Food & Dining"),
    ("zomato online ordering zomato@paytm dinner meal", "Food & Dining"),
    ("eatclub box8 mojopizza order food", "Food & Dining"),
    ("mcdonalds burger king kfc restaurant cafe", "Food & Dining"),
    ("starbucks coffee blue tokai chai point", "Food & Dining"),
    ("haldirams bikanervala sweet shop dining", "Food & Dining"),
    ("dominos pizza hut pizza delivery", "Food & Dining"),

    # Groceries & Essentials
    ("zepto grocery delivery 10 mins instant delivery", "Groceries & Essentials"),
    ("blinkit quick commerce grofers vegetables milk", "Groceries & Essentials"),
    ("bigbasket bb daily superstore kirana provision", "Groceries & Essentials"),
    ("dunzo daily grocery items fruits", "Groceries & Essentials"),
    ("dmart retail supermarket reliance smart bazaar", "Groceries & Essentials"),
    ("nature basket gourmet grocery store", "Groceries & Essentials"),

    # Shopping & E-Commerce
    ("amazon pay marketplace online shopping amzn", "Shopping & E-Commerce"),
    ("flipkart internet private limited e-commerce", "Shopping & E-Commerce"),
    ("myntra designs fashion clothing apparel", "Shopping & E-Commerce"),
    ("ajio reliance retail fashion shopping", "Shopping & E-Commerce"),
    ("nykaa beauty cosmetics personal care", "Shopping & E-Commerce"),
    ("meesho online shopping clothes electronics", "Shopping & E-Commerce"),
    ("croma electronics tata digital store", "Shopping & E-Commerce"),

    # Transport & Travel
    ("uber rides trip cab booking uber@okhdfcbank", "Transport & Travel"),
    ("ola cabs ani technologies auto taxi ride", "Transport & Travel"),
    ("rapido bike taxi commute auto", "Transport & Travel"),
    ("irctc train ticket booking railway reservation", "Transport & Travel"),
    ("makemytrip flight hotel holiday booking", "Transport & Travel"),
    ("indigo airlines flight ticket air travel", "Transport & Travel"),
    ("hpcl petrol pump fuel diesel bpcl iocl gas station", "Transport & Travel"),

    # Bills & Utilities
    ("reliance jio prepaid recharge prepaid mobile", "Bills & Utilities"),
    ("bharti airtel postpaid bill broadband dth", "Bills & Utilities"),
    ("vodafone idea vi mobile bill payment", "Bills & Utilities"),
    ("bescom bangalore electricity bill payment", "Bills & Utilities"),
    ("tata power electricity utility power supply", "Bills & Utilities"),
    ("act fibernet internet broadband wifi bill", "Bills & Utilities"),
    ("mahanagar gas piped natural gas png piped gas", "Bills & Utilities"),

    # Housing & Rent
    ("house rent landlord flat apartment monthly rent", "Housing & Rent"),
    ("nobroker pay rent maintenance charges", "Housing & Rent"),
    ("society maintenance apartment association welfare fund", "Housing & Rent"),

    # Entertainment & OTT
    ("netflix entertainment subscription streaming monthly", "Entertainment & OTT"),
    ("spotify music audio streaming premium", "Entertainment & OTT"),
    ("disney plus hotstar vip premium streaming", "Entertainment & OTT"),
    ("bookmyshow movie cinema ticket pvr inox", "Entertainment & OTT"),
    ("youtube premium google subscription", "Entertainment & OTT"),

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
    ("neft salary deposit infotech solutions", "Salary & Income"),
    ("freelance consulting payment client invoice credit", "Salary & Income"),
]

# Built-in High Precision Keyword Dictionary for Indian Merchants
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
}


class CategorizationPipeline:
    """
    4-Layer Categorization Engine:
    Layer 1: User Priority Rules
    Layer 2: Built-in Indian Merchant & VPA Keyword Rules
    Layer 3: Scikit-learn TF-IDF + Logistic Regression Classifier (Local, Zero-API-Key)
    Layer 4: Optional LLM Fallback (Interface)
    """

    def __init__(self):
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, lowercase=True)
        self.classifier = LogisticRegression(max_iter=1000, C=1.0)
        self._train_initial_model()

    def _train_initial_model(self):
        texts = [item[0] for item in SEED_TRAINING_CORPUS]
        labels = [item[1] for item in SEED_TRAINING_CORPUS]
        X = self.vectorizer.fit_transform(texts)
        self.classifier.fit(X, labels)

    def retrain_with_user_corrections(self, user_corrections: List[Tuple[str, str]]):
        """Retrains the ML model combining initial seed dataset + user corrections"""
        combined_corpus = list(SEED_TRAINING_CORPUS) + user_corrections
        texts = [item[0] for item in combined_corpus]
        labels = [item[1] for item in combined_corpus]
        X = self.vectorizer.fit_transform(texts)
        self.classifier.fit(X, labels)

    def categorize(
        self,
        payee: str,
        vpa: Optional[str] = None,
        description: str = "",
        user_rules: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Executes the layered pipeline and returns:
        {
          "category": str,
          "confidence": float (0.0 to 1.0),
          "source": "rule" | "keyword" | "ml" | "llm",
          "needs_review": bool (true if confidence < 0.70),
          "matched_pattern": Optional[str],
        }
        """
        search_target = f"{payee} {vpa or ''} {description}".lower()

        # LAYER 1: User Defined Rules (Highest Priority)
        if user_rules:
            for rule in sorted(user_rules, key=lambda r: r.get("priority", 10)):
                pattern = str(rule.get("match_pattern", "")).lower()
                match_type = rule.get("match_type", "contains")
                category_name = rule.get("category_name")

                if match_type == "vpa" and vpa and pattern in vpa.lower():
                    return {
                        "category": category_name,
                        "confidence": 1.0,
                        "source": "rule",
                        "needs_review": False,
                        "matched_pattern": pattern,
                    }
                elif match_type == "exact" and (pattern == payee.lower() or (vpa and pattern == vpa.lower())):
                    return {
                        "category": category_name,
                        "confidence": 1.0,
                        "source": "rule",
                        "needs_review": False,
                        "matched_pattern": pattern,
                    }
                elif match_type == "contains" and pattern in search_target:
                    return {
                        "category": category_name,
                        "confidence": 1.0,
                        "source": "rule",
                        "needs_review": False,
                        "matched_pattern": pattern,
                    }

        # LAYER 2: Built-in Indian Merchant & VPA Keyword Rules
        for kw, cat in BUILTIN_INDIAN_RULES.items():
            if kw in search_target:
                return {
                    "category": cat,
                    "confidence": 0.95,
                    "source": "keyword",
                    "needs_review": False,
                    "matched_pattern": kw,
                }

        # LAYER 3: Machine Learning (TF-IDF + Logistic Regression)
        try:
            X_test = self.vectorizer.transform([search_target])
            probs = self.classifier.predict_proba(X_test)[0]
            max_idx = int(np.argmax(probs))
            confidence = float(probs[max_idx])
            pred_category = self.classifier.classes_[max_idx]

            needs_review = confidence < 0.70
            return {
                "category": pred_category,
                "confidence": round(confidence, 2),
                "source": "ml",
                "needs_review": needs_review,
                "matched_pattern": "tfidf_logistic_regression",
            }
        except Exception:
            pass

        # Fallback
        return {
            "category": "Uncategorized",
            "confidence": 0.50,
            "source": "ml",
            "needs_review": True,
            "matched_pattern": None,
        }


# Singleton pipeline instance
categorizer = CategorizationPipeline()
