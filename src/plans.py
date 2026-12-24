"""Central subscription plan configuration.

Three plans are defined for demonstration purposes. No real payment is involved.
Changing the plan from the UI is simulated and only affects the current user.
"""

PLANS = {
    "free": {
        "label": "Free",
        "max_applications": 5,
        "llm_enabled": False,
        "interview_prep": False,
    },
    "pro": {
        "label": "Pro",
        "max_applications": 20,
        "llm_enabled": True,
        "interview_prep": False,
    },
    "premium": {
        "label": "Premium",
        "max_applications": 50,
        "llm_enabled": True,
        "interview_prep": True,
    },
}

PLAN_ORDER = ["free", "pro", "premium"]


def get_plan(name):
    """Return plan config. Falls back to Free for unknown names."""
    return PLANS.get((name or "free").lower(), PLANS["free"])


def plan_label(name):
    return get_plan(name)["label"]