"""Motivation letter generator.

Two backends:
- 'llm'      : Groq API when LLM_API_KEY is set.
- 'template' : deterministic fallback with no external dependency.

Both use the candidate profile, the job title/company/city, the job
description and the matched skills to keep the letter relevant.
The prompt explicitly forbids inventing experience, education or skills.
"""

import io
import json
import os
from pathlib import Path

import requests
from docx import Document


def _load_env():
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def _template_letter(profile, job) -> dict:
    name = profile.get("full_name") or "Candidat"
    skills = profile.get("skills", [])
    top_skills = ", ".join(skills[:5]) or "analyse de données"
    matched = job.get("matched_skills") or []
    matched_txt = ", ".join(matched[:3])
    desc = (job.get("description") or "").strip()
    # Take a few meaningful keywords from the description, in order, deduplicated
    seen = set()
    kws = []
    for w in (desc.lower().split() if desc else []):
        w = w.strip(".,;:!?()[]")
        if len(w) > 4 and w not in seen:
            seen.add(w)
            kws.append(w)
        if len(kws) >= 6:
            break
    keywords = ", ".join(kws)

    city_part = f" à {job['city']}" if job.get("city") else ""
    match_part = f", notamment en {matched_txt}" if matched_txt else ""
    desc_part = (
        f" correspondre aux besoins décrits dans l'offre ({keywords})."
        if keywords else " correspondre aux besoins de votre équipe."
    )

    letter = (
        f"Objet : Candidature — {job['title']}\n\n"
        f"Madame, Monsieur,\n\n"
        f"Je vous adresse ma candidature pour le poste de {job['title']}"
        f" au sein de {job.get('company', 'votre entreprise')}"
        f"{city_part}.\n\n"
        f"Mes compétences en {top_skills}{match_part} semblent"
        f"{desc_part}\n\n"
        f"Je reste à votre disposition pour un entretien afin de vous "
        f"présenter plus en détail ma motivation.\n\n"
        f"Cordialement,\n{name}\n{profile.get('email', '')}"
    )

    questions = [
        f"Pouvez-vous décrire un projet où vous avez utilisé "
        f"{(skills[:1] or ['vos compétences'])[0]} ?",
        f"Pourquoi souhaitez-vous rejoindre "
        f"{job.get('company', 'notre entreprise')} ?",
        "Comment abordez-vous un nouveau projet technique ?",
    ]

    return {"cover_letter": letter, "questions": questions, "mode": "template"}


def generate_ai_content(profile, job, use_llm=True) -> dict:
    """Return {cover_letter, questions, mode}. Falls back to template."""
    _load_env()
    api_key = os.environ.get("LLM_API_KEY", "")
    if not use_llm or not api_key:
        return _template_letter(profile, job)

    matched = ", ".join(job.get("matched_skills") or []) or "—"
    prompt = (
        "Tu es un assistant carrière honnête. N'invente AUCUNE compétence, "
        "AUCUNE expérience, AUCUN diplôme absent du profil ci-dessous.\n"
        f"Profil : {profile.get('full_name')}, "
        f"compétences={profile.get('skills')}.\n"
        f"Offre : {job['title']} chez {job.get('company')} "
        f"({job.get('city')}).\n"
        f"Compétences pertinentes pour cette offre : {matched}.\n"
        f"Description : {(job.get('description') or '')[:800]}\n\n"
        "Réponds uniquement en JSON valide avec 2 clés : "
        '"cover_letter" (lettre professionnelle de 150 mots) et '
        '"questions" (liste de 3 questions d\'entretien probables).'
    )
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": os.environ.get("LLM_MODEL", "llama-3.1-8b-instant"),
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
            },
            timeout=15,
        )
        data = json.loads(r.json()["choices"][0]["message"]["content"])
        return {
            "cover_letter": data["cover_letter"],
            "questions": data.get("questions", []),
            "mode": "llm",
        }
    except Exception:
        fb = _template_letter(profile, job)
        fb["mode"] = "template (fallback après erreur LLM)"
        return fb


def letter_to_docx(text: str) -> bytes:
    doc = Document()
    # Accept both \n\n and \n as paragraph separators
    if "\n\n" in text:
        parts = text.split("\n\n")
    else:
        parts = text.split("\n")
    for para in parts:
        para = para.strip()
        if para:
            doc.add_paragraph(para)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()