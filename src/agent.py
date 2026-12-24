"""Application agent.

Enforces two business rules before saving a new application:
1. The stopping rule: no new application once the user has obtained an interview.
2. The subscription plan limit: number of saved applications ≤ plan quota.

Raises ValueError for user-facing failures.
"""

import sqlite3

from src.database import (
    count_applications,
    create_application,
    get_user,
    has_obtained_interview,
    log_activity,
)
from src.plans import get_plan


def can_apply(user_id) -> tuple[bool, str]:
    """Return (True, 'OK') if the stopping rule allows a new application."""
    if has_obtained_interview(user_id):
        return False, (
            "🎉 Entretien obtenu ! L'agent s'est arrêté (règle d'arrêt)."
        )
    return True, "OK"


def _check_plan_limit(user_id) -> tuple[bool, str]:
    user = get_user(user_id)
    if not user:
        return False, "Utilisateur introuvable."
    plan = get_plan(user["plan"])
    used = count_applications(user_id)
    if used >= plan["max_applications"]:
        return False, (
            f"Limite du plan {plan['label']} atteinte "
            f"({used}/{plan['max_applications']} candidatures). "
            "Passez à un plan supérieur pour continuer."
        )
    return True, "OK"


def apply_to_job(user_id, job, score, cover_letter, status="a_envoyer"):
    """Save a new application after checking both business rules."""
    ok, msg = can_apply(user_id)
    if not ok:
        log_activity(user_id, "ARRET_AGENT", msg)
        raise ValueError(msg)

    ok2, msg2 = _check_plan_limit(user_id)
    if not ok2:
        log_activity(user_id, "LIMITE_PLAN", msg2)
        raise ValueError(msg2)

    try:
        create_application(user_id, job["id"], score, cover_letter, status=status)
    except sqlite3.IntegrityError:
        raise ValueError(
            "Candidature déjà enregistrée pour cette offre."
        )

    log_activity(
        user_id, "CANDIDATURE",
        f"{job['title']} @ {job['company']} ({status})",
    )