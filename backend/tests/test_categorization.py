import pytest
from app.services.categorization.classifier import categorizer

def test_layer1_user_rules_override():
    user_rules = [
        {
            "match_pattern": "myswiggy@icici",
            "match_type": "vpa",
            "category_name": "Special Dining Rule",
            "priority": 1,
        }
    ]
    result = categorizer.categorize(
        payee="Swiggy",
        vpa="myswiggy@icici",
        description="UPI/432190881290/PAYTO/myswiggy@icici",
        user_rules=user_rules,
    )
    assert result["category"] == "Special Dining Rule"
    assert result["source"] == "rule"
    assert result["confidence"] == 1.0

def test_layer2_builtin_indian_keywords():
    result = categorizer.categorize(
        payee="Zomato India",
        vpa="zomato@paytm",
        description="UPI/432190882002/dinner order",
    )
    assert result["category"] == "Food & Dining"
    assert result["source"] == "keyword"
    assert result["confidence"] >= 0.95

def test_layer3_ml_classification_restaurant():
    result = categorizer.categorize(
        payee="Tasty Bites",
        vpa=None,
        description="lunch meal cafe dining",
    )
    assert result["category"] == "Food & Dining"
    assert result["source"] == "ml"
    assert result["confidence"] > 0.15
