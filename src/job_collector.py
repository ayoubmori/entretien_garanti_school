"""Job offer collectors.

Sources used by the Streamlit UI:
- Arbeitnow public API (no key)
- Remotive public API (no key)
- Offline demonstration dataset (data/demo_jobs.json)

JobSpy scraping (Indeed / LinkedIn) is kept ONLY for the notebooks,
because it relies on third-party terms of service that may prohibit
automated scraping. It is intentionally not exposed in the UI.
"""

import json
from pathlib import Path

import requests

DEMO_FILE = Path(__file__).resolve().parent.parent / "data" / "demo_jobs.json"


def collect_from_apis(keyword="data") -> list[dict]:
    """Arbeitnow + Remotive. No API key required."""
    jobs = []
    try:
        r = requests.get(
            "https://www.arbeitnow.com/api/job-board-api", timeout=10
        ).json()
        for j in r.get("data", [])[:30]:
            blob = (j.get("title", "") + j.get("description", "")).lower()
            if keyword.lower() in blob:
                jobs.append({
                    "source": "arbeitnow",
                    "title": j.get("title", ""),
                    "company": j.get("company_name", ""),
                    "city": j.get("location", ""),
                    "description": j.get("description", ""),
                    "date_posted": "",
                    "url": j.get("url", ""),
                })
    except Exception:
        pass

    try:
        r = requests.get(
            f"https://remotive.com/api/remote-jobs?search={keyword}", timeout=10
        ).json()
        for j in r.get("jobs", [])[:20]:
            jobs.append({
                "source": "remotive",
                "title": j.get("title", ""),
                "company": j.get("company_name", ""),
                "city": j.get("candidate_required_location", "Remote"),
                "description": j.get("description", ""),
                "date_posted": str(j.get("publication_date", ""))[:10],
                "url": j.get("url", ""),
            })
    except Exception:
        pass

    return jobs


def load_demo_jobs() -> list[dict]:
    if DEMO_FILE.exists():
        return json.loads(DEMO_FILE.read_text(encoding="utf-8"))
    return []


def collect_from_jobspy(keyword="data analyst", location="Morocco", limit=20) -> list[dict]:
    """Optional experiment for the notebooks.

    Uses scraping (Indeed/LinkedIn). Not exposed in the Streamlit UI.
    Check the ToS of each platform before using this function.
    """
    try:
        from jobspy import scrape_jobs
        df = scrape_jobs(
            site_name=["indeed", "linkedin"],
            search_term=keyword,
            location=location,
            country_indeed="morocco",
            results_wanted=limit,
        )
        out = []
        for _, row in df.iterrows():
            out.append({
                "source": str(row.get("site", "jobspy")),
                "title": str(row.get("title", "")),
                "company": str(row.get("company", "")),
                "city": str(row.get("location", "")),
                "description": str(row.get("description", "")),
                "date_posted": str(row.get("date_posted", "")),
                "url": str(row.get("job_url", "")),
            })
        return out
    except Exception as e:
        print("JobSpy indisponible :", e)
        return []