"""Rule-based CV parser.

Reads PDF (text layer only), DOCX, or plain text.
Extracts header fields (name, email, phone, city), skills, languages,
and groups experience/education lines into structured records.

No OCR, no LLM, no embeddings.
"""

import re
from pathlib import Path

from docx import Document
from pypdf import PdfReader

SKILLS = [
    "python", "sql", "excel", "power bi", "tableau", "pandas", "numpy",
    "machine learning", "deep learning", "scikit-learn", "tensorflow",
    "pytorch", "keras", "spark", "pyspark", "airflow", "etl",
    "java", "javascript", "typescript", "react", "node", "django", "fastapi",
    "docker", "kubernetes", "git", "github", "aws", "azure", "linux",
    "c#", "php", "r", "mongodb", "postgresql", "mysql", "oracle",
    "html", "css", "api", "rest", "graphql", "jenkins",
    "scraping", "jupyter", "streamlit", "matplotlib", "seaborn",
]

CITIES = [
    "Casablanca", "Rabat", "Tanger", "Marrakech", "Agadir", "Fès", "Meknès",
    "Oujda", "Kénitra", "Paris", "London", "Lyon", "Madrid", "Barcelona",
    "Berlin", "Remote",
]

LANGUAGE_NAMES = [
    ("français", "Français"), ("francais", "Français"), ("french", "Français"),
    ("anglais", "Anglais"), ("english", "Anglais"),
    ("arabe", "Arabe"), ("arabic", "Arabe"),
    ("espagnol", "Espagnol"), ("spanish", "Espagnol"),
    ("allemand", "Allemand"), ("german", "Allemand"),
    ("amazigh", "Amazigh"), ("berbère", "Amazigh"),
]

SECTION_HEADINGS = {
    "experience": [
        "expérience professionnelle", "expériences professionnelles",
        "expérience", "experiences", "experience", "parcours professionnel",
        "professional experience", "work experience",
    ],
    "education": [
        "formation", "formations", "éducation", "education",
        "diplômes", "diplomes", "parcours académique",
        "academic background",
    ],
    "skills": ["compétences", "competences", "skills", "technical skills"],
    "languages": ["langues", "languages", "langue"],
    "projects": ["projects", "projets", "project", "projet"],
}

_ALL_HEADINGS = [h for hlist in SECTION_HEADINGS.values() for h in hlist]

_DATE_PATTERNS = [
    re.compile(r"\d{1,2}/\d{4}\s*[-–—]\s*\d{1,2}/\d{4}"),
    re.compile(r"\d{4}\s*[-–—]\s*\d{4}"),
    re.compile(
        r"\d{4}\s*[-–—]\s*(?:present|current|présent|aujourd'hui|now)",
        re.IGNORECASE,
    ),
    re.compile(r"^\d{1,2}/\d{4}$"),
    re.compile(r"^\d{4}$"),
]

_TRAILING_DATE_RE = re.compile(
    r"\s*(\d{1,2}/\d{4}\s*[-–—]\s*\d{1,2}/\d{4}"
    r"|\d{4}\s*[-–—]\s*\d{4}"
    r"|\d{4}\s*[-–—]\s*(?:present|current|présent|aujourd'hui|now))"
    r"\s*$",
    re.IGNORECASE,
)
_DEGREE_WORDS = [
    "master", "licence", "dut", "bachelor", "phd", "doctorate",
    "diplôme", "diplome", "bts", "ingénieur", "engineer",
    "baccalauréat", "baccalaureat", "bac", "mastère", "mastere",
    "deug", "deust",
]

_INSTITUTION_WORDS = [
    "university", "université", "faculty", "faculté", "school", "école",
    "institute", "institut", "college", "collège", "of technology",
    "higher school", "center", "centre",
]


def read_cv_text(file_path) -> str:
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "\n".join(
            page.extract_text() or "" for page in PdfReader(path).pages
        )
    if suffix == ".docx":
        return "\n".join(p.text for p in Document(path).paragraphs)
    return path.read_text(encoding="utf-8", errors="ignore")


def _find_section(text, keywords):
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        low = line.strip().lower().rstrip(": ")
        if low in keywords:
            start = i + 1
            break
    if start is None:
        return []
    end = len(lines)
    for j in range(start, len(lines)):
        low = lines[j].strip().lower().rstrip(": ")
        if low in _ALL_HEADINGS:
            end = j
            break
    return [l.strip() for l in lines[start:end] if l.strip()]


def _extract_city(text):
    lines = [l for l in text.splitlines() if l.strip()]
    header = "\n".join(lines[:10]).lower()
    for c in CITIES:
        if re.search(r"(?<!\w)" + re.escape(c.lower()) + r"(?!\w)", header):
            return c
    return ""


def _extract_skills(text):
    low = text.lower()
    return [
        s for s in SKILLS
        if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", low)
    ]


def _extract_languages(text):
    low = text.lower()
    found = []
    for needle, label in LANGUAGE_NAMES:
        if re.search(r"\b" + re.escape(needle) + r"\b", low):
            if label not in found:
                found.append(label)
    return found


def _is_date_line(line):
    stripped = line.strip()
    return any(p.fullmatch(stripped) for p in _DATE_PATTERNS)

def _is_bullet(line):
    return line.startswith(("•", "·", "▪", "-", "–", "—", "*"))


def _ends_sentence(line):
    return line.rstrip().endswith((".", "!", "?"))


def _starts_degree(line):
    low = line.lower()
    return any(
        re.search(r"\b" + re.escape(word) + r"\b", low)
        for word in _DEGREE_WORDS
    )


def _looks_like_institution(text):
    low = text.lower()
    return any(w in low for w in _INSTITUTION_WORDS)


def _split_experience_header(line):
    if "," in line:
        parts = [p.strip() for p in line.split(",", 1)]
        if parts[0] and parts[1]:
            return parts[0], parts[1]
    if " @ " in line:
        p, c = line.split(" @ ", 1)
        return c.strip(), p.strip()
    if " - " in line:
        parts = [p.strip() for p in line.split(" - ", 1)]
        if parts[0] and parts[1]:
            return parts[0], parts[1]
    return line.strip(), ""


def _extract_experiences(text):
    """Group experience section lines into structured records."""
    lines = _find_section(text, SECTION_HEADINGS["experience"])
    if not lines:
        return []

    records = []
    current = None
    prev_line = ""

    def finalize(rec):
        if not rec:
            return None
        header = " ".join(rec["header_lines"]).strip()
        company, position = _split_experience_header(header)
        description = rec["bullets"]
        dates = rec["dates"]
        raw_parts = []
        if header:
            raw_parts.append(header)
        if dates:
            raw_parts.append(dates)
        for b in description:
            raw_parts.append("• " + b)
        return {
            "company": company,
            "position": position,
            "dates": dates,
            "description": description,
            "raw": "\n".join(raw_parts),
        }

    for line in lines:
        bullet = _is_bullet(line)
        date = _is_date_line(line)

        starts_new = False
        if current is None:
            starts_new = True
        elif not bullet and not date:
            if _ends_sentence(prev_line) or _is_date_line(prev_line):
                starts_new = True

        if starts_new:
            done = finalize(current)
            if done:
                records.append(done)
            current = {
                "header_lines": [] if (bullet or date) else [line],
                "bullets": [],
                "dates": "",
            }
            if bullet:
                current["bullets"].append(line.lstrip("•·▪-–—* ").strip())
            elif date:
                current["dates"] = line
        else:
            if bullet:
                current["bullets"].append(line.lstrip("•·▪-–—* ").strip())
            elif date:
                current["dates"] = line
            else:
                if current["bullets"]:
                    current["bullets"][-1] += " " + line
                else:
                    current["header_lines"].append(line)

        prev_line = line

    done = finalize(current)
    if done:
        records.append(done)

    return records


def _extract_education(text):
    """Group education section lines into structured records."""
    lines = _find_section(text, SECTION_HEADINGS["education"])
    if not lines:
        return []

    records = []
    current = None

    def finalize(rec):
        if not rec:
            return None
        header = list(rec["header_lines"])
        dates = rec["dates"]

        # A dense CV line like "DUT in Statistics, Example School 2018 – 2020"
        # carries its date inline. Pull it out before splitting degree / institution.
        if not dates and header:
            last = header[-1]
            m = _TRAILING_DATE_RE.search(last)
            if m:
                dates = m.group(1).strip()
                header = header[:-1] + [last[:m.start()].rstrip(" ,;")]

        if len(header) == 1 and "," in header[0]:
            parts = header[0].split(",")
            degree = header[0].strip()
            institution = ""
            for i in range(1, len(parts)):
                candidate = ",".join(parts[i:]).strip()
                if _looks_like_institution(candidate):
                    degree = ",".join(parts[:i]).strip()
                    institution = candidate
                    break
        else:
            degree = header[0].strip().rstrip(",; ") if header else ""
            institution = (
                " ".join(header[1:]).strip().rstrip(",; ")
                if len(header) > 1 else ""
            )

        return {
            "degree": degree,
            "institution": institution,
            "dates": dates,
            "raw": "\n".join(x for x in [degree, institution, dates] if x),
        }

    for line in lines:
        if _is_date_line(line):
            if current is not None:
                current["dates"] = line
            continue

        if _starts_degree(line) or current is None:
            done = finalize(current)
            if done:
                records.append(done)
            current = {"header_lines": [line], "dates": ""}
        else:
            current["header_lines"].append(line)

    done = finalize(current)
    if done:
        records.append(done)

    return records

def parse_cv(file_path) -> dict:
    text = read_cv_text(file_path)
    email_m = re.search(r"[\w.\-]+@[\w.\-]+\.\w+", text)
    phone_m = re.search(r"(\+?\d[\d\s\-]{8,15}\d)", text)
    city = _extract_city(text)

    first_line = next(
        (l.strip() for l in text.splitlines() if l.strip()), "Candidat"
    )

    return {
        "full_name": first_line[:60],
        "email": email_m.group(0) if email_m else "",
        "phone": phone_m.group(0) if phone_m else "",
        "city": city,
        "skills": _extract_skills(text),
        "experiences": _extract_experiences(text),
        "education": _extract_education(text),
        "languages": _extract_languages(text),
        "cv_text": text,
    }