"""Deterministic matching engine.

Score = w_skill * skill_score + w_cosine * cosine_score + w_city * city_bonus

Weights default to 55 / 30 / 15. When the offer has no recognizable skill,
the skill weight is dropped and the remaining weights are renormalized to
75 / 25 so the offer is not unfairly penalized.
"""

import math
import re
from collections import Counter

from src.cv_parser import SKILLS as COMMON_SKILLS


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", (text or "").lower()) if len(w) > 2]


def tfidf_cosine(cv_text, job_text, all_job_texts) -> float:
    docs = [_words(t) for t in all_job_texts] or [_words(job_text)]
    n = len(docs)
    df = Counter(term for d in docs for term in set(d))

    def vec(tokens):
        tf = Counter(tokens)
        return {
            t: c * (math.log((n + 1) / (df[t] + 1)) + 1)
            for t, c in tf.items()
        }

    v1, v2 = vec(_words(cv_text)), vec(_words(job_text))
    dot = sum(v1[t] * v2[t] for t in v1 if t in v2)
    n1 = math.sqrt(sum(x * x for x in v1.values()))
    n2 = math.sqrt(sum(x * x for x in v2.values()))
    return round(dot / (n1 * n2), 3) if n1 and n2 else 0.0


def compare_cv_and_job(profile, job, all_job_texts) -> dict:
    cand_skills = {s.lower() for s in profile.get("skills", [])}
    job_text = f"{job.get('title', '')} {job.get('description', '')}".lower()

    job_skills = {
        s for s in COMMON_SKILLS
        if re.search(r"\b" + re.escape(s) + r"\b", job_text)
    }
    matched = sorted(cand_skills & job_skills)
    missing = sorted(job_skills - cand_skills)

    if job_skills:
        skill_score = len(matched) / len(job_skills)
        w_skill, w_cos, w_city = 0.55, 0.30, 0.15
    else:
        # Skill weight dropped. Renormalize the remaining 0.30 / 0.15
        # so they sum to 1.0: 0.30/0.45 = 0.6667, 0.15/0.45 = 0.3333.
        skill_score = 0.0
        w_skill = 0.0
        w_cos = 0.30 / (0.30 + 0.15)
        w_city = 0.15 / (0.30 + 0.15)

    cos_score = tfidf_cosine(profile.get("cv_text", ""), job_text, all_job_texts)

    target_city = (
        profile.get("target_city") or profile.get("city") or ""
    ).lower()
    city_bonus = 1.0 if (
        target_city and target_city in (job.get("city") or "").lower()
    ) else 0.0

    total = round(
        w_skill * skill_score + w_cos * cos_score + w_city * city_bonus, 3
    )

    reason = (
        f"Compétences {len(matched)}/{len(job_skills)} "
        f"({', '.join(matched) if matched else 'aucune'}) "
        f"| Cosinus TF-IDF={cos_score} "
        f"| Ville={'OK' if city_bonus else 'autre'}"
    )

    return {
        **job,
        "score": total,
        "skill_score": round(skill_score, 3),
        "cosine_score": cos_score,
        "city_bonus": city_bonus,
        "matched_skills": matched,
        "missing_skills": missing,
        "job_skills": sorted(job_skills),
        "explanation": reason,
    }


def rank_jobs(profile, jobs, limit=20) -> list[dict]:
    all_texts = [f"{j.get('title', '')} {j.get('description', '')}" for j in jobs]
    results = [compare_cv_and_job(profile, j, all_texts) for j in jobs]
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]