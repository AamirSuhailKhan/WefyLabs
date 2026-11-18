"""A reported budget alone cannot establish local feasibility or buying power."""


class BudgetClassifier:
    @staticmethod
    def classify(budget_aed, property_type):
        return {"budget_tier":"unknown", "is_realistic":None, "budget_confidence":None,
            "evidence_status":"MARKET_CONTEXT_REQUIRED"}
